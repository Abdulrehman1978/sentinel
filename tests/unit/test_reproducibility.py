"""Tests for seed-based training reproducibility."""

from pathlib import Path

import numpy as np
import pandas as pd

from pipelines.features.engineering import compute_features_df
from pipelines.training.metrics import evaluate_predictions
from pipelines.training.split import split_temporal_data
from pipelines.training.train import predict_probs, train_model

FIXTURE_PATH = Path(__file__).parent.parent / "fixtures" / "paysim_sample.csv"


def test_training_reproducibility_on_sample_fixture() -> None:
    """Verify that training with identical random seed yields identical predictions and metrics."""
    assert FIXTURE_PATH.exists(), f"Missing fixture at {FIXTURE_PATH}"
    df = pd.read_csv(FIXTURE_PATH)

    # Custom temporal split for fixture (step ranges 6 to 720)
    splits = split_temporal_data(df, train_max_step=350, val_max_step=550)

    X_train = compute_features_df(splits.train_df)
    y_train = splits.train_df["isFraud"].to_numpy().astype(int)
    X_holdout = compute_features_df(splits.holdout_df)
    y_holdout = splits.holdout_df["isFraud"].to_numpy().astype(int)

    neg_count = int(np.sum(y_train == 0))
    pos_count = int(np.sum(y_train == 1))
    scale_pos_weight = float(neg_count / max(1, pos_count))

    # Run 1
    model1, scaler1 = train_model("lightgbm", X_train, y_train, scale_pos_weight)
    probs1 = predict_probs(model1, scaler1, X_holdout)
    metrics1 = evaluate_predictions(y_holdout, probs1)

    # Run 2
    model2, scaler2 = train_model("lightgbm", X_train, y_train, scale_pos_weight)
    probs2 = predict_probs(model2, scaler2, X_holdout)
    metrics2 = evaluate_predictions(y_holdout, probs2)

    # Exact equality on predictions and metrics
    np.testing.assert_allclose(
        probs1, probs2, atol=1e-5, err_msg="Model predictions diverged across identical seeds"
    )
    assert np.isclose(metrics1["pr_auc"], metrics2["pr_auc"], atol=1e-5), "PR-AUC metric diverged"
    assert metrics1["optimal_threshold"] == metrics2["optimal_threshold"]
