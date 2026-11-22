# ADR-0017: Candidate Model Evaluation Gates and Business Cost Optimization

## Status
Accepted

## Context
In automated continuous delivery for machine learning, candidate models must satisfy rigorous automated quality gates before entering shadow or canary deployment. Promoting a degraded model directly impacts revenue (increased fraud loss) or operational review capacity (flooding fraud operations analysts with false positives). The platform requires clear mathematical criteria and business cost justification for all evaluation gates.

## Decision
We define 8 automated gates in `pipelines/evaluation/gates.py` that candidate models must pass sequentially before registration as `challenger`:

### Business Cost Assumptions
- **Cost of Manual Fraud Review ($C_{FP}$)**: **$15.00** per transaction escalated to human investigators.
- **Average Loss from Undetected Fraud ($C_{FN}$)**: **$250.00** per fraudulent transaction (derived from median loss in synthetic financial datasets).
- **Cost Objective**: Minimize Total Cost = $C_{FP} \cdot FP + C_{FN} \cdot FN$ while maintaining SLA on review queues.

---

### The 8 Automated Quality Gates

| Gate # | Name | Mathematical Criteria | Rationale & Business Justification |
|---|---|---|---|
| **Gate 1** | **Statistical Non-Inferiority** | Lower 95% Bootstrap CI of $\Delta \ge -\epsilon$ ($\epsilon = 0.010$), where $\Delta = \text{PR-AUC}_{\text{cand}} - \text{PR-AUC}_{\text{champ}}$ | Primary model selection discriminator. Candidate cannot degrade PR-AUC beyond non-inferiority margin $\epsilon=0.010$. The paired difference $\Delta$ is evaluated on the exact same holdout instances with 1,000 bootstrap resamples. Champion PR-AUC is recomputed live from the registered champion model artifact, never read from stale tags. |
| **Gate 2** | **Operational Recall at Fixed FPR** | $\text{Recall} \ge 0.80$ at $\text{FPR} \le 0.010$ (1.0%) | **Operational Baseline Floor**: This gate acts as an absolute baseline floor, not a relative discriminator. Bounding FPR to $\le 1\%$ limits false positive reviews to $\le 10$ alerts per 1,000 transactions ($150 review cost). At this operating threshold, the model must catch at least 80% of fraud, saving $\ge \$200$ per fraud incident against review cost. Any model failing this floor is rejected immediately regardless of AUC. |
| **Gate 3** | **Single-Request Latency SLO** | Single-request P95 latency $\le 100\text{ ms}$ over 500 sequential holdout inferences | Enforces platform inference latency SLO. Benchmarked on the node host CPU with 500 sequential single-thread requests using warm model memory, ensuring the candidate model does not introduce feature calculation overhead or graph latency regressions exceeding the P95 100 ms SLO. |
| **Gate 4** | **Data Validation Contract** | 100% pass on Great Expectations validation suite on training data | Verifies schema completeness, non-null mandatory fields, permissible transaction categories, and non-negative amounts across configurable simulation step windows. |
| **Gate 5** | **Reproducibility Verification** | Max absolute probability diff $\le 10^{-5}$ across repeated training runs with identical seed and data | **Execution & Compute Trade-off**: Verifies that training graphs are deterministic and free from unseeded random state. In milestone retraining runs, two independent training passes are executed and compared ($2\times \text{FLOPs}$ compute cost). For rapid incremental retraining pipelines, a lighter variant compares candidate predictions against a frozen deterministic benchmark batch. |
| **Gate 6** | **Slice Performance Equity** | $\text{PR-AUC}_{\text{slice}} \ge 0.70$ for all slices with $N_{\text{pos}} \ge 30$; skip zero-fraud slices | PaySim fraud occurs strictly in `TRANSFER` and `CASH_OUT`. Slices without positive instances cannot compute PR-AUC and are safely skipped. Amount bands (`low`, `mid`, `high`) are derived strictly from training set quantiles (e.g. 33rd and 66th percentiles) and applied statically to holdout slices to prevent quantile leakage. |
| **Gate 7** | **Artifact Completeness** | MLflow artifact contains: signature, input example, SHAP summary plot, git SHA, dataset hash, environment lock, holdout hash | Auditable provenance and explainability readiness. |
| **Gate 8** | **Model Format & Security** | Model serialized in native booster format (LightGBM binary / JSON); SHA-256 matches manifest; git working tree clean (`git_dirty: false`) | Forbids unpickling untrusted arbitrary Python bytecode; ensures supply chain integrity. The expected reference checksum is read from a cryptographically signed model manifest (`manifest.json`) stored in MLflow artifacts / MinIO metadata, eliminating circular hash verification. |

---

## Consequences
### Positive
- Fully automated, reproducible promotion decisions with zero human subjectivity.
- Direct alignment between platform MLOps gates and financial fraud operational costs.

### Negative / Trade-offs
- Strict non-inferiority gates may reject marginally improved candidate models if confidence intervals are wide; mitigated by sufficient holdout sample sizes ($N \ge 10,000$).
