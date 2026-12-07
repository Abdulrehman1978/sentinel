"""Unit tests for Sentinel Drift & Quality Monitor."""

from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest
from drift_monitor.config import Settings
from drift_monitor.evaluator import HysteresisTracker, evaluate_window, ks_prediction_drift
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
    # PSI per feature: the shifted numeric features exceed the 0.2 threshold
    assert res.feature_drifted is True
    assert res.feature_scores["amount"] >= 0.2
    # KS on scores: disjoint distributions -> statistic 1.0, tiny p-value
    assert res.prediction_drifted is True
    assert res.prediction_drift_score == pytest.approx(1.0)
    assert res.prediction_ks_p_value is not None and res.prediction_ks_p_value < 0.01


def _window(rng: np.random.Generator, n: int, score_low: float, score_high: float) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "amount": rng.normal(100.0, 15.0, n),
            "oldbalanceOrg": rng.normal(500.0, 50.0, n),
            "oldbalanceDest": rng.normal(200.0, 20.0, n),
            "type": rng.choice(["PAYMENT", "CASH_OUT", "TRANSFER"], n),
            "fraud_probability": rng.uniform(score_low, score_high, n),
        }
    )


def test_evaluate_window_stable_traffic_does_not_drift() -> None:
    # 2,000 rows matches the monitor's reference window; at this size stable KS statistics
    # sit around 0.03 (p99 ~0.05), well under the 0.1 effect-size gate.
    rng = np.random.default_rng(0)
    ref = _window(rng, 2000, 0.01, 0.1)
    cur = _window(rng, 2000, 0.01, 0.1)
    res = evaluate_window(
        reference_df=ref,
        current_df=cur,
        feature_columns=["amount", "oldbalanceOrg", "oldbalanceDest", "type"],
        hysteresis=HysteresisTracker(required_windows=1),
    )
    assert res.feature_drifted is False
    assert res.prediction_drifted is False
    assert res.window_drifted is False
    assert res.alert_active is False
    assert all(score < 0.2 for score in res.feature_scores.values())
    assert res.prediction_ks_p_value is not None and res.prediction_ks_p_value >= 0.01


def test_evaluate_window_score_shift_alone_triggers_drift() -> None:
    """Concept drift: inputs unchanged but the model's score distribution moves."""
    rng = np.random.default_rng(11)
    ref = _window(rng, 500, 0.01, 0.1)
    cur = _window(rng, 500, 0.3, 0.6)
    res = evaluate_window(
        reference_df=ref,
        current_df=cur,
        feature_columns=["amount", "oldbalanceOrg", "oldbalanceDest", "type"],
        hysteresis=HysteresisTracker(required_windows=1),
    )
    assert res.feature_drifted is False
    assert res.prediction_drifted is True
    assert res.window_drifted is True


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


def test_ks_false_alarm_rate_on_stable_scores_is_low() -> None:
    """Across 500 stable windows the KS gate should rarely fire (p<0.01 alone gives ~1%)."""
    fired = 0
    for seed in range(500):
        rng = np.random.default_rng(seed)
        ref = pd.Series(rng.uniform(0.01, 0.1, 500))
        cur = pd.Series(rng.uniform(0.01, 0.1, 500))
        result = ks_prediction_drift(ref, cur)
        assert result is not None
        fired += int(result.drifted)
    assert fired / 500 <= 0.01


def test_ks_effect_size_gate_ignores_negligible_shift_on_large_windows() -> None:
    """A tiny score shift is 'significant' with 20k samples but below the 0.1 effect size."""
    rng = np.random.default_rng(3)
    ref = pd.Series(rng.uniform(0.01, 0.1, 20_000))
    cur = pd.Series(rng.uniform(0.0145, 0.1045, 20_000))
    result = ks_prediction_drift(ref, cur)
    assert result is not None
    assert result.p_value < 0.01
    assert result.statistic < 0.1
    assert result.drifted is False


def test_ks_returns_none_for_empty_scores() -> None:
    assert ks_prediction_drift(pd.Series([], dtype=float), pd.Series([0.5])) is None
