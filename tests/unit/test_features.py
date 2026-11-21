"""Tests for shared feature engineering transformations."""

import numpy as np
import pandas as pd

from pipelines.features.engineering import (
    FEATURE_NAMES,
    compute_features_df,
    compute_features_single,
)


def test_feature_names_and_output_columns() -> None:
    """Verify compute_features_df outputs exactly FEATURE_NAMES in exact order."""
    df = pd.DataFrame(
        [
            {
                "step": 10,
                "type": "TRANSFER",
                "amount": 1000.0,
                "oldbalanceOrg": 5000.0,
                "oldbalanceDest": 0.0,
            },
            {
                "step": 20,
                "type": "PAYMENT",
                "amount": 50.0,
                "oldbalanceOrg": 0.0,
                "oldbalanceDest": 100.0,
            },
        ]
    )
    out = compute_features_df(df)
    assert list(out.columns) == FEATURE_NAMES
    assert len(out) == 2


def test_excluded_leakage_columns() -> None:
    """Verify post-transaction state and heuristic rule flags are never in features."""
    df = pd.DataFrame(
        [
            {
                "step": 1,
                "type": "CASH_OUT",
                "amount": 250.0,
                "oldbalanceOrg": 300.0,
                "oldbalanceDest": 0.0,
                "newbalanceOrig": 50.0,
                "newbalanceDest": 250.0,
                "isFlaggedFraud": 0,
            }
        ]
    )
    out = compute_features_df(df)
    banned = ["newbalanceOrig", "newbalanceDest", "isFlaggedFraud", "isFraud"]
    for b in banned:
        assert b not in out.columns


def test_parity_between_df_and_single() -> None:
    """Verify compute_features_df and compute_features_single produce identical values."""
    row = {
        "step": 37,
        "type": "TRANSFER",
        "amount": 12500.50,
        "oldbalanceOrg": 50000.0,
        "oldbalanceDest": 1200.0,
    }
    df = pd.DataFrame([row])
    df_features = compute_features_df(df).iloc[0].to_dict()
    single_features = compute_features_single(row)

    assert set(df_features.keys()) == set(single_features.keys())
    for col in FEATURE_NAMES:
        val_df = float(df_features[col])
        val_single = float(single_features[col])
        assert np.isclose(val_df, val_single, atol=1e-5), (
            f"Mismatch in {col}: {val_df} vs {val_single}"
        )


def test_zero_balance_flags() -> None:
    """Verify zero balance flags correctly signal empty accounts."""
    row_empty_orig = {
        "step": 1,
        "type": "PAYMENT",
        "amount": 10.0,
        "oldbalanceOrg": 0.0,
        "oldbalanceDest": 50.0,
    }
    feats = compute_features_single(row_empty_orig)
    assert feats["orig_zero_balance_flag"] == 1.0
    assert feats["dest_zero_balance_flag"] == 0.0
