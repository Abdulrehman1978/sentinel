"""Async Bounded Prediction Logger for Sentinel Inference API.

Implements an asynchronous, bounded queue with a drop-and-count backpressure policy.
Prediction logging never blocks real-time authorization requests. If database insertion
stalls or the queue fills, records are dropped and counted in Prometheus metrics without
failing client HTTP requests.
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import Any

import asyncpg

from .config import Settings
from .metrics import (
    PREDICTIONS_LOGGED_TOTAL,
    PREDICTIONS_LOGGING_DROPPED_TOTAL,
    QUEUE_DEPTH,
)

logger = logging.getLogger("sentinel.inference.queue")


class AsyncPredictionLogger:
    """Manages bounded in-memory buffering and batch background writing to PostgreSQL."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=settings.queue_max_size)
        self.pool: asyncpg.Pool | None = None
        self._worker_task: asyncio.Task[None] | None = None
        self._running: bool = False

    async def start(self) -> None:
        """Initialize PostgreSQL connection pool and spawn background batch writer task."""
        if self._running:
            return

        db_url = self.settings.async_database_url
        if db_url.startswith("postgresql+asyncpg://"):
            db_url = db_url.replace("postgresql+asyncpg://", "postgresql://", 1)

        logger.info("Connecting async prediction log pool to PostgreSQL...")
        try:
            self.pool = await asyncio.wait_for(
                asyncpg.create_pool(
                    dsn=db_url,
                    min_size=2,
                    max_size=10,
                    command_timeout=10.0,
                ),
                timeout=2.0,
            )
            self._running = True
            self._worker_task = asyncio.create_task(self._batch_writer_loop())
            logger.info("Async prediction logger started successfully.")
        except Exception as e:
            self._running = True
            self._worker_task = asyncio.create_task(self._batch_writer_loop())
            logger.warning(
                f"Failed to initialize PostgreSQL pool for prediction logging: {e}. "
                "Inference will serve in non-logging mode."
            )
            self._running = False

    async def stop(self) -> None:
        """Gracefully drain remaining buffered records and terminate pool."""
        logger.info("Shutting down async prediction logger...")
        self._running = False
        await self._flush_remaining()

        if self._worker_task is not None:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
            self._worker_task = None

        if self.pool is not None:
            await self.pool.close()
            self.pool = None
            logger.info("PostgreSQL connection pool closed.")

    def enqueue(self, record: dict[str, Any]) -> bool:
        """Enqueue prediction log record with drop-and-count non-blocking backpressure.

        Returns:
            True if enqueued successfully, False if dropped due to queue saturation.
        """
        try:
            self.queue.put_nowait(record)
            QUEUE_DEPTH.set(self.queue.qsize())
            return True
        except asyncio.QueueFull:
            PREDICTIONS_LOGGING_DROPPED_TOTAL.inc()
            logger.warning("Prediction queue is saturated! Dropping log record (drop-and-count).")
            return False

    async def _batch_writer_loop(self) -> None:
        """Continuously drain queue in batches and bulk insert into prediction_logs."""
        batch_size = self.settings.queue_batch_size
        flush_interval = self.settings.queue_flush_interval_seconds

        while self._running:
            batch: list[dict[str, Any]] = []
            start_time = asyncio.get_event_loop().time()

            while len(batch) < batch_size:
                timeout = max(0.01, flush_interval - (asyncio.get_event_loop().time() - start_time))
                try:
                    record = await asyncio.wait_for(self.queue.get(), timeout=timeout)
                    batch.append(record)
                    self.queue.task_done()
                except TimeoutError:
                    break

            QUEUE_DEPTH.set(self.queue.qsize())
            if batch:
                await self._write_batch(batch)

    async def _flush_remaining(self) -> None:
        """Drain any remaining items in queue on graceful shutdown."""
        batch: list[dict[str, Any]] = []
        while not self.queue.empty():
            try:
                batch.append(self.queue.get_nowait())
                self.queue.task_done()
            except asyncio.QueueEmpty:
                break
        if batch:
            logger.info(f"Draining {len(batch)} remaining prediction log records to database...")
            await self._write_batch(batch)

    async def _write_batch(self, batch: list[dict[str, Any]]) -> None:
        """Execute parameterized batch insert into PostgreSQL."""
        if not self.pool or not batch:
            return

        insert_sql = """
            INSERT INTO prediction_logs (
                request_id, timestamp, model_name, model_version, model_run_id,
                raw_features, score, decision, threshold,
                shadow_score, shadow_decision, label, labeled_at, latency_ms
            ) VALUES (
                $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14
            ) ON CONFLICT (request_id) DO NOTHING;
        """
        rows = [
            (
                r["request_id"],
                datetime.fromisoformat(r["timestamp"]),
                r["model_name"],
                r["model_version"],
                r["model_run_id"],
                json.dumps(r["raw_features"]),
                float(r["score"]),
                r["decision"],
                float(r["threshold"]),
                float(r["shadow_score"]) if r.get("shadow_score") is not None else None,
                r.get("shadow_decision"),
                r.get("label"),
                datetime.fromisoformat(r["labeled_at"]) if r.get("labeled_at") else None,
                float(r["latency_ms"]),
            )
            for r in batch
        ]

        try:
            async with self.pool.acquire() as conn:
                await conn.executemany(insert_sql, rows)
            PREDICTIONS_LOGGED_TOTAL.inc(len(rows))
        except Exception as e:
            logger.error(f"Failed to persist batch of {len(rows)} prediction logs to DB: {e}")
            PREDICTIONS_LOGGING_DROPPED_TOTAL.inc(len(rows))
