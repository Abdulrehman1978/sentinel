"""Unit tests for W3C traceparent context propagation and middleware HTTP metrics.

Validates:
1. Extraction of incoming W3C traceparent header.
2. Autonomous generation of trace ID when header is missing or malformed.
3. Injection of trace ID into structured logging context.
4. Incrementing middleware HTTP counter (sentinel_http_requests_total) across status codes.
5. Recording of duration in sentinel_request_duration_seconds histogram.
"""

import logging
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from src.config import Settings
from src.main import create_app
from src.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL


@pytest.fixture
def mock_app() -> FastAPI:
    settings = Settings(
        mlflow_tracking_uri="http://mock-mlflow:5000",
        model_name="sentinel-fraud-model",
        model_alias="champion",
        request_timeout_seconds=0.1,  # Short timeout for testing
        max_request_size_bytes=4096,
    )
    app = create_app(settings)

    mock_mgr = MagicMock()
    mock_mgr.status = "ready"
    mock_mgr.model = MagicMock()
    mock_mgr.model_version = "1"
    mock_mgr.model_run_id = "test_run"
    mock_mgr.decision_threshold = 0.5
    mock_mgr.predict.return_value = (0.1, "LEGIT", None, {})
    app.state.model_manager = mock_mgr

    mock_logger = MagicMock()
    mock_logger.enqueue.return_value = True
    app.state.prediction_logger = mock_logger

    return app


@pytest.mark.asyncio
async def test_traceparent_header_propagation(
    mock_app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    """A valid W3C traceparent header must be preserved in response and logged with trace_id."""
    incoming_trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    incoming_parent_id = "00f067aa0ba902b7"
    traceparent = f"00-{incoming_trace_id}-{incoming_parent_id}-01"

    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with caplog.at_level(logging.INFO):
            response = await client.get("/healthz", headers={"traceparent": traceparent})

    assert response.status_code == 200
    assert "traceparent" in response.headers
    out_tp = response.headers["traceparent"]
    assert incoming_trace_id in out_tp

    # Check that the trace_id appeared in the log output
    trace_logged = any(incoming_trace_id in record.message for record in caplog.records)
    log_messages = [r.message for r in caplog.records]
    assert trace_logged, f"Trace ID {incoming_trace_id} not found in logs: {log_messages}"


@pytest.mark.asyncio
async def test_traceparent_generated_when_missing(
    mock_app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    """When traceparent is omitted, middleware generates a valid 32-hex trace ID and logs it."""
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with caplog.at_level(logging.INFO):
            response = await client.get("/healthz")

    assert response.status_code == 200
    assert "traceparent" in response.headers
    out_tp = response.headers["traceparent"]
    parts = out_tp.split("-")
    assert len(parts) == 4
    assert parts[0] == "00"
    assert len(parts[1]) == 32  # 32-hex trace id
    assert len(parts[2]) == 16  # 16-hex span id

    gen_trace_id = parts[1]
    trace_logged = any(gen_trace_id in record.message for record in caplog.records)
    log_messages = [r.message for r in caplog.records]
    assert trace_logged, f"Generated Trace ID {gen_trace_id} not found in logs: {log_messages}"


@pytest.mark.asyncio
async def test_traceparent_generated_when_malformed(mock_app: FastAPI) -> None:
    """Malformed traceparent is discarded and replaced with a valid fresh trace ID."""
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/healthz", headers={"traceparent": "malformed-garbage-value"})

    assert response.status_code == 200
    assert "traceparent" in response.headers
    parts = response.headers["traceparent"].split("-")
    assert len(parts) == 4
    assert parts[0] == "00"
    assert len(parts[1]) == 32


@pytest.mark.asyncio
async def test_middleware_http_metrics_tracked(mock_app: FastAPI) -> None:
    """Middleware increments HTTP counter and observes duration histogram."""
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # GET /healthz -> 200
        res200 = await client.get("/healthz")
        assert res200.status_code == 200

        # POST /v1/predict with empty payload -> 422
        res422 = await client.post("/v1/predict", json={})
        assert res422.status_code == 422

    # Check metrics
    metric_200 = HTTP_REQUESTS_TOTAL.labels(method="GET", route="/healthz", status_code="200")
    assert metric_200._value.get() >= 1.0

    metric_422 = HTTP_REQUESTS_TOTAL.labels(method="POST", route="/v1/predict", status_code="422")
    assert metric_422._value.get() >= 1.0

    # Verify duration histogram observation
    dur = HTTP_REQUEST_DURATION_SECONDS.labels(method="GET", route="/healthz", status_code="200")
    assert dur._sum.get() > 0.0
