"""Skew tests ensuring mathematical parity between offline batch and online feature computation."""

import random

import numpy as np
import pandas as pd

from pipelines.features.engineering import (
    FEATURE_NAMES,
    compute_features_df,
    compute_features_single,
)


def test_batch_vs_single_serving_skew() -> None:
    """Run 100 raw transactions through batch and serving paths to assert parity on inputs."""
    random.seed(1337)
    types = ["CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER"]

    records = []
    for _ in range(100):
        records.append(
            {
                "step": random.randint(1, 743),
                "type": random.choice(types),
                "amount": round(random.uniform(0.0, 1000000.0), 2),
                "nameOrig": f"C{random.randint(1000, 9999)}",
                "oldbalanceOrg": round(random.uniform(0.0, 500000.0), 2),
                "newbalanceOrig": 0.0,
                "nameDest": f"M{random.randint(1000, 9999)}",
                "oldbalanceDest": round(random.uniform(0.0, 500000.0), 2),
                "newbalanceDest": 0.0,
                "isFraud": 0,
                "isFlaggedFraud": 0,
            }
        )

    df_raw = pd.DataFrame(records)

    # 1. Training batch path
    df_features = compute_features_df(df_raw)

    # 2. Online single-record serving path
    for idx, row in df_raw.iterrows():
        single_feats = compute_features_single(row.to_dict())
        df_row = df_features.iloc[idx].to_dict()

        for col in FEATURE_NAMES:
            batch_val = float(df_row[col])
            single_val = float(single_feats[col])
            np.testing.assert_allclose(
                batch_val,
                single_val,
                atol=1e-5,
                err_msg=f"Feature skew detected on feature '{col}' at index {idx}",
            )
