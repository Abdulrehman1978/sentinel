"""End-to-end endpoint tests for Sentinel Inference API using sample fixtures."""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pandas as pd
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from src.config import Settings
from src.main import create_app, limiter

FIXTURE_PATH = (
    Path(__file__).parent.parent.parent.parent / "tests" / "fixtures" / "paysim_sample.csv"
)


@pytest.fixture(autouse=True)
def reset_rate_limiter() -> None:
    """Reset shared rate limiter state before each test."""
    limiter.reset()


@pytest.fixture
def test_app() -> FastAPI:
    settings = Settings(
        mlflow_tracking_uri="http://mock-mlflow:5000",
        model_name="sentinel-fraud-model",
        model_alias="champion",
        max_request_size_bytes=1024,  # Small size for payload limit test
        rate_limit="1000/minute",
    )
    app = create_app(settings)

    # Mock ModelManager
    mock_mgr = MagicMock()
    mock_mgr.status = "ready"
    mock_mgr.model = MagicMock()
    mock_mgr.model_name = "sentinel-fraud-model"
    mock_mgr.model_version = "2"
    mock_mgr.model_alias = "champion"
    mock_mgr.pinned_version = None
    mock_mgr.model_run_id = "test_run_f6fc54"
    mock_mgr.decision_threshold = 0.78
    mock_mgr.holdout_hash = "7c635c7ad1ded02ab5ea7a261f1922bb85c4341d369dcb41f449f3424375430f"
    mock_mgr.git_sha = "dc73b4f5f63918acdfa6627ec8f695d39101d3f6"
    mock_mgr.loaded_at = "2026-11-21T08:30:00Z"
    mock_mgr.predict.return_value = (0.95, "FRAUD", None, {})
    mock_mgr.reload_model.return_value = {
        "success": True,
        "model_version": "2",
        "threshold": 0.78,
    }
    app.state.model_manager = mock_mgr

    # Mock AsyncPredictionLogger
    mock_logger = MagicMock()
    mock_logger.enqueue.return_value = True
    app.state.prediction_logger = mock_logger

    return app


@pytest.mark.asyncio
async def test_healthz_and_readyz_probes(test_app: FastAPI) -> None:
    """Verify Kubernetes healthz and readyz probes."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Liveness
        resp = await client.get("/healthz")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

        # Readiness
        resp = await client.get("/readyz")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ready"

        # Readiness when model not ready
        test_app.state.model_manager.status = "unloaded"
        resp_unready = await client.get("/readyz")
        assert resp_unready.status_code == 503
        assert resp_unready.json()["status"] == "not_ready"


@pytest.mark.asyncio
async def test_metrics_endpoint(test_app: FastAPI) -> None:
    """Verify Prometheus metrics endpoint exposes sentinel telemetry."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/metrics")
        assert resp.status_code == 200
        assert "sentinel_predictions_total" in resp.text
        assert "sentinel_prediction_latency_seconds" in resp.text


@pytest.mark.asyncio
async def test_v1_model_metadata_endpoint(test_app: FastAPI) -> None:
    """Verify /v1/model returns truthful metadata from the active MLflow run."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/v1/model")
        assert resp.status_code == 200
        data = resp.json()
        assert data["model_name"] == "sentinel-fraud-model"
        assert data["model_version"] == "2"
        assert data["decision_threshold"] == 0.78
        assert data["holdout_hash"].startswith("7c635c7ad1ded02a")
        assert len(data["features"]) == 13
        assert data["pinned_version"] is None  # alias-based serving by default (ADR-0025)


@pytest.mark.asyncio
async def test_predict_single_endpoint_with_fixture(test_app: FastAPI) -> None:
    """Verify /v1/predict scores real transaction payload from fixture."""
    assert FIXTURE_PATH.exists()
    df = pd.read_csv(FIXTURE_PATH)
    sample_row = df.iloc[0].to_dict()

    payload = {
        "step": int(sample_row["step"]),
        "type": str(sample_row["type"]),
        "amount": float(sample_row["amount"]),
        "nameOrig": str(sample_row["nameOrig"]),
        "oldbalanceOrg": float(sample_row["oldbalanceOrg"]),
        "nameDest": str(sample_row["nameDest"]),
        "oldbalanceDest": float(sample_row["oldbalanceDest"]),
    }

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/v1/predict", json=payload)
        assert resp.status_code == 200
        data = resp.json()
        assert data["fraud_probability"] == 0.95
        assert data["decision"] == "FRAUD"
        assert data["threshold"] == 0.78
        assert data["model_version"] == "2"
        assert "latency_ms" in data
        assert "request_id" in data


@pytest.mark.asyncio
async def test_predict_rejects_malformed_input_with_rfc7807(test_app: FastAPI) -> None:
    """Verify malformed input yields RFC 7807 problem details."""
    payload = {
        "step": 0,  # Invalid: step must be >= 1
        "type": "INVALID_TYPE",
        "amount": -100.0,  # Invalid: negative
        "nameOrig": "C123",
        "oldbalanceOrg": 0.0,
        "nameDest": "C456",
        "oldbalanceDest": 0.0,
    }

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/v1/predict", json=payload)
        assert resp.status_code == 422
        problem = resp.json()
        assert problem["title"] == "Request Validation Error"
        assert problem["status"] == 422
        assert len(problem["invalid_params"]) >= 3


@pytest.mark.asyncio
async def test_predict_batch_endpoint(test_app: FastAPI) -> None:
    """Verify /v1/predict:batch scores batch of transactions."""
    payload = {
        "transactions": [
            {
                "step": 10,
                "type": "CASH_OUT",
                "amount": 500.0,
                "nameOrig": "C1",
                "oldbalanceOrg": 1000.0,
                "nameDest": "M1",
                "oldbalanceDest": 0.0,
            },
            {
                "step": 11,
                "type": "TRANSFER",
                "amount": 25000.0,
                "nameOrig": "C2",
                "oldbalanceOrg": 25000.0,
                "nameDest": "C3",
                "oldbalanceDest": 0.0,
            },
        ]
    }

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/v1/predict:batch", json=payload)
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 2
        assert len(data["predictions"]) == 2
        assert "total_latency_ms" in data


@pytest.mark.asyncio
async def test_payload_size_limit_middleware(test_app: FastAPI) -> None:
    """Verify requests exceeding max_request_size_bytes return 413 RFC 7807."""
    huge_payload = {"padding": "x" * 2048}

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/v1/predict",
            headers={"Content-Length": "2048"},
            json=huge_payload,
        )
        assert resp.status_code == 413
        problem = resp.json()
        assert problem["title"] == "Payload Too Large"
        assert problem["status"] == 413


@pytest.mark.asyncio
async def test_model_reload_endpoint(test_app: FastAPI) -> None:
    """Verify POST /v1/model/reload triggers model manager reload."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/v1/model/reload")
        assert resp.status_code == 200
        assert resp.json()["success"] is True


@pytest.mark.asyncio
async def test_request_timeout_middleware() -> None:
    """Verify prediction routes exceeding timeout return 504 Gateway Timeout while
    health probes bypass timeout enforcement.
    """
    import asyncio

    settings = Settings(
        request_timeout_seconds=0.001,  # 1ms strict timeout
    )
    app = create_app(settings)

    transport = ASGITransport(app=app)
    # 1. Health probe must NOT time out even with 1ms timeout setting
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/healthz")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    # 2. Route that deliberately exceeds timeout under /v1/predict
    @app.get("/v1/predict/slow-test")
    async def slow_predict_test() -> dict[str, str]:
        await asyncio.sleep(0.05)
        return {"status": "finished"}

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/v1/predict/slow-test")
        assert resp.status_code == 504
        problem = resp.json()
        assert problem["title"] == "Request Timeout"
        assert problem["status"] == 504


@pytest.mark.asyncio
async def test_predict_endpoint_shadow_evaluation(test_app: FastAPI) -> None:
    """Verify /v1/predict exposes shadow_evaluation block when shadow mode is active."""
    shadow_dict = {
        "shadow_version": "1",
        "shadow_run_id": "challenger_run_123",
        "shadow_score": 0.85,
        "shadow_decision": "FRAUD",
        "shadow_threshold": 0.70,
    }
    test_app.state.model_manager.predict.return_value = (0.95, "FRAUD", shadow_dict, {})

    payload = {
        "step": 1,
        "type": "TRANSFER",
        "amount": 5000.0,
        "nameOrig": "C1",
        "oldbalanceOrg": 5000.0,
        "nameDest": "C2",
        "oldbalanceDest": 0.0,
    }

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/v1/predict", json=payload)
        assert resp.status_code == 200
        data = resp.json()
        assert data["decision"] == "FRAUD"
        assert data["shadow_evaluation"] == shadow_dict


@pytest.mark.asyncio
async def test_rate_limiting_enforced() -> None:
    """Verify requests exceeding rate limit return 429 Too Many Requests."""
    settings = Settings(
        rate_limit="2/minute",
    )
    app = create_app(settings)
    mock_mgr = MagicMock()
    mock_mgr.status = "ready"
    mock_mgr.model = MagicMock()
    mock_mgr.model_name = "sentinel-fraud-model"
    mock_mgr.model_version = "1"
    mock_mgr.model_run_id = "test_run_1"
    mock_mgr.decision_threshold = 0.50
    mock_mgr.predict.return_value = (0.01, "LEGITIMATE", None, {})
    app.state.model_manager = mock_mgr
    app.state.prediction_logger = MagicMock()

    payload = {
        "step": 1,
        "type": "PAYMENT",
        "amount": 10.0,
        "nameOrig": "C1",
        "oldbalanceOrg": 10.0,
        "nameDest": "M1",
        "oldbalanceDest": 0.0,
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Request 1 & 2 pass
        r1 = await client.post("/v1/predict", json=payload)
        assert r1.status_code == 200
        r2 = await client.post("/v1/predict", json=payload)
        assert r2.status_code == 200

        # Request 3 exceeds 2/minute limit -> 429
        r3 = await client.post("/v1/predict", json=payload)
        assert r3.status_code == 429
        problem = r3.json()
        assert problem["title"] == "Too Many Requests"
        assert problem["status"] == 429


@pytest.mark.asyncio
async def test_predict_endpoint_triggers_504_gateway_timeout() -> None:
    """Verify POST /v1/predict returns 504 RFC 7807 when handler duration exceeds timeout limit."""
    import time

    settings = Settings(
        request_timeout_seconds=0.03,  # 30ms strict timeout
    )
    app = create_app(settings)

    mock_mgr = MagicMock()
    mock_mgr.status = "ready"
    mock_mgr.model = MagicMock()
    mock_mgr.model_name = "sentinel-fraud-model"
    mock_mgr.model_version = "3"
    mock_mgr.model_run_id = "timeout_run"
    mock_mgr.decision_threshold = 0.78

    def slow_predict(*args: Any, **kwargs: Any) -> Any:
        time.sleep(0.08)  # 80ms sleep > 30ms limit
        return (0.95, "FRAUD", None, {})

    mock_mgr.predict.side_effect = slow_predict
    app.state.model_manager = mock_mgr
    app.state.prediction_logger = MagicMock()

    payload = {
        "step": 1,
        "type": "TRANSFER",
        "amount": 5000.0,
        "nameOrig": "C1",
        "oldbalanceOrg": 5000.0,
        "nameDest": "C2",
        "oldbalanceDest": 0.0,
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/v1/predict", json=payload)
        assert resp.status_code == 504
        problem = resp.json()
        assert problem["title"] == "Request Timeout"
        assert problem["status"] == 504
        assert "exceeded timeout limit" in problem["detail"]


@pytest.mark.asyncio
async def test_predict_endpoint_shadow_mode_divergence_invariance(test_app: FastAPI) -> None:
    """Verify /v1/predict returns champion score unaltered with divergent shadow score."""
    divergent_shadow = {
        "shadow_version": "1",
        "shadow_run_id": "challenger_run_v1",
        "shadow_score": 0.0823,
        "shadow_decision": "LEGITIMATE",
        "shadow_threshold": 0.50,
    }
    # Champion predicts FRAUD (0.98), Shadow predicts LEGITIMATE (0.0823)
    test_app.state.model_manager.predict.return_value = (0.98, "FRAUD", divergent_shadow, {})

    payload = {
        "step": 1,
        "type": "TRANSFER",
        "amount": 5000.0,
        "nameOrig": "C1",
        "oldbalanceOrg": 5000.0,
        "nameDest": "C2",
        "oldbalanceDest": 0.0,
    }

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/v1/predict", json=payload)
        assert resp.status_code == 200
        data = resp.json()

        # 1. Primary response matches Champion exactly
        assert data["fraud_probability"] == 0.98
        assert data["decision"] == "FRAUD"

        # 2. Shadow evaluation matches divergent challenger
        assert data["shadow_evaluation"] is not None
        assert data["shadow_evaluation"]["shadow_score"] == 0.0823
        assert data["shadow_evaluation"]["shadow_decision"] == "LEGITIMATE"
        assert data["shadow_evaluation"]["shadow_score"] != data["fraud_probability"]
