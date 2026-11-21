"""Data quality contracts for raw transactions."""

from typing import Any

import pandas as pd

REQUIRED_COLUMNS = [
    "step",
    "type",
    "amount",
    "nameOrig",
    "oldbalanceOrg",
    "nameDest",
    "oldbalanceDest",
    "isFraud",
]

ALLOWED_TYPES = {"CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER"}


def validate_raw_transactions(df: pd.DataFrame) -> dict[str, Any]:
    """Validate raw transaction dataset against data quality contract.

    Checks:
    - Required schema columns exist.
    - No null values in primary fields.
    - Value bounds (step >= 1, amount >= 0, balances >= 0).
    - Transaction type enum membership.
    - Binary target label values {0, 1}.

    Returns:
        Dict containing success boolean, error list, and contract summary metrics.
    """
    errors: list[str] = []

    # 1. Schema check
    missing_cols = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing_cols:
        errors.append(f"Missing required columns: {missing_cols}")
        return {"success": False, "errors": errors, "total_rows": len(df)}

    # 2. Null checks
    null_counts = df[REQUIRED_COLUMNS].isnull().sum()
    cols_with_nulls = null_counts[null_counts > 0].to_dict()
    if cols_with_nulls:
        errors.append(f"Null values detected in columns: {cols_with_nulls}")

    # 3. Value bounds
    if (df["amount"] < 0).any():
        errors.append("Negative amount values detected")

    if (df["step"] < 1).any():
        errors.append("Invalid step values (< 1) detected")

    if (df["oldbalanceOrg"] < 0).any():
        errors.append("Negative oldbalanceOrg values detected")

    if (df["oldbalanceDest"] < 0).any():
        errors.append("Negative oldbalanceDest values detected")

    # 4. Enum validation
    invalid_types = set(df["type"].unique()) - ALLOWED_TYPES
    if invalid_types:
        errors.append(f"Unexpected transaction types found: {invalid_types}")

    # 5. Label validation
    invalid_labels = set(df["isFraud"].unique()) - {0, 1}
    if invalid_labels:
        errors.append(f"Invalid label values detected in isFraud: {invalid_labels}")

    return {
        "success": len(errors) == 0,
        "errors": errors,
        "total_rows": len(df),
        "columns_checked": REQUIRED_COLUMNS,
        "fraud_rate": float(df["isFraud"].mean()) if "isFraud" in df else 0.0,
    }
