"""Shared feature transformation logic used identically across training and serving.

Guarantees 100% parity between training vectors and online inference vectors.
Excludes all post-transaction ledger columns (newbalanceOrig, newbalanceDest)
and heuristic rule leakages (isFlaggedFraud).
"""

from typing import Any

import numpy as np
import pandas as pd

SUPPORTED_TYPES = ["CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER"]

FEATURE_NAMES = [
    "amount",
    "log_amount",
    "oldbalanceOrg",
    "oldbalanceDest",
    "amount_to_oldbalance_orig_ratio",
    "orig_zero_balance_flag",
    "dest_zero_balance_flag",
    "hour_of_day",
    "type_CASH_IN",
    "type_CASH_OUT",
    "type_DEBIT",
    "type_PAYMENT",
    "type_TRANSFER",
]


def compute_features_df(df: pd.DataFrame) -> pd.DataFrame:
    """Compute feature matrix from raw input DataFrame.

    Args:
        df: DataFrame containing at least ['step', 'type', 'amount',
            'oldbalanceOrg', 'oldbalanceDest']

    Returns:
        DataFrame containing strictly the ordered columns in FEATURE_NAMES.
    """
    out = pd.DataFrame(index=df.index)

    amount = df["amount"].astype(np.float32).clip(lower=0.0)
    old_orig = df["oldbalanceOrg"].astype(np.float32).clip(lower=0.0)
    old_dest = df["oldbalanceDest"].astype(np.float32).clip(lower=0.0)
    step = df["step"].astype(np.int32)

    out["amount"] = amount
    out["log_amount"] = np.log1p(amount).astype(np.float32)
    out["oldbalanceOrg"] = old_orig
    out["oldbalanceDest"] = old_dest
    out["amount_to_oldbalance_orig_ratio"] = (amount / (old_orig + 1.0)).astype(np.float32)
    out["orig_zero_balance_flag"] = (old_orig == 0.0).astype(np.float32)
    out["dest_zero_balance_flag"] = (old_dest == 0.0).astype(np.float32)
    out["hour_of_day"] = (step % 24).astype(np.float32)

    # One-hot encode types deterministically
    raw_type = df["type"].astype(str)
    for tx_type in SUPPORTED_TYPES:
        out[f"type_{tx_type}"] = (raw_type == tx_type).astype(np.float32)

    return out[FEATURE_NAMES]


def compute_features_single(record: dict[str, Any]) -> dict[str, float]:
    """Compute single feature dictionary from a single transaction dictionary.

    Used by Inference API for low-latency single item prediction.

    Args:
        record: Mapping containing ['step', 'type', 'amount', 'oldbalanceOrg', 'oldbalanceDest']

    Returns:
        Dict mapping each feature in FEATURE_NAMES to a float.
    """
    amount = float(max(0.0, float(record.get("amount", 0.0))))
    old_orig = float(max(0.0, float(record.get("oldbalanceOrg", 0.0))))
    old_dest = float(max(0.0, float(record.get("oldbalanceDest", 0.0))))
    step = int(record.get("step", 0))
    tx_type = str(record.get("type", "")).upper()

    features: dict[str, float] = {
        "amount": amount,
        "log_amount": float(np.log1p(amount)),
        "oldbalanceOrg": old_orig,
        "oldbalanceDest": old_dest,
        "amount_to_oldbalance_orig_ratio": float(amount / (old_orig + 1.0)),
        "orig_zero_balance_flag": 1.0 if old_orig == 0.0 else 0.0,
        "dest_zero_balance_flag": 1.0 if old_dest == 0.0 else 0.0,
        "hour_of_day": float(step % 24),
    }

    for supported in SUPPORTED_TYPES:
        features[f"type_{supported}"] = 1.0 if tx_type == supported else 0.0

    return features
