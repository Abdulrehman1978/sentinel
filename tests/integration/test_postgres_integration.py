import os
import socket
from pathlib import Path
from uuid import uuid4

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from src.config import Settings
from src.logging_queue import AsyncPredictionLogger

TEST_DB_URL = os.getenv(
    "SENTINEL_TEST_DATABASE_URL",
    "postgresql://sentinel:sentinel_password@localhost:5432/sentinel_test",
)
ALEMBIC_INI_PATH = (
    Path(__file__).parent.parent.parent / "services" / "inference-api" / "alembic.ini"
)


def is_postgres_available() -> bool:
    try:
        with socket.create_connection(("localhost", 5432), timeout=0.5):
            return True
    except OSError:
        return False


@pytest.fixture(scope="module")
def run_migrations() -> None:
    """Run Alembic migrations on test database prior to integration assertions."""
    if not is_postgres_available():
        pytest.skip("PostgreSQL offline on localhost:5432 - run 'make storage-up'")
    alembic_cfg = Config(str(ALEMBIC_INI_PATH))
    alembic_cfg.set_main_option("sqlalchemy.url", TEST_DB_URL)
    command.upgrade(alembic_cfg, "head")


@pytest.mark.asyncio
async def test_async_prediction_logger_end_to_end_against_real_postgres(
    run_migrations: None,
) -> None:
    """Verify AsyncPredictionLogger flushes batch records to PostgreSQL prediction_logs table."""
    clean_url = TEST_DB_URL
    if clean_url.startswith("postgresql+psycopg2://"):
        clean_url = clean_url.replace("postgresql+psycopg2://", "postgresql://", 1)

    conn = await asyncpg.connect(clean_url)
    await conn.execute("DELETE FROM prediction_logs WHERE model_name = 'integration-test-model'")

    settings = Settings(
        async_database_url=clean_url,
        queue_batch_size=5,
        queue_flush_interval_seconds=0.2,
    )
    logger = AsyncPredictionLogger(settings)
    await logger.start()

    test_ids = [str(uuid4()) for _ in range(10)]
    for i, req_id in enumerate(test_ids):
        record = {
            "request_id": req_id,
            "timestamp": "2026-11-21T12:00:00Z",
            "model_name": "integration-test-model",
            "model_version": "v1",
            "model_run_id": "test_run_123",
            "raw_features": {"step": 1, "amount": 500.0 + i},
            "score": 0.85 if i % 2 == 0 else 0.15,
            "decision": "FRAUD" if i % 2 == 0 else "LEGITIMATE",
            "threshold": 0.78,
            "shadow_score": 0.20,
            "shadow_decision": "LEGITIMATE",
            "label": None,
            "labeled_at": None,
            "latency_ms": 1.25,
        }
        enqueued = logger.enqueue(record)
        assert enqueued is True

    await logger.stop()

    rows = await conn.fetch(
        "SELECT request_id, model_name, score, decision, shadow_score FROM prediction_logs "
        "WHERE model_name = 'integration-test-model' ORDER BY request_id"
    )
    assert len(rows) == 10

    logger_dup = AsyncPredictionLogger(settings)
    await logger_dup.start()
    dup_record = {
        "request_id": test_ids[0],
        "timestamp": "2026-11-21T12:00:00Z",
        "model_name": "integration-test-model",
        "model_version": "v1",
        "model_run_id": "test_run_123",
        "raw_features": {"step": 1, "amount": 500.0},
        "score": 0.99,
        "decision": "FRAUD",
        "threshold": 0.78,
        "shadow_score": 0.20,
        "shadow_decision": "LEGITIMATE",
        "label": None,
        "labeled_at": None,
        "latency_ms": 1.25,
    }
    logger_dup.enqueue(dup_record)
    await logger_dup.stop()

    rows_after_dup = await conn.fetch(
        "SELECT request_id, score FROM prediction_logs WHERE request_id = $1", test_ids[0]
    )
    assert len(rows_after_dup) == 1
    assert rows_after_dup[0]["score"] == 0.85

    await conn.execute("DELETE FROM prediction_logs WHERE model_name = 'integration-test-model'")
    await conn.close()
