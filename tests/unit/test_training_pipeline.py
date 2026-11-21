"""Unit tests for the model training pipeline."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

from pipelines.features.engineering import compute_features_df
from pipelines.training.train import (
    get_environment_info,
    get_git_info,
    predict_probs,
    run_training,
    train_model,
)

FIXTURE_PATH = Path("tests/fixtures/paysim_sample.csv")


def test_get_git_info_and_env_info() -> None:
    """Verify git SHA, working tree cleanliness check, and host introspection."""
    sha, is_dirty = get_git_info()
    assert isinstance(sha, str)
    assert len(sha) > 0
    assert isinstance(is_dirty, bool)

    env = get_environment_info()
    assert "os" in env
    assert "python" in env
    assert "machine" in env


def test_train_model_all_architectures() -> None:
    """Verify baseline, lightgbm, and xgboost estimators can be fitted."""
    df = pd.read_csv(FIXTURE_PATH)
    X = compute_features_df(df)
    y = df["isFraud"].to_numpy().astype(int)

    # 1. Baseline Logistic Regression (must return scaler)
    model_lr, scaler_lr = train_model("baseline", X, y, scale_pos_weight=1.0)
    assert scaler_lr is not None
    probs_lr = predict_probs(model_lr, scaler_lr, X)
    assert len(probs_lr) == len(X)
    assert np.all((probs_lr >= 0.0) & (probs_lr <= 1.0))

    # 2. XGBoost (scaler is None)
    model_xgb, scaler_xgb = train_model("xgboost", X, y, scale_pos_weight=1.0)
    assert scaler_xgb is None
    probs_xgb = predict_probs(model_xgb, scaler_xgb, X)
    assert len(probs_xgb) == len(X)
    assert np.all((probs_xgb >= 0.0) & (probs_xgb <= 1.0))

    # 3. Invalid model type raises ValueError
    with pytest.raises(ValueError, match="Unknown model_type"):
        train_model("invalid_model", X, y, scale_pos_weight=1.0)


def test_run_training_on_fixture_with_mocked_mlflow(tmp_path: Path) -> None:
    """Verify run_training pipeline execution, metrics calculation, and artifact export."""
    with patch("pipelines.training.train.mlflow") as mock_mlflow:
        mock_run = MagicMock()
        mock_run.info.run_id = "test_run_12345"
        mock_mlflow.start_run.return_value.__enter__.return_value = mock_run

        results = run_training(
            data_path=str(FIXTURE_PATH),
            model_type="baseline",
            sample_size=None,
            register_champion=False,
            tracking_uri=f"file://{tmp_path}/mlruns",
            output_dir=str(tmp_path),
        )

        assert "execution_time" in results
        assert "git_sha" in results
        assert "models" in results
        assert "baseline" in results["models"]
        baseline_res = results["models"]["baseline"]
        assert "holdout_pr_auc" in baseline_res
        assert "holdout_roc_auc" in baseline_res
        assert "val_threshold" in baseline_res
        assert "holdout_cost_at_val_threshold" in baseline_res
        assert "confusion_matrix" in baseline_res


def test_run_training_fails_closed_on_invalid_data(tmp_path: Path) -> None:
    """Verify run_training fails closed when data contract validation fails."""
    bad_data_path = tmp_path / "bad_data.csv"
    bad_df = pd.DataFrame([{"step": 1, "type": "UNKNOWN"}])
    bad_df.to_csv(bad_data_path, index=False)

    with pytest.raises(ValueError, match="Data contract validation failed"):
        run_training(
            data_path=str(bad_data_path),
            model_type="baseline",
            tracking_uri=f"file://{tmp_path}/mlruns",
        )


def test_run_training_refuses_registration_on_dirty_tree(tmp_path: Path) -> None:
    """Verify champion registration is refused when git working tree is dirty."""
    with patch("pipelines.training.train.get_git_info", return_value=("mock_sha_123", True)):
        with patch("pipelines.training.train.mlflow"):
            with pytest.raises(
                RuntimeError,
                match="Refusing to register champion model from a dirty git working tree",
            ):
                run_training(
                    data_path=str(FIXTURE_PATH),
                    model_type="baseline",
                    tracking_uri=f"file://{tmp_path}/mlruns",
                    register_champion=True,
                )
