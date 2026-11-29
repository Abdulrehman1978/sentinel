"""Delayed ground-truth label emitter writing to prediction_logs via least-privilege DB role."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

import asyncpg

logger = logging.getLogger("sentinel.traffic.labels")


@dataclass(order=True)
class PendingLabel:
    """Scheduled label update ordered by due monotonic timestamp."""

    due_at: float
    request_id: str
    actual_label: int


class DelayedLabelEmitter:
    """Emits delayed true labels directly to PostgreSQL prediction_logs."""

    def __init__(self, database_url: str, delay_seconds: float = 30.0) -> None:
        self.database_url = database_url
        self.delay_seconds = delay_seconds
        self._queue: asyncio.PriorityQueue[PendingLabel] = asyncio.PriorityQueue()
        self._pool: asyncpg.Pool | None = None
        self._task: asyncio.Task[None] | None = None
        self._running = False
        self.emitted_count = 0
        self.failed_count = 0

    async def start(self) -> None:
        """Initialize DB pool (if configured) and start background label flusher."""
        if self.database_url:
            self._pool = await asyncpg.create_pool(
                dsn=self.database_url,
                min_size=1,
                max_size=4,
            )
        self._running = True
        self._task = asyncio.create_task(self._worker())

    async def stop(self) -> None:
        """Stop background worker and close DB pool."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        if self._pool:
            await self._pool.close()
            self._pool = None

    async def schedule(self, request_id: str, actual_label: int) -> None:
        """Schedule a true label update after delay_seconds."""
        due_at = time.monotonic() + self.delay_seconds
        await self._queue.put(
            PendingLabel(due_at=due_at, request_id=request_id, actual_label=actual_label)
        )

    async def flush_due_once(self) -> int:
        """Flush all currently due labels; returns number emitted."""
        flushed = 0
        now = time.monotonic()
        while not self._queue.empty():
            item = self._queue.get_nowait()
            if item.due_at > now:
                await self._queue.put(item)
                break
            await self._write_label(item.request_id, item.actual_label)
            flushed += 1
        return flushed

    async def _write_label(self, request_id: str, actual_label: int) -> None:
        if not self._pool:
            self.emitted_count += 1
            return
        try:
            async with self._pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE prediction_logs
                    SET actual_label = $1, label_arrived_at = NOW()
                    WHERE request_id = $2
                    """,
                    actual_label,
                    request_id,
                )
            self.emitted_count += 1
        except Exception as exc:
            self.failed_count += 1
            logger.warning("Failed to update delayed label for %s: %s", request_id, exc)

    async def _worker(self) -> None:
        while self._running:
            try:
                await self.flush_due_once()
                await asyncio.sleep(0.5)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Delayed label worker error: %s", exc)
                await asyncio.sleep(1.0)
