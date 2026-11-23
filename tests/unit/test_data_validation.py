"""Unit tests for Great Expectations validation suite."""

import pandas as pd
import pytest

from pipelines.validation.suite import run_data_validation


@pytest.fixture
def valid_dataframe() -> pd.DataFrame:
    """Fixture producing compliant transaction dataframe."""
    return pd.DataFrame(
        {
            "step": [1, 2, 3],
            "type": ["TRANSFER", "CASH_OUT", "PAYMENT"],
            "amount": [100.0, 500.0, 25.5],
            "nameOrig": ["C1001", "C1002", "C1003"],
            "oldbalanceOrg": [1000.0, 2000.0, 300.0],
            "nameDest": ["M2001", "C2002", "M2003"],
            "oldbalanceDest": [0.0, 50.0, 100.0],
            "isFraud": [0, 1, 0],
        }
    )


def test_validation_passes_on_valid_data(valid_dataframe: pd.DataFrame) -> None:
    res = run_data_validation(valid_dataframe)
    assert res["success"] is True
    assert res["passed_expectations"] == res["total_expectations"]
    assert res["success_percent"] == 100.0
    assert len(res["failed_expectations"]) == 0


def test_validation_fails_on_missing_column(valid_dataframe: pd.DataFrame) -> None:
    df_missing = valid_dataframe.drop(columns=["oldbalanceDest"])
    res = run_data_validation(df_missing)
    assert res["success"] is False
    assert "oldbalanceDest" in res["failed_columns"]


def test_validation_fails_on_null_values(valid_dataframe: pd.DataFrame) -> None:
    df_null = valid_dataframe.copy()
    df_null.loc[0, "amount"] = None
    res = run_data_validation(df_null)
    assert res["success"] is False
    assert any("amount" in str(e) for e in res["failed_expectations"])


def test_validation_fails_on_negative_amount(valid_dataframe: pd.DataFrame) -> None:
    df_neg = valid_dataframe.copy()
    df_neg.loc[1, "amount"] = -10.0
    res = run_data_validation(df_neg)
    assert res["success"] is False
    assert any("amount" in str(e) for e in res["failed_expectations"])


def test_validation_fails_on_invalid_transaction_type(valid_dataframe: pd.DataFrame) -> None:
    df_type = valid_dataframe.copy()
    df_type.loc[2, "type"] = "BITCOIN_TRANSFER"
    res = run_data_validation(df_type)
    assert res["success"] is False
    assert any("type" in str(e) for e in res["failed_expectations"])


def test_validation_fails_on_invalid_target_label(valid_dataframe: pd.DataFrame) -> None:
    df_label = valid_dataframe.copy()
    df_label.loc[0, "isFraud"] = 99
    res = run_data_validation(df_label)
    assert res["success"] is False
    assert any("isFraud" in str(e) for e in res["failed_expectations"])
