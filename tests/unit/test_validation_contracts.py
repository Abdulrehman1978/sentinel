"""Tests for data validation contracts."""

import pandas as pd

from pipelines.validation.contracts import validate_raw_transactions


def test_validation_passes_valid_data() -> None:
    """Verify clean dataset passes validation contract."""
    df = pd.DataFrame(
        [
            {
                "step": 1,
                "type": "PAYMENT",
                "amount": 100.0,
                "nameOrig": "C123",
                "oldbalanceOrg": 500.0,
                "nameDest": "M456",
                "oldbalanceDest": 0.0,
                "isFraud": 0,
            }
        ]
    )
    result = validate_raw_transactions(df)
    assert result["success"] is True
    assert len(result["errors"]) == 0


def test_validation_fails_on_missing_column() -> None:
    """Verify validation contract detects missing schema columns."""
    df = pd.DataFrame([{"step": 1, "type": "PAYMENT", "amount": 100.0}])
    result = validate_raw_transactions(df)
    assert result["success"] is False
    assert any("Missing required columns" in err for err in result["errors"])


def test_validation_fails_on_negative_amounts() -> None:
    """Verify validation contract rejects negative values."""
    df = pd.DataFrame(
        [
            {
                "step": 1,
                "type": "PAYMENT",
                "amount": -50.0,
                "nameOrig": "C123",
                "oldbalanceOrg": 500.0,
                "nameDest": "M456",
                "oldbalanceDest": 0.0,
                "isFraud": 0,
            }
        ]
    )
    result = validate_raw_transactions(df)
    assert result["success"] is False
    assert any("Negative amount values detected" in err for err in result["errors"])


def test_validation_fails_on_nulls_and_invalid_bounds() -> None:
    """Verify validation contract detects nulls, step < 1, negative balances, and bad types."""
    df = pd.DataFrame(
        [
            {
                "step": 0,
                "type": "BITCOIN_TRANSFER",
                "amount": 10.0,
                "nameOrig": None,
                "oldbalanceOrg": -100.0,
                "nameDest": "M123",
                "oldbalanceDest": -50.0,
                "isFraud": 99,
            }
        ]
    )
    result = validate_raw_transactions(df)
    assert result["success"] is False
    assert any("Null values detected" in err for err in result["errors"])
    assert any("Invalid step values" in err for err in result["errors"])
    assert any("Negative oldbalanceOrg" in err for err in result["errors"])
    assert any("Negative oldbalanceDest" in err for err in result["errors"])
    assert any("Unexpected transaction types" in err for err in result["errors"])
    assert any("Invalid label values" in err for err in result["errors"])
