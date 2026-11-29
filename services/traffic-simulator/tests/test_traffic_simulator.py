"""Unit tests for Sentinel Traffic Simulator."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient
from traffic_simulator.config import Settings
from traffic_simulator.generator import TransactionGenerator
from traffic_simulator.label_emitter import DelayedLabelEmitter
from traffic_simulator.main import create_app


def test_seeded_determinism() -> None:
    """Identical seeds must produce identical transaction sequences and labels."""
    g1 = TransactionGenerator(seed=123)
    g2 = TransactionGenerator(seed=123)
    seq1 = [g1.next_transaction() for _ in range(25)]
    seq2 = [g2.next_transaction() for _ in range(25)]
    assert seq1 == seq2

    g1.reset_seed(123)
    assert g1.next_transaction() == seq1[0]


def test_drift_injections_and_timestamps() -> None:
    """Drift injections must mutate distributions and record UTC timestamps."""
    gen = TransactionGenerator(seed=42)
    ev1 = gen.inject_drift("covariate_shift", amount_multiplier=20.0)
    assert ev1.drift_type == "covariate_shift"
    assert ev1.active is True
    assert ev1.timestamp.endswith("+00:00")

    tx = gen.next_transaction()
    assert tx.payload["amount"] > 0

    ev2 = gen.inject_drift("new_category_rate", new_category_rate=1.0, emit_unseen_literal=True)
    assert ev2.active is True
    assert gen.next_transaction().payload["type"] == "CRYPTO_WIRE"

    ev3 = gen.inject_drift("concept_drift")
    assert ev3.active is True
    assert len(gen.drift.injections) == 3

    # Sample several concept-drift transactions
    gen.inject_drift("new_category_rate", new_category_rate=0.0)
    labels = [gen.next_transaction().true_label for _ in range(30)]
    assert any(lbl in (0, 1) for lbl in labels)

    reset_ev = gen.reset_drift()
    assert reset_ev.active is False
    assert gen.drift.covariate_shift is False
    assert gen.drift.concept_drift is False
    assert gen.drift.new_category_rate == 0.0


def test_traffic_patterns() -> None:
    gen = TransactionGenerator(seed=7)
    assert gen.effective_rps(10.0, "steady", 0) == 10.0
    assert gen.effective_rps(10.0, "spike", 1) == 30.0
    assert gen.effective_rps(10.0, "spike", 10) == 10.0
    assert gen.effective_rps(10.0, "diurnal", 15) >= 0.5


@pytest.mark.asyncio
async def test_delayed_label_emitter_lifecycle() -> None:
    """Delayed labels flush only after delay_seconds has elapsed."""
    emitter = DelayedLabelEmitter(database_url="", delay_seconds=0.05)
    await emitter.start()
    await emitter.schedule("req-1", 1)
    assert await emitter.flush_due_once() == 0
    await asyncio.sleep(0.1)
    await emitter.flush_due_once()
    await emitter.stop()
    assert emitter.emitted_count == 1


@pytest.mark.asyncio
async def test_delayed_label_emitter_db_write() -> None:
    """DB write path executes UPDATE prediction_logs when pool is present."""
    emitter = DelayedLabelEmitter(database_url="postgresql://u:p@h/d", delay_seconds=0.0)
    mock_conn = AsyncMock()
    mock_acquire = MagicMock()
    mock_acquire.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_acquire.__aexit__ = AsyncMock(return_value=False)
    mock_pool = MagicMock()
    mock_pool.acquire.return_value = mock_acquire
    emitter._pool = mock_pool

    await emitter.schedule("req-db-1", 1)
    flushed = await emitter.flush_due_once()
    assert flushed == 1
    assert emitter.emitted_count == 1
    mock_conn.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_simulator_endpoints_and_auth() -> None:
    app = create_app(Settings(auth_token="sim-test-token", seed=99))
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.get("/healthz")).status_code == 200
        assert (await client.get("/readyz")).status_code == 200
        assert (await client.get("/metrics")).status_code == 200

        # Unauthenticated or wrong token fails closed
        r_unauth = await client.post("/v1/drift/inject", json={"drift_type": "covariate_shift"})
        assert r_unauth.status_code == 401
        r_bad = await client.post(
            "/v1/drift/inject",
            json={"drift_type": "covariate_shift"},
            headers={"Authorization": "Bearer wrong"},
        )
        assert r_bad.status_code == 401

        headers = {"Authorization": "Bearer sim-test-token"}
        r_inj = await client.post(
            "/v1/drift/inject",
            json={"drift_type": "covariate_shift", "amount_multiplier": 15.0},
            headers=headers,
        )
        assert r_inj.status_code == 200
        injs = (await client.get("/v1/injections")).json()
        assert len(injs) == 1
        assert injs[0]["drift_type"] == "covariate_shift"

        r_start = await client.post(
            "/v1/stream/start",
            json={"rps": 1.0, "pattern": "steady"},
            headers=headers,
        )
        assert r_start.status_code == 200
        assert (await client.post("/v1/stream/stop", headers=headers)).status_code == 200

        r_reset = await client.post("/v1/drift/reset", headers=headers)
        assert r_reset.status_code == 200
        st = (await client.get("/v1/status")).json()
        assert st["drift"]["covariate_shift"] is False
