"""Evaluation metrics and cost-based threshold optimization for imbalanced fraud detection.

Bans raw accuracy reporting due to extreme class imbalance (~0.13% fraud).
"""

from typing import Any

import numpy as np
from numpy.typing import NDArray
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    fbeta_score,
    precision_recall_curve,
    roc_auc_score,
    roc_curve,
)

# Documented business cost parameters
COST_FALSE_POSITIVE = 15.0  # Customer friction, support inquiry, customer churn risk
COST_FALSE_NEGATIVE = 250.0  # Unrecovered fraud loss, chargeback fees


def evaluate_predictions(
    y_true: NDArray[Any],
    y_pred_probs: NDArray[Any],
    cost_fp: float = COST_FALSE_POSITIVE,
    cost_fn: float = COST_FALSE_NEGATIVE,
) -> dict[str, Any]:
    """Compute comprehensive imbalanced evaluation metrics and optimal cost threshold.

    Args:
        y_true: Ground truth binary labels (0 or 1)
        y_pred_probs: Predicted probability of fraud
        cost_fp: Unit cost of a false positive
        cost_fn: Unit cost of a false negative

    Returns:
        Dict with PR-AUC, ROC-AUC, optimal_threshold, cost metrics, and confusion matrix.
    """
    pr_auc = float(average_precision_score(y_true, y_pred_probs))

    # Handle single-class edge cases gracefully in small fixtures
    if len(np.unique(y_true)) > 1:
        roc_auc = float(roc_auc_score(y_true, y_pred_probs))
        fpr_arr, tpr_arr, _ = roc_curve(y_true, y_pred_probs)
        # Recall at 1% False Positive Rate
        recall_at_1pct_fpr = float(np.interp(0.01, fpr_arr, tpr_arr))
    else:
        roc_auc = 1.0
        recall_at_1pct_fpr = 1.0

    # Grid search for cost-minimizing decision threshold
    precisions, recalls, thresholds = precision_recall_curve(y_true, y_pred_probs)

    best_threshold = 0.5
    min_cost = float("inf")

    test_thresholds = np.linspace(0.01, 0.99, 99)
    for t in test_thresholds:
        preds = (y_pred_probs >= t).astype(int)
        tn, fp, fn, tp = confusion_matrix(y_true, preds, labels=[0, 1]).ravel()
        cost = (fp * cost_fp) + (fn * cost_fn)
        if cost < min_cost:
            min_cost = cost
            best_threshold = float(t)

    optimal_preds = (y_pred_probs >= best_threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, optimal_preds, labels=[0, 1]).ravel()

    f1 = float(f1_score(y_true, optimal_preds, zero_division=0))
    f2 = float(fbeta_score(y_true, optimal_preds, beta=2.0, zero_division=0))

    return {
        "pr_auc": pr_auc,
        "roc_auc": roc_auc,
        "recall_at_1pct_fpr": recall_at_1pct_fpr,
        "optimal_threshold": best_threshold,
        "f1_at_optimal_threshold": f1,
        "f2_at_optimal_threshold": f2,
        "total_cost_at_optimal": float(min_cost),
        "cost_fp_unit": cost_fp,
        "cost_fn_unit": cost_fn,
        "confusion_matrix": {
            "true_negatives": int(tn),
            "false_positives": int(fp),
            "false_negatives": int(fn),
            "true_positives": int(tp),
        },
        "precision_at_optimal": float(tp / (tp + fp)) if (tp + fp) > 0 else 0.0,
        "recall_at_optimal": float(tp / (tp + fn)) if (tp + fn) > 0 else 0.0,
    }
