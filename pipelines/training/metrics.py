"""Evaluation metrics and cost-based threshold optimization for imbalanced fraud detection.

Bans raw accuracy reporting due to extreme class imbalance (~0.13% overall fraud).
Operating thresholds must be tuned strictly on the validation partition, then applied
once to the unseen holdout partition to prevent threshold leakage.
"""

from collections.abc import Sequence
from typing import Any

import numpy as np
from numpy.typing import NDArray
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    fbeta_score,
    roc_auc_score,
    roc_curve,
)

# Documented business cost parameters (assumed heuristic weights, not empirically measured costs)
COST_FALSE_POSITIVE = 15.0  # Customer friction, support inquiry, customer churn risk
COST_FALSE_NEGATIVE = 250.0  # Unrecovered fraud loss, chargeback fees


def calc_pr_auc(
    y_true: NDArray[Any] | Sequence[Any],
    y_pred_probs: NDArray[Any] | Sequence[Any],
) -> float:
    """Calculate the Area Under the Precision-Recall Curve (PR-AUC) using average precision.

    Uses sklearn.metrics.average_precision_score (step-wise rectangular integration),
    avoiding the trapezoidal rule (auc over precision_recall_curve) which artificially
    inflates PR-AUC values on non-monotonic PR curves.

    Args:
        y_true: Ground truth binary labels (0 or 1).
        y_pred_probs: Predicted probability of fraud.

    Returns:
        float: PR-AUC score calculated via average precision.
    """
    y_arr = np.asarray(y_true)
    if np.sum(y_arr) == 0:
        return 0.0
    return float(average_precision_score(y_arr, np.asarray(y_pred_probs)))


def evaluate_predictions(
    y_true: NDArray[Any],
    y_pred_probs: NDArray[Any],
    threshold: float | None = None,
    cost_fp: float = COST_FALSE_POSITIVE,
    cost_fn: float = COST_FALSE_NEGATIVE,
) -> dict[str, Any]:
    """Compute comprehensive imbalanced evaluation metrics and cost metrics.

    Args:
        y_true: Ground truth binary labels (0 or 1).
        y_pred_probs: Predicted probability of fraud.
        threshold: If provided, evaluate metrics strictly at this fixed decision threshold
            (e.g., holdout evaluation using a validation-tuned threshold).
            If None, perform grid search to select the threshold minimizing modeled cost
            (used during validation tuning).
        cost_fp: Modeled unit cost of a false positive.
        cost_fn: Modeled unit cost of a false negative.

    Returns:
        Dict with PR-AUC, ROC-AUC, threshold, cost metrics, and confusion matrix.
    """
    pr_auc = calc_pr_auc(y_true, y_pred_probs)

    # Handle single-class edge cases gracefully in small fixtures
    if len(np.unique(y_true)) > 1:
        roc_auc = float(roc_auc_score(y_true, y_pred_probs))
        fpr_arr, tpr_arr, _ = roc_curve(y_true, y_pred_probs)
        # Recall at 1% False Positive Rate
        recall_at_1pct_fpr = float(np.interp(0.01, fpr_arr, tpr_arr))
    else:
        roc_auc = 1.0
        recall_at_1pct_fpr = 1.0

    if threshold is None:
        # Tune threshold via grid search on validation set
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
        eval_threshold = best_threshold
    else:
        # Use pre-determined threshold (e.g. from validation tuning)
        eval_threshold = float(threshold)

    eval_preds = (y_pred_probs >= eval_threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, eval_preds, labels=[0, 1]).ravel()
    total_cost = float((fp * cost_fp) + (fn * cost_fn))

    f1 = float(f1_score(y_true, eval_preds, zero_division=0))
    f2 = float(fbeta_score(y_true, eval_preds, beta=2.0, zero_division=0))

    return {
        "pr_auc": pr_auc,
        "roc_auc": roc_auc,
        "recall_at_1pct_fpr": recall_at_1pct_fpr,
        "optimal_threshold": eval_threshold,
        "f1_at_optimal_threshold": f1,
        "f2_at_optimal_threshold": f2,
        "total_cost_at_optimal": total_cost,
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
