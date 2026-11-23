# ADR-0018: Slice Performance Equity Dual Criteria and Floor Justification

## Status
Accepted

## Context
In financial fraud detection systems, overall aggregate metrics (such as dataset-wide PR-AUC or ROC-AUC) frequently mask severe localized performance disparities across critical customer sub-populations and transaction categories. A candidate model can achieve a higher global PR-AUC by excelling on high-volume transaction types while severely degrading fraud detection recall on high-value transfer channels.

In the PaySim mobile-money domain:
1. **Category Concentration**: Fraud occurs strictly within `TRANSFER` and `CASH_OUT` transaction types. Other categories (`PAYMENT`, `CASH_IN`, `DEBIT`) have zero fraud instances, rendering precision-recall curves mathematically undefined ($N_{\text{pos}} = 0$).
2. **Sample Power Constraints**: Slices with very few fraud instances ($N_{\text{pos}} < 30$) generate high-variance, statistically untrustworthy PR-AUC estimates.
3. **The Absolute Floor Limitation**: Enforcing only an absolute floor ($\text{PR-AUC} \ge 0.70$) is insufficient: if the champion model achieves $0.99$ PR-AUC on `TRANSFER`, a candidate dropping to $0.72$ would pass an absolute 0.70 floor despite suffering a catastrophic 27% regression in fraud capture.

The Sentinel platform requires a rigorous, multi-criteria evaluation policy to guarantee slice equity and prevent localized model collapse.

## Decision
We enforce a **dual-criteria slice performance policy** within Gate 6 (`evaluate_slice_equity`) across all evaluated slices:

### 1. Minimum Support Threshold ($N_{\text{pos}} \ge 30$)
- Slices with fewer than 30 positive fraud instances are safely skipped and logged as:
  `SKIPPED (N_pos < 30)`
- This prevents false-positive gating rejections driven by sample variance on unpopulated categories.

### 2. Dual Evaluation Criteria
For every slice satisfying $N_{\text{pos}} \ge 30$, the candidate must satisfy **both** of the following conditions:

1. **Absolute Performance Floor**:
   $$\text{PR-AUC}_{\text{cand, slice}} \ge 0.70$$
   Guarantees that no slice falls below an acceptable baseline operating quality.

2. **Relative Non-Degradation Bound vs Champion**:
   $$\frac{\text{PR-AUC}_{\text{champ, slice}} - \text{PR-AUC}_{\text{cand, slice}}}{\text{PR-AUC}_{\text{champ, slice}}} \le 5.0\% \quad (0.05)$$
   The candidate model cannot degrade slice performance by more than $5\%$ relative to the champion on that specific subpopulation.

### 3. Stratification Axes
- **Transaction Type**: `TRANSFER` and `CASH_OUT` (fraud-active types).
- **Transaction Amount Bands**: `low` ($\le Q_{33}$), `mid` ($Q_{33} < \text{amt} \le Q_{66}$), and `high` ($> Q_{66}$).
- **Leakage Prevention**: Amount quantiles ($Q_{33}, Q_{66}$) are computed strictly from the training dataset split and statically applied to the holdout split.

---

## Consequences
### Positive
- Prevents localized model collapse: ensures high-risk transaction types (`TRANSFER`) maintain parity with the champion.
- Eliminates subjective promotion decisions with measurable mathematical thresholds.
- Avoids false failures on zero-fraud categories (`PAYMENT`, `CASH_IN`, `DEBIT`) via explicit support filtering ($N_{\text{pos}} < 30$).

### Negative / Trade-offs
- Requires live holdout scoring of both the champion model and the candidate model across all slices, adding minor compute overhead during gating execution.
