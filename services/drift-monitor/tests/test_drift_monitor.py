"""Unit tests for Sentinel Drift & Quality Monitor."""

from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest
from drift_monitor.config import Settings
from drift_monitor.evaluator import HysteresisTracker, evaluate_window
from drift_monitor.main import create_app
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError


def test_drift_settings_fail_closed_s3(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SENTINEL_DRIFT_AWS_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("SENTINEL_DRIFT_AWS_SECRET_ACCESS_KEY", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_hysteresis_prevents_flapping() -> None:
    tracker = HysteresisTracker(required_windows=3, clear_windows=2)
    assert tracker.update(True) is False
    assert tracker.update(True) is False
    # 3rd consecutive drifted window fires alert
    assert tracker.update(True) is True
    # Single clean window does not clear
    assert tracker.update(False) is True
    # 2nd consecutive clean window clears
    assert tracker.update(False) is False


def test_evaluate_window_detects_drift_and_pr_auc() -> None:
    rng = np.random.default_rng(42)
    n = 60
    ref = pd.DataFrame(
        {
            "amount": rng.normal(100.0, 15.0, n),
            "oldbalanceOrg": rng.normal(500.0, 50.0, n),
            "oldbalanceDest": rng.normal(200.0, 20.0, n),
            "type": ["PAYMENT"] * 30 + ["CASH_OUT"] * 30,
            "fraud_probability": rng.uniform(0.01, 0.1, n),
        }
    )
    cur = pd.DataFrame(
        {
            "amount": rng.normal(50000.0, 5000.0, n),
            "oldbalanceOrg": rng.normal(90000.0, 5000.0, n),
            "oldbalanceDest": rng.normal(200.0, 20.0, n),
            "type": ["DEBIT"] * 60,
            "fraud_probability": rng.uniform(0.7, 0.99, n),
            "actual_label": [1 if i % 3 == 0 else 0 for i in range(n)],
        }
    )
    mock_s3 = MagicMock()
    tracker = HysteresisTracker(required_windows=1)
    res = evaluate_window(
        reference_df=ref,
        current_df=cur,
        feature_columns=["amount", "oldbalanceOrg", "oldbalanceDest", "type"],
        drift_share_threshold=0.3,
        hysteresis=tracker,
        s3_client=mock_s3,
        drift_bucket="sentinel-drift",
    )
    assert res.window_drifted is True
    assert res.alert_active is True
    assert res.drift_share >= 0.5
    assert res.rolling_pr_auc is not None
    assert res.label_coverage == 1.0
    assert res.report_s3_uri.startswith("s3://sentinel-drift/reports/")
    assert mock_s3.upload_file.call_count == 2


@pytest.mark.asyncio
async def test_drift_monitor_endpoints() -> None:
    app = create_app(Settings(require_s3_credentials=False))
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.get("/healthz")).status_code == 200
        assert (await client.get("/readyz")).status_code == 200
        assert (await client.get("/metrics")).status_code == 200
        st = await client.get("/v1/status")
        assert st.status_code == 200
        assert st.json()["alert_active"] is False
        ev = await client.post("/v1/evaluate")
        assert ev.status_code == 200
        assert ev.json()["evaluated"] is False


@pytest.mark.asyncio
async def test_drift_monitor_run_once_with_mock_pool() -> None:
    from unittest.mock import AsyncMock

    rng = np.random.default_rng(7)
    n = 35
    rows = [
        {
            "amount": float(rng.normal(100.0, 10.0)),
            "oldbalanceOrg": float(rng.normal(400.0, 20.0)),
            "oldbalanceDest": float(rng.normal(200.0, 15.0)),
            "type": "PAYMENT" if i % 2 == 0 else "CASH_OUT",
            "fraud_probability": 0.05,
            "actual_label": 1 if i % 5 == 0 else 0,
        }
        for i in range(n)
    ]
    mock_conn = AsyncMock()
    mock_conn.fetch = AsyncMock(return_value=rows)
    mock_acquire = MagicMock()
    mock_acquire.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_acquire.__aexit__ = AsyncMock(return_value=False)
    mock_pool = MagicMock()
    mock_pool.acquire.return_value = mock_acquire

    app = create_app(Settings(require_s3_credentials=False, min_samples=10))
    app.state.state["pool"] = mock_pool
    res = await app.state.run_once()
    assert res is not None
    assert res.sample_count == n
