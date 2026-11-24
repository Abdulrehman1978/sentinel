"""Unit tests for W3C traceparent context propagation, JSON logging, and middleware metrics.

Validates:
1. Extraction of incoming W3C traceparent header.
2. Structured JSON log emission with trace_id field.
3. Rejection of all-zero trace and span IDs per W3C specification.
4. Route label templating and protection against raw-path cardinality explosion.
5. Incrementing middleware HTTP counter (sentinel_http_requests_total) across status codes.
6. Recording of duration in sentinel_request_duration_seconds histogram.
"""

import json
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
async def test_traceparent_header_propagation_and_json_logging(
    mock_app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    """A valid traceparent is preserved and emitted in structured JSON request logs."""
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

    # Assert request log is valid JSON containing the trace_id field
    json_logs = []
    for record in caplog.records:
        try:
            data = json.loads(record.message)
            if data.get("event") == "http_request":
                json_logs.append(data)
        except (json.JSONDecodeError, TypeError):
            continue

    assert len(json_logs) >= 1, f"No JSON http_request log found in records: {caplog.text}"
    req_log = json_logs[0]
    assert req_log["trace_id"] == incoming_trace_id
    assert req_log["method"] == "GET"
    assert req_log["route"] == "/healthz"
    assert req_log["status_code"] == 200
    assert req_log["duration_s"] >= 0.0


@pytest.mark.asyncio
async def test_traceparent_generated_when_missing_json_log(
    mock_app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    """When traceparent is omitted, middleware generates a valid trace ID and logs JSON."""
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
    assert len(parts[1]) == 32
    assert len(parts[2]) == 16

    gen_trace_id = parts[1]

    # Find JSON log with the generated trace_id
    json_logs = [
        json.loads(r.message)
        for r in caplog.records
        if r.message.startswith('{"event": "http_request"')
    ]
    assert len(json_logs) >= 1
    assert json_logs[0]["trace_id"] == gen_trace_id


@pytest.mark.asyncio
async def test_traceparent_all_zero_ids_rejected(mock_app: FastAPI) -> None:
    """Per W3C spec, all-zero trace ID or all-zero parent ID must be rejected and replaced."""
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. All-zero trace ID
        zero_trace = "00-00000000000000000000000000000000-00f067aa0ba902b7-01"
        res1 = await client.get("/healthz", headers={"traceparent": zero_trace})
        out1 = res1.headers["traceparent"].split("-")
        assert out1[1] != "00000000000000000000000000000000"
        assert len(out1[1]) == 32

        # 2. All-zero span ID
        zero_span = "00-4bf92f3577b34da6a3ce929d0e0e4736-0000000000000000-01"
        res2 = await client.get("/healthz", headers={"traceparent": zero_span})
        out2 = res2.headers["traceparent"].split("-")
        assert out2[2] != "0000000000000000"
        assert len(out2[2]) == 16

        # 3. All-zero both
        zero_both = "00-00000000000000000000000000000000-0000000000000000-00"
        res3 = await client.get("/healthz", headers={"traceparent": zero_both})
        out3 = res3.headers["traceparent"].split("-")
        assert out3[1] != "00000000000000000000000000000000"
        assert out3[2] != "0000000000000000"


@pytest.mark.asyncio
async def test_route_template_label_prevents_cardinality_explosion(mock_app: FastAPI) -> None:
    """Unrouted paths must map to route='unmatched' instead of polluting Prometheus cardinality."""
    transport = ASGITransport(app=mock_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res404 = await client.get("/random-unmatched-path-c9f1e8")
        assert res404.status_code == 404

    # Check metric is recorded under route="unmatched"
    metric = HTTP_REQUESTS_TOTAL.labels(method="GET", route="unmatched", status_code="404")
    assert metric._value.get() >= 1.0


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
