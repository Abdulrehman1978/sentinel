"""Tests for async prediction queue drop-and-count behavior and graceful flushing."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from src.config import Settings
from src.logging_queue import AsyncPredictionLogger
from src.metrics import PREDICTIONS_LOGGING_DROPPED_TOTAL


@pytest.mark.asyncio
async def test_queue_drop_and_count_on_saturation() -> None:
    """Verify that a full queue drops and counts records without raising exceptions."""
    settings = Settings(
        queue_max_size=2,  # Tiny queue to test saturation
        queue_batch_size=10,
        queue_flush_interval_seconds=1.0,
    )
    logger_queue = AsyncPredictionLogger(settings)

    # Do not start background worker so queue fills up immediately
    record1 = {"request_id": "req-1", "timestamp": "2026-11-21T00:00:00Z"}
    record2 = {"request_id": "req-2", "timestamp": "2026-11-21T00:00:00Z"}
    record3 = {"request_id": "req-3", "timestamp": "2026-11-21T00:00:00Z"}

    res1 = logger_queue.enqueue(record1)
    res2 = logger_queue.enqueue(record2)

    assert res1 is True
    assert res2 is True
    assert logger_queue.queue.full()

    # Get baseline dropped count
    before_dropped = PREDICTIONS_LOGGING_DROPPED_TOTAL._value.get()

    # 3rd record exceeds bounded capacity -> must drop and count without raising
    res3 = logger_queue.enqueue(record3)
    assert res3 is False

    after_dropped = PREDICTIONS_LOGGING_DROPPED_TOTAL._value.get()
    assert after_dropped == before_dropped + 1


@pytest.mark.asyncio
async def test_queue_graceful_drain_on_stop() -> None:
    """Verify remaining buffered records are drained before shutdown."""
    settings = Settings(queue_max_size=10)
    logger_queue = AsyncPredictionLogger(settings)

    mock_pool = MagicMock()
    mock_conn = AsyncMock()
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = mock_conn
    mock_ctx.__aexit__.return_value = None
    mock_pool.acquire.return_value = mock_ctx
    mock_pool.close = AsyncMock()
    logger_queue.pool = mock_pool

    logger_queue.enqueue(
        {
            "request_id": "req-drain-1",
            "timestamp": "2026-11-21T00:00:00+00:00",
            "model_name": "test",
            "model_version": "1",
            "model_run_id": "r1",
            "raw_features": {},
            "score": 0.5,
            "decision": "LEGITIMATE",
            "threshold": 0.78,
            "latency_ms": 1.0,
        }
    )

    await logger_queue.stop()
    assert logger_queue.queue.empty()
    assert mock_conn.executemany.call_count == 1


@pytest.mark.asyncio
async def test_queue_start_pool_failure_handled_gracefully() -> None:
    """Verify pool connection failure is caught without crashing inference."""
    settings = Settings(async_database_url="postgresql+asyncpg://invalid:5432/db")
    logger_queue = AsyncPredictionLogger(settings)

    with patch("asyncpg.create_pool", side_effect=OSError("Database unreachable")):
        await logger_queue.start()

    assert logger_queue.pool is None
    assert logger_queue._running is False
    # Stop should complete without error
    await logger_queue.stop()


@pytest.mark.asyncio
async def test_queue_write_batch_db_error_increments_dropped() -> None:
    """Verify database write failure increments PREDICTIONS_LOGGING_DROPPED_TOTAL."""
    settings = Settings(queue_max_size=10)
    logger_queue = AsyncPredictionLogger(settings)

    mock_pool = MagicMock()
    mock_conn = AsyncMock()
    mock_conn.executemany.side_effect = Exception("Disk full / DB dead")
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = mock_conn
    mock_ctx.__aexit__.return_value = None
    mock_pool.acquire.return_value = mock_ctx
    logger_queue.pool = mock_pool

    before = PREDICTIONS_LOGGING_DROPPED_TOTAL._value.get()
    sample_batch = [
        {
            "request_id": f"req-err-{i}",
            "timestamp": "2026-11-21T00:00:00+00:00",
            "model_name": "test",
            "model_version": "1",
            "model_run_id": "r1",
            "raw_features": {},
            "score": 0.5,
            "decision": "LEGITIMATE",
            "threshold": 0.78,
            "latency_ms": 1.0,
        }
        for i in range(3)
    ]

    await logger_queue._write_batch(sample_batch)
    after = PREDICTIONS_LOGGING_DROPPED_TOTAL._value.get()
    assert after == before + 3


@pytest.mark.asyncio
async def test_queue_batch_writer_loop_execution() -> None:
    """Verify _batch_writer_loop continuously drains batches and bulk inserts to DB."""
    import asyncio

    settings = Settings(
        queue_max_size=10,
        queue_batch_size=2,
        queue_flush_interval_seconds=0.05,
        async_database_url="postgresql+asyncpg://sentinel:pwd@localhost:5432/db",
    )
    logger_queue = AsyncPredictionLogger(settings)

    mock_pool = MagicMock()
    mock_conn = AsyncMock()
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = mock_conn
    mock_ctx.__aexit__.return_value = None
    mock_pool.acquire.return_value = mock_ctx
    mock_pool.close = AsyncMock()

    with patch("asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool):
        await logger_queue.start()
        assert logger_queue._running is True
        assert logger_queue.pool == mock_pool

        # Calling start again when already running is a no-op
        await logger_queue.start()

        # Enqueue 2 items to trigger batch_size flush
        record1 = {
            "request_id": "req-loop-1",
            "timestamp": "2026-11-21T00:00:00+00:00",
            "model_name": "test",
            "model_version": "1",
            "model_run_id": "r1",
            "raw_features": {},
            "score": 0.5,
            "decision": "LEGITIMATE",
            "threshold": 0.78,
            "latency_ms": 1.0,
        }
        record2 = {
            "request_id": "req-loop-2",
            "timestamp": "2026-11-21T00:00:00+00:00",
            "model_name": "test",
            "model_version": "1",
            "model_run_id": "r1",
            "raw_features": {},
            "score": 0.9,
            "decision": "FRAUD",
            "threshold": 0.78,
            "latency_ms": 1.2,
        }
        logger_queue.enqueue(record1)
        logger_queue.enqueue(record2)

        # Allow worker loop to run and flush
        await asyncio.sleep(0.1)

        await logger_queue.stop()
        assert logger_queue.queue.empty()
        assert mock_conn.executemany.call_count >= 1
