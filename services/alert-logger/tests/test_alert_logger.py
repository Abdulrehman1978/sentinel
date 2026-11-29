"""Unit tests for Sentinel Alert Logger service."""

import json
import logging

import pytest
from alert_logger.app import create_app
from alert_logger.config import Settings
from alert_logger.metrics import ALERTS_RECEIVED_TOTAL
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient


@pytest.fixture
def test_app() -> FastAPI:
    settings = Settings(
        auth_token="test-secret-token-12345",
        max_history_size=10,
    )
    return create_app(settings)


@pytest.mark.asyncio
async def test_probes(test_app: FastAPI) -> None:
    """Test healthz and readyz endpoints."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res_h = await client.get("/healthz")
        assert res_h.status_code == 200
        assert res_h.json() == {"status": "ok"}

        res_r = await client.get("/readyz")
        assert res_r.status_code == 200
        assert res_r.json() == {"status": "ready"}


@pytest.mark.asyncio
async def test_webhook_auth_failures(test_app: FastAPI) -> None:
    """Test that missing or invalid authorization tokens return 401."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Missing header
        res1 = await client.post("/webhook", json={})
        assert res1.status_code == 401

        # Wrong token
        res2 = await client.post(
            "/webhook",
            json={},
            headers={"Authorization": "Bearer wrong-token"},
        )
        assert res2.status_code == 401

        # Wrong scheme
        res3 = await client.post(
            "/webhook",
            json={},
            headers={"Authorization": "Basic test-secret-token-12345"},
        )
        assert res3.status_code == 401


@pytest.mark.asyncio
async def test_webhook_alert_processing(
    test_app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    """Test successful ingestion, JSON logging, metrics, and audit storage."""
    payload = {
        "version": "4",
        "groupKey": "test-group",
        "status": "firing",
        "receiver": "alert-logger-webhook",
        "alerts": [
            {
                "status": "firing",
                "labels": {
                    "alertname": "InferenceAvailabilityBurnRateFast",
                    "severity": "critical",
                    "namespace": "sentinel-serving",
                },
                "annotations": {
                    "summary": "Inference availability fast burn",
                    "description": "504 error rate exceeded budget",
                    "runbook_url": "https://sentinel.local/docs/runbooks/InferenceAvailabilityBurnRateFast.md",
                },
                "startsAt": "2026-11-24T12:00:00Z",
                "fingerprint": "a1b2c3d4",
            },
            {
                "status": "resolved",
                "labels": {
                    "alertname": "PodCrashLooping",
                    "severity": "warning",
                    "namespace": "sentinel-serving",
                },
                "annotations": {
                    "summary": "Pod crash looping resolved",
                },
                "startsAt": "2026-11-24T11:50:00Z",
                "endsAt": "2026-11-24T12:05:00Z",
                "fingerprint": "e5f6g7h8",
            },
        ],
    }

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with caplog.at_level(logging.INFO):
            res = await client.post(
                "/webhook",
                json=payload,
                headers={"Authorization": "Bearer test-secret-token-12345"},
            )

    assert res.status_code == 200
    assert res.json()["processed_alerts"] == 2

    # Assert structured JSON logs were emitted
    json_logs = []
    for record in caplog.records:
        try:
            data = json.loads(record.message)
            if data.get("event") == "alertmanager_notification":
                json_logs.append(data)
        except (json.JSONDecodeError, TypeError):
            continue

    assert len(json_logs) == 2
    log1 = json_logs[0]
    assert log1["alertname"] == "InferenceAvailabilityBurnRateFast"
    assert log1["status"] == "firing"
    assert log1["severity"] == "critical"
    assert "https://sentinel.local/docs/runbooks/" in log1["runbook_url"]

    # Assert Prometheus metrics incremented
    metric_firing = ALERTS_RECEIVED_TOTAL.labels(
        alertname="InferenceAvailabilityBurnRateFast",
        status="firing",
        severity="critical",
    )
    assert metric_firing._value.get() >= 1.0

    # Query audit history
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        history_res = await client.get(
            "/v1/alerts/history",
            headers={"Authorization": "Bearer test-secret-token-12345"},
        )
        assert history_res.status_code == 200
        history = history_res.json()
        assert len(history) == 2
        assert history[0]["alertname"] == "InferenceAvailabilityBurnRateFast"


@pytest.mark.asyncio
async def test_metrics_endpoint(test_app: FastAPI) -> None:
    """Test Prometheus metrics scrape endpoint."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/metrics")
        assert res.status_code == 200
        content = res.text
        assert "sentinel_alerts_received_total" in content
        assert "sentinel_alertmanager_webhooks_total" in content
