"""Tests for temporal dataset splitting and holdout isolation."""

import pandas as pd
import pytest

from pipelines.training.split import split_temporal_data


@pytest.fixture
def sample_temporal_df() -> pd.DataFrame:
    """Fixture with steps spanning from 10 to 700."""
    records = []
    for step in range(50, 750, 50):
        records.append(
            {
                "step": step,
                "type": "TRANSFER",
                "amount": 100.0,
                "oldbalanceOrg": 500.0,
                "oldbalanceDest": 0.0,
                "isFraud": 1 if step == 650 else 0,
            }
        )
    return pd.DataFrame(records)


def test_temporal_split_monotonicity(sample_temporal_df: pd.DataFrame) -> None:
    """Verify zero temporal leakage across train, val, and holdout."""
    split = split_temporal_data(sample_temporal_df, train_max_step=300, val_max_step=500)

    assert split.train_df["step"].max() <= 300
    assert split.val_df["step"].min() > 300
    assert split.val_df["step"].max() <= 500
    assert split.holdout_df["step"].min() > 500

    assert split.train_df["step"].max() < split.val_df["step"].min()
    assert split.val_df["step"].max() < split.holdout_df["step"].min()


def test_holdout_hash_determinism(sample_temporal_df: pd.DataFrame) -> None:
    """Verify holdout SHA-256 hash is deterministic and constant for identical data."""
    split1 = split_temporal_data(sample_temporal_df, train_max_step=300, val_max_step=500)
    split2 = split_temporal_data(sample_temporal_df, train_max_step=300, val_max_step=500)

    assert split1.holdout_hash == split2.holdout_hash
    assert len(split1.holdout_hash) == 64  # SHA-256 hex string


def test_empty_split_raises_error() -> None:
    """Verify ValueError is raised if any split partition produces zero rows."""
    df_early_only = pd.DataFrame([{"step": 10, "type": "PAYMENT", "amount": 10.0}])
    with pytest.raises(ValueError, match="No rows matched validation split"):
        split_temporal_data(df_early_only, train_max_step=50, val_max_step=100)

    # Missing step column
    df_no_step = pd.DataFrame([{"amount": 10.0}])
    with pytest.raises(ValueError, match="DataFrame must contain 'step' column"):
        split_temporal_data(df_no_step)

    # Empty train split
    df_late = pd.DataFrame([{"step": 600, "amount": 10.0}, {"step": 700, "amount": 20.0}])
    with pytest.raises(ValueError, match="No rows matched training split"):
        split_temporal_data(df_late, train_max_step=100, val_max_step=200)

    # Empty holdout split
    df_no_holdout = pd.DataFrame([{"step": 10, "amount": 10.0}, {"step": 150, "amount": 20.0}])
    with pytest.raises(ValueError, match="No rows matched holdout split"):
        split_temporal_data(df_no_holdout, train_max_step=100, val_max_step=200)
