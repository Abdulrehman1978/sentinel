# Sentinel Learning Guide — Phase 1: Data Validation & ML Core

## Core Concepts & Architectural Principles

### 1. Time-Based Partitioning vs. Random Splitting
- **The Problem with Random K-Fold / Train-Test Splits:** In time-ordered domains such as fraud detection, user behavior and fraud typologies evolve continuously. If transactions are split randomly across time, future transactions are included in the training set while past transactions are evaluated in the test set. This leaks future temporal context (e.g. account balance trends, newly emerging fraud amounts) into the past, artificially inflating evaluation metrics.
- **Sentinel's Temporal Strategy:** Sentinel splits PaySim chronologically by its `step` column:
  - **Train set:** steps 1–400 (5,787,030 rows)
  - **Validation set:** steps 401–600 (472,017 rows)
  - **Fixed Holdout set:** steps 601–743 (103,573 rows)
  The holdout partition is hashed with SHA-256 (`7c635c7ad1ded02ab5ea7a261f1922bb85c4341d369dcb41f449f3424375430f`) and frozen. It is never accessed during model tuning or feature selection.

### 2. Why Accuracy is Banned (The Base Rate Fallacy)
- When positive events comprise only 0.13% of transactions (16 out of 10,000), a trivial dummy model that predicts `isFraud = 0` for 100% of transactions achieves an impressive **99.87% accuracy**.
- Accuracy treats False Positives and False Negatives with identical weight, which is catastrophic in financial risk systems.
- **PR-AUC vs. ROC-AUC:**
  - **ROC-AUC** plots True Positive Rate vs. False Positive Rate. Because True Negatives are overwhelmingly massive, the False Positive Rate ($\frac{\text{FP}}{\text{FP} + \text{TN}}$) remains microscopic even when thousands of false positives are generated, giving an overly optimistic score (> 0.98 for even mediocre models).
  - **PR-AUC** plots Precision ($\frac{\text{TP}}{\text{TP} + \text{FP}}$) vs. Recall ($\frac{\text{TP}}{\text{TP} + \text{FN}}$). It completely ignores True Negatives, focusing exclusively on the minority class. A model that floods the ops queue with false positives suffers severe precision degradation.

### 3. Business Cost Matrix Threshold Optimization
- The standard machine learning threshold of `0.5` assumes symmetric costs. In fraud detection:
  - **False Positive (FP):** Inconveniences a legitimate user, triggers a step-up authentication or support review. Estimated cost: **$15.00**.
  - **False Negative (FN):** Fraudster steals money, incurring direct financial loss, legal penalties, and chargeback dispute fees. Estimated cost: **$250.00**.
- Sentinel runs an automated grid search across prediction probabilities from 0.01 to 0.99 to find the threshold $\tau$ that minimizes total expected loss:
  $$\tau^* = \arg\min_\tau \left( \text{FP}(\tau) \times 15 + \text{FN}(\tau) \times 250 \right)$$
- At optimal threshold ($\tau = 0.890$ for XGBoost), total business cost dropped from $110,335 (baseline) down to $2,455 on the holdout partition.

### 4. Eliminating Training-Serving Skew
- **Training-Serving Skew** occurs when features computed during model training differ from features computed in the low-latency production inference path.
- Sentinel solves this by creating a single shared feature engineering package in `pipelines/features/engineering.py`:
  - `compute_features_df(df)`: vectorized batch computation for training and batch backtesting.
  - `compute_features_single(dict)`: dictionary mapping for single-request REST inference.
  - Automated skew tests in `tests/skew/test_skew.py` pass 100 varied transactions through both paths and assert mathematical equivalence ($|v_{\text{batch}} - v_{\text{single}}| < 10^{-5}$).
  - Leakage columns like `newbalanceOrig` and heuristic flags like `isFlaggedFraud` are permanently excluded (ADR-0005).

---

## 5 Likely Technical Interview Questions & Defensible Answers

### Q1: "Why did you use PR-AUC rather than ROC-AUC or F1-score as your primary optimization metric?"
**Answer:**
> *"In our dataset, fraud constitutes only ~0.13% of all transactions. ROC-AUC incorporates True Negatives into its False Positive Rate calculation ($\text{FPR} = \frac{\text{FP}}{\text{FP} + \text{TN}}$). Because True Negatives number in the millions, a classifier could misclassify 5,000 legitimate users as fraudsters, yet FPR would barely change and ROC-AUC would still appear above 0.98. PR-AUC evaluates Precision against Recall, completely omitting True Negatives. If false alarms increase, Precision drops immediately. Furthermore, while F1 uses an unweighted harmonic mean at an arbitrary threshold, PR-AUC evaluates rank-ordering across all potential thresholds before we apply business cost calibration."*

### Q2: "How did you prevent data leakage and lookahead bias during feature engineering and dataset splitting?"
**Answer:**
> *"We implemented strict temporal partitioning rather than random splitting. Transactions were sorted chronologically: steps 1–400 for training, 401–600 for validation, and 601–743 for a frozen holdout. We verified temporal monotonicity with unit assertions ($\max(\text{train}) < \min(\text{val}) < \min(\text{holdout})$). Second, we audited our feature schema and excluded post-transaction fields (`newbalanceOrig`, `newbalanceDest`) because at the millisecond an inference request hits our API, the transaction has not settled and post-transaction balances do not yet exist. We recorded this policy in ADR-0005."*

### Q3: "How do you guarantee that features computed during offline training match online real-time inference?"
**Answer:**
> *"We built a unified feature module in `pipelines/features/engineering.py` that is imported directly by both the training DAG and the FastAPI serving layer. It contains dual entry points: a vectorized DataFrame function for high-throughput batch training and a dictionary function for microsecond single-item inference. To mathematically guarantee parity, we maintain an automated skew test suite (`tests/skew/test_skew.py`) in CI that feeds identical raw transaction dictionaries through both pipelines and asserts zero numerical divergence within floating-point epsilon ($10^{-5}$)."*

### Q4: "Why choose an optimal threshold via a cost matrix instead of using 0.5 or tuning for maximum F1?"
**Answer:**
> *"A 0.5 threshold assumes false positives and false negatives carry identical business impact. In payment fraud, a false negative is an unrecovered loss (costing ~$250 in chargeback and recovery fees), whereas a false positive is operational friction (a temporary hold or step-up authentication costing ~$15 in support review). By modeling this cost asymmetry mathematically, our pipeline searches the probability space for the threshold that minimizes total dollar loss. For XGBoost, this shifted the threshold to 0.890, reducing holdout loss from $110,335 down to $2,455 while catching 1,599 out of 1,600 fraudulent transactions."*

### Q5: "How does your platform ensure model reproducibility and auditability in production?"
**Answer:**
> *"Every model training execution logs immutable provenance artifacts into MLflow and MinIO object storage: the exact Git commit SHA, the SHA-256 fingerprint of the frozen holdout dataset, the complete `uv.lock` dependency lockfile, the input schema signature, and an input example. If an incident occurs in production, we can inspect the model's registered run ID, pull the exact Git commit and lockfile, and reproduce the training run deterministically with identical metrics."*
