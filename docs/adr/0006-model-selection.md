# ADR 0006: Candidate Model Selection, Threshold Optimization, and Champion Registration

## Status
Accepted

## Context
In production financial fraud detection, selecting an optimal model requires evaluating candidates across severe class imbalance (positive fraud rate < 0.15%), serving computational efficiency, explainability, and total financial cost. Evaluating candidate models simply on raw accuracy is prohibited because a naive classifier predicting zero for all transactions would achieve > 99.8% accuracy while failing to detect a single fraudulent transaction.

To establish our production baseline and candidate architecture, three models were evaluated on the PaySim transaction dataset (6,362,620 rows):
1. **Baseline**: Balanced Logistic Regression with `StandardScaler`
2. **LightGBM**: Gradient-boosted decision trees with `class_weight="balanced"`
3. **XGBoost**: Extreme Gradient Boosting with `scale_pos_weight`

### Temporal Isolation & Benchmark Setup
- Total dataset: 6,362,620 transactions spanning simulation steps 1 to 743.
- Split policy: Time-based partitioning (ADR-0005).
  - Train: steps 1–400 (5,787,030 rows)
  - Validation: steps 401–600 (472,017 rows)
  - Fixed Holdout: steps 601–743 (103,573 rows, SHA-256 `7c635c7ad1ded02ab5ea7a261f1922bb85c4341d369dcb41f449f3424375430f`)
- Evaluation metric: Precision-Recall Area Under Curve (PR-AUC) as headline metric.
- Cost function: Asymmetric business loss optimization where unit False Negative cost ($250.00 unrecovered loss) heavily outweighs False Positive cost ($15.00 customer inquiry/review friction).
  $$\text{Total Cost} = (\text{FP} \times 15) + (\text{FN} \times 250)$$

## Empirical Benchmark Results
All performance figures below are derived from raw empirical training run output `results/models/training_results_20261121_074511.json` evaluated against the fixed holdout partition:

| Model Architecture | Validation PR-AUC | Holdout PR-AUC | Holdout ROC-AUC | Optimal Threshold | Total Business Cost | Holdout Confusion Matrix (TN / FP / FN / TP) |
|---|---|---|---|---|---|---|
| **Baseline (Logistic Regression)** | 0.4563 | 0.5916 | 0.9833 | 0.750 | $110,335.00 | 98,084 / 3,889 / 208 / 1,392 |
| **LightGBM** | 0.9675 | 0.9852 | 0.9998 | 0.850 | $2,650.00 | 101,813 / 160 / 1 / 1,599 |
| **XGBoost** | **0.9758** | **0.9882** | **0.9995** | **0.890** | **$2,455.00** | 101,826 / 147 / 1 / 1,599 |

## Decision
1. **Register XGBoost as Champion Model**: XGBoost demonstrated the highest holdout PR-AUC (0.9882) and the lowest total financial cost ($2,455.00) with only 1 missed fraud in 103,573 transactions. It is registered in MLflow under `sentinel-fraud-model` version 1 with alias `champion`.
2. **Retain LightGBM as Primary Challenger**: LightGBM performed comparably (Holdout PR-AUC 0.9852, cost $2,650.00) while offering faster tree inference. It is designated as the primary shadow/canary challenger for subsequent progressive rollouts.
3. **Threshold by Cost Minimization**: Neither model will use an arbitrary 0.5 probability threshold. The operating decision boundary is calibrated via asymmetric cost minimization (0.890 for XGBoost, 0.850 for LightGBM).
4. **Synthetic Data Realism Caveat**: High tree model PR-AUC scores (> 0.98) reflect deterministic generation rules of synthetic PaySim data (documented in ADR-0005) and are logged to MLflow under the tag `synthetic_data_note`.

## Consequences
### Positive
- Massive cost reduction: tree-based models cut baseline fraud loss from $110,335.00 to $2,455.00 (97.8% cost reduction).
- Low False Positives: Only 147 false alarms out of 101,973 legitimate transactions (0.14% FP rate) at optimal threshold.
- MLflow Registry Integration: Versioned model artifacts, environment lockfiles (`uv.lock`), input examples, and model signatures are immutably tracked in S3 (MinIO) and Postgres.

### Negative / Trade-offs
- Tree explainers on gradient boosting models require careful handling with newer XGBoost versions due to base score string representation variations (`[5E-1]`).
- Model inference latency is higher than linear models (~10–25ms for tree evaluation vs < 2ms for logistic regression), which will be measured and benchmarked in Phase 2 during API development.

---

### Plain-English Interview Defense
> *"We trained and compared three candidate models on 5.78 million temporal transactions: balanced logistic regression, LightGBM, and XGBoost. Because fraud is rare (<0.15%), reporting accuracy is misleading—a zero-classifier gets 99.8% accuracy. We optimized for PR-AUC and an asymmetric business cost matrix where a missed fraud costs \$250 and a false review friction costs \$15. At optimal threshold (0.890), XGBoost achieved 0.9882 PR-AUC and cut total business loss from \$110,335 down to \$2,455 on the unseen holdout partition, catching 1,599 of 1,600 fraud attempts. XGBoost was registered as champion, with LightGBM retained as our fast shadow challenger."*
