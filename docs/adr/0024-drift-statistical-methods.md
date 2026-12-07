# ADR 0024: Explicit Drift Statistics (PSI for Features, KS for Prediction Scores)

## Status
Proposed

## Context
The Phase 7 drift monitor (ADR-0023) called Evidently's `DataDriftPreset` with default settings. Evidently then
chooses the statistical test per column from sample size and type: KS or chi-squared for small samples,
Wasserstein or Jensen–Shannon distance for larger ones. That has two problems:

1. **The method changes with window size.** A 15-minute window with 900 rows and one with 1,100 rows can be judged
   by different tests with different thresholds, so drift scores in `sentinel_feature_drift_score` are not
   comparable across windows.
2. **Prediction drift was a mean shift** (`|mean(current) − mean(reference)|` of `fraud_probability`) with no
   statistical test. A change in the *shape* of the score distribution (for example, more mass near 0.5) can leave
   the mean unchanged.

## Options Considered
1. **Keep Evidently defaults.** Least code, but the method is implicit and varies by sample size.
2. **Hand-written PSI and KS with numpy/scipy, drop Evidently.** Fully transparent, but loses the HTML reports
   already uploaded to MinIO for each window.
3. **Pin methods in Evidently + scipy KS for scores (chosen).** Keeps the reports, makes the method explicit.

## Decision
- **Input features** (`amount`, `oldbalanceOrg`, `oldbalanceDest`, `type`): Population Stability Index via
  `DataDriftPreset(method="psi", threshold=0.2)`. A feature has drifted when PSI ≥ 0.2, the conventional
  "significant shift" level from credit-risk practice (< 0.1 stable, 0.1–0.2 moderate, ≥ 0.2 significant).
  PSI works for both numeric (binned) and categorical columns, so one method covers all four features.
- **Prediction scores** (`fraud_probability`): two-sample Kolmogorov–Smirnov test (`scipy.stats.ks_2samp`).
  Drifted when **p < 0.01 and KS statistic ≥ 0.1**.
- **A window is drifted** when the share of PSI-drifted features ≥ `drift_share_threshold` (0.3) **or** the scores
  have drifted. Hysteresis (3 drifted windows to fire, 2 clean to clear) is unchanged.
- All thresholds are settings: `SENTINEL_DRIFT_PSI_THRESHOLD`, `SENTINEL_DRIFT_KS_P_VALUE_THRESHOLD`,
  `SENTINEL_DRIFT_KS_STATISTIC_THRESHOLD`.
- The values above are code defaults. The dev overlay (`infra/k8s/base/monitoring/drift-monitor.yaml`) overrides
  `DRIFT_SHARE_THRESHOLD=0.4` (at least 2 of 4 features) and `HYSTERESIS_WINDOWS=2`, and uses the default PSI and
  KS thresholds.

### Why the KS effect-size gate
A p-value only says a difference exists, not that it matters. With the 2,000-row reference window, KS flags
shifts too small to affect fraud decisions. Measured on stable synthetic score windows (1,000 trials per size,
p < 0.01 alone):

| Window size | False-alarm rate | 99th percentile KS statistic |
|---|---|---|
| 100 | 0.7% | 0.22 |
| 500 | 0.6% | 0.098 |
| 2,000 | 0.8% | 0.051 |

Requiring KS ≥ 0.1 keeps genuine shifts (statistic 0.3–1.0 in the drift tests) while ignoring negligible ones.
`test_ks_effect_size_gate_ignores_negligible_shift_on_large_windows` covers this.

## Plain-English Explanation
PSI compares how a feature's values are spread across buckets now versus in the reference data; above 0.2 the
population has clearly changed. KS compares two whole distributions of fraud scores and gives the largest gap
between them. We call the scores drifted only if that gap is both statistically real (p < 0.01) and big enough
to matter (≥ 0.1). Score drift alone can trigger retraining, because a model whose outputs move while its inputs
look stable is a sign of concept drift.

## Consequences
### Positive
- One fixed, explainable method per signal; metric values are comparable across windows.
- Detects score-shape changes the mean-shift check missed (`test_evaluate_window_score_shift_alone_triggers_drift`).
- Thresholds are tunable without a code change.

### Negative / Trade-offs
- PSI depends on binning; Evidently's default bins are used and not tuned.
- Score drift can now trigger retraining on its own, so retrain frequency may rise. The orchestrator's dedup,
  cooldown and daily cap still bound it. This must be checked in the Phase 7 soak test.
- `sentinel_prediction_drift_score` changes meaning from "mean shift" to "KS statistic". No alert rules or
  dashboards used it at the time of this change.
