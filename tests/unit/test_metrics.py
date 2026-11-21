"""Tests for imbalanced fraud metrics and cost-based threshold selection."""

import numpy as np

from pipelines.training.metrics import evaluate_predictions


def test_metrics_calculation_and_cost_optimization() -> None:
    """Verify PR-AUC, optimal threshold, and confusion matrix arithmetic."""
    y_true = np.array([0, 0, 0, 0, 0, 1, 1, 0, 0, 0])
    # Model predictions rank true fraud higher
    y_probs = np.array([0.05, 0.10, 0.02, 0.08, 0.15, 0.85, 0.90, 0.12, 0.04, 0.01])

    metrics = evaluate_predictions(y_true, y_probs, cost_fp=15.0, cost_fn=250.0)

    assert "pr_auc" in metrics
    assert "roc_auc" in metrics
    assert 0.0 <= metrics["pr_auc"] <= 1.0
    assert 0.0 <= metrics["roc_auc"] <= 1.0

    # At optimal threshold, verify confusion matrix totals sum to len(y_true)
    cm = metrics["confusion_matrix"]
    total_samples = (
        cm["true_negatives"] + cm["false_positives"] + cm["false_negatives"] + cm["true_positives"]
    )
    assert total_samples == len(y_true)

    # True positives should be identified
    assert cm["true_positives"] == 2
    assert cm["false_negatives"] == 0
    assert metrics["total_cost_at_optimal"] >= 0.0


def test_cost_matrix_minimization_logic() -> None:
    """Verify that extreme cost penalties shift decision thresholds appropriately."""
    y_true = np.array([0, 0, 0, 1, 1])
    y_probs = np.array([0.2, 0.3, 0.4, 0.6, 0.7])

    # If False Negatives are massively expensive ($10,000 vs $1), threshold drops to catch all fraud
    metrics_high_fn = evaluate_predictions(y_true, y_probs, cost_fp=1.0, cost_fn=10000.0)
    assert metrics_high_fn["optimal_threshold"] <= 0.6
    assert metrics_high_fn["confusion_matrix"]["false_negatives"] == 0

def test_deliberate_ci_failure_for_demo() -> None:
    """Deliberately failing test to verify CI regression gate blocks merge."""
    assert False, "DELIBERATE CI GATE FAILURE: Regression detected by test suite"
