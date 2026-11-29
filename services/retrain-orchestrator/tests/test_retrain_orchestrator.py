"""Unit tests for Sentinel Retrain Orchestrator."""

from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from retrain_orchestrator.config import Settings
from retrain_orchestrator.main import create_app


def test_orchestrator_requires_auth_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SENTINEL_RETRAIN_AUTH_TOKEN", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]


@pytest.mark.asyncio
async def test_webhook_dedup_cooldown_and_daily_cap() -> None:
    app = create_app(
        Settings(
            auth_token="orch-secret-token",
            cooldown_seconds=3600,
            max_retrains_per_day=2,
        )
    )
    app.state.trigger_airflow = AsyncMock(side_effect=["run-1", "run-2", "run-3"])
    headers = {"Authorization": "Bearer orch-secret-token"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.get("/healthz")).status_code == 200
        assert (await client.get("/readyz")).status_code == 200

        # Unauthenticated webhook fails closed
        r_unauth = await client.post("/webhook", json={"alerts": []})
        assert r_unauth.status_code == 401

        payload = {
            "status": "firing",
            "alerts": [
                {
                    "status": "firing",
                    "labels": {"alertname": "ModelDataDriftDetected", "severity": "warning"},
                    "annotations": {"drift_report_url": "s3://sentinel-drift/report.html"},
                    "fingerprint": "fp-drift-001",
                }
            ],
        }
        # First alert triggers retrain
        r1 = await client.post("/webhook", json=payload, headers=headers)
        assert r1.status_code == 200
        assert r1.json()["results"][0]["decision"] == "accepted"
        assert r1.json()["results"][0]["dag_run_id"] == "run-1"

        # Duplicate alert with same fingerprint is rejected (idempotent)
        r2 = await client.post("/webhook", json=payload, headers=headers)
        assert r2.status_code == 200
        assert r2.json()["results"][0]["decision"] == "rejected"
        assert "duplicate_fingerprint" in r2.json()["results"][0]["reason"]

        # Different fingerprint during cooldown is rejected
        payload2 = {
            "status": "firing",
            "alerts": [
                {
                    "status": "firing",
                    "labels": {"alertname": "ModelQualityDegraded", "severity": "critical"},
                    "fingerprint": "fp-qual-002",
                }
            ],
        }
        r3 = await client.post("/webhook", json=payload2, headers=headers)
        assert r3.status_code == 200
        assert r3.json()["results"][0]["decision"] == "rejected"
        assert r3.json()["results"][0]["reason"] == "cooldown_active"

        # Audit history persisted
        hist = (await client.get("/v1/retrains", headers=headers)).json()
        assert len(hist) == 3

        # Metrics endpoint exposes counter
        metrics = (await client.get("/metrics")).text
        assert "sentinel_retrain_triggers_total" in metrics


@pytest.mark.asyncio
async def test_manual_retrain_and_daily_cap() -> None:
    app = create_app(
        Settings(
            auth_token="orch-secret-token",
            cooldown_seconds=0,
            max_retrains_per_day=1,
        )
    )
    app.state.trigger_airflow = AsyncMock(side_effect=["manual-run-1", "manual-run-2"])
    headers = {"Authorization": "Bearer orch-secret-token"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r1 = await client.post(
            "/v1/retrain",
            json={"reason": "operator_test", "sample_size": 10000},
            headers=headers,
        )
        assert r1.status_code == 200
        assert r1.json()["dag_run_id"] == "manual-run-1"

        # Second manual trigger hits max_retrains_per_day=1
        r2 = await client.post(
            "/v1/retrain",
            json={"reason": "operator_test_2"},
            headers=headers,
        )
        assert r2.status_code == 429
