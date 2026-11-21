"""Tests for Sentinel Inference API request/response schemas."""

import pytest
from pydantic import ValidationError
from src.schemas import (
    BatchTransactionInput,
    PredictionResponse,
    TransactionInput,
)


def test_valid_transaction_input() -> None:
    """Verify valid transaction passes schema validation."""
    payload = {
        "step": 100,
        "type": "TRANSFER",
        "amount": 2500.50,
        "nameOrig": "C12345678",
        "oldbalanceOrg": 5000.00,
        "nameDest": "C87654321",
        "oldbalanceDest": 1000.00,
    }
    tx = TransactionInput.model_validate(payload)
    assert tx.step == 100
    assert tx.type == "TRANSFER"
    assert tx.amount == 2500.50


def test_transaction_input_rejects_negative_amounts() -> None:
    """Verify negative amount is rejected."""
    payload = {
        "step": 100,
        "type": "CASH_OUT",
        "amount": -50.0,
        "nameOrig": "C12345",
        "oldbalanceOrg": 100.0,
        "nameDest": "M98765",
        "oldbalanceDest": 0.0,
    }
    with pytest.raises(ValidationError) as exc:
        TransactionInput.model_validate(payload)
    assert "greater_than_equal" in str(exc.value)


def test_transaction_input_forbids_extra_fields() -> None:
    """Verify extra/unknown fields are strictly forbidden (extra='forbid')."""
    payload = {
        "step": 100,
        "type": "PAYMENT",
        "amount": 10.0,
        "nameOrig": "C12345",
        "oldbalanceOrg": 100.0,
        "nameDest": "M98765",
        "oldbalanceDest": 0.0,
        "unknown_leakage_field": 123.45,
    }
    with pytest.raises(ValidationError) as exc:
        TransactionInput.model_validate(payload)
    assert "extra_forbidden" in str(exc.value)


def test_transaction_input_rejects_unknown_type() -> None:
    """Verify unapproved transaction types are rejected."""
    payload = {
        "step": 100,
        "type": "BITCOIN_TRANSFER",
        "amount": 10.0,
        "nameOrig": "C12345",
        "oldbalanceOrg": 100.0,
        "nameDest": "M98765",
        "oldbalanceDest": 0.0,
    }
    with pytest.raises(ValidationError) as exc:
        TransactionInput.model_validate(payload)
    assert "literal_error" in str(exc.value)


def test_batch_transaction_input_requires_at_least_one() -> None:
    """Verify empty batch list is rejected."""
    with pytest.raises(ValidationError):
        BatchTransactionInput(transactions=[])


def test_prediction_response_schema() -> None:
    """Verify PredictionResponse field structure."""
    resp = PredictionResponse(
        fraud_probability=0.85,
        decision="FRAUD",
        threshold=0.78,
        model_name="sentinel-fraud-model",
        model_version="2",
        model_run_id="run_12345",
        latency_ms=1.25,
    )
    assert resp.decision == "FRAUD"
    assert resp.request_id is not None
