"""Audit trail, deduplication, cooldown, and daily cap enforcement for Retrain Orchestrator."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import asyncpg


@dataclass
class TriggerDecision:
    """Result of evaluating a retrain trigger request."""

    accepted: bool
    reason: str
    dag_run_id: str | None = None


class RetrainAuditStore:
    """Persists trigger decisions in PostgreSQL retrain_audit (with in-memory test mode)."""

    def __init__(
        self,
        database_url: str,
        cooldown_seconds: int = 3600,
        max_retrains_per_day: int = 3,
    ) -> None:
        self.database_url = database_url
        self.cooldown_seconds = cooldown_seconds
        self.max_retrains_per_day = max_retrains_per_day
        self._pool: asyncpg.Pool | None = None
        self._memory_rows: list[dict[str, Any]] = []

    async def start(self) -> None:
        if self.database_url:
            self._pool = await asyncpg.create_pool(dsn=self.database_url, min_size=1, max_size=3)
            async with self._pool.acquire() as conn:
                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS retrain_audit (
                        id SERIAL PRIMARY KEY,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        source VARCHAR(64) NOT NULL,
                        fingerprint VARCHAR(128) NOT NULL,
                        alertname VARCHAR(128) NOT NULL,
                        decision VARCHAR(16) NOT NULL,
                        reason TEXT NOT NULL,
                        dag_run_id VARCHAR(128),
                        drift_report_url TEXT
                    );
                    """
                )

    async def stop(self) -> None:
        if self._pool:
            await self._pool.close()
            self._pool = None

    async def check_and_record_pending(
        self,
        source: str,
        fingerprint: str,
        alertname: str,
        drift_report_url: str = "",
    ) -> TriggerDecision:
        """Check dedup, cooldown, and daily cap; return whether trigger is allowed."""
        now = datetime.now(UTC)
        rows = await self.list_recent(limit=200)
        accepted_rows = [r for r in rows if r["decision"] == "accepted"]

        # 1. Deduplication on identical fingerprint within cooldown
        cutoff = now - timedelta(seconds=self.cooldown_seconds)
        for r in accepted_rows:
            created = r["created_at"]
            if isinstance(created, str):
                created = datetime.fromisoformat(created)
            if r["fingerprint"] == fingerprint and created >= cutoff:
                decision = TriggerDecision(
                    accepted=False,
                    reason=f"duplicate_fingerprint:{fingerprint}",
                )
                await self._insert(source, fingerprint, alertname, decision, drift_report_url)
                return decision

        # 2. Cooldown check across any accepted retrain
        if accepted_rows:
            latest = accepted_rows[0]["created_at"]
            if isinstance(latest, str):
                latest = datetime.fromisoformat(latest)
            if latest >= cutoff:
                decision = TriggerDecision(accepted=False, reason="cooldown_active")
                await self._insert(source, fingerprint, alertname, decision, drift_report_url)
                return decision

        # 3. Max retrains per 24h safety cap
        day_cutoff = now - timedelta(hours=24)
        count_24h = 0
        for r in accepted_rows:
            created = r["created_at"]
            if isinstance(created, str):
                created = datetime.fromisoformat(created)
            if created >= day_cutoff:
                count_24h += 1
        if count_24h >= self.max_retrains_per_day:
            decision = TriggerDecision(
                accepted=False,
                reason=f"max_retrains_per_day_reached:{self.max_retrains_per_day}",
            )
            await self._insert(source, fingerprint, alertname, decision, drift_report_url)
            return decision

        return TriggerDecision(accepted=True, reason="approved")

    async def record_outcome(
        self,
        source: str,
        fingerprint: str,
        alertname: str,
        decision: TriggerDecision,
        drift_report_url: str = "",
    ) -> None:
        await self._insert(source, fingerprint, alertname, decision, drift_report_url)

    async def _insert(
        self,
        source: str,
        fingerprint: str,
        alertname: str,
        decision: TriggerDecision,
        drift_report_url: str,
    ) -> None:
        status_str = "accepted" if decision.accepted else "rejected"
        if self._pool:
            async with self._pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO retrain_audit (
                        source, fingerprint, alertname, decision,
                        reason, dag_run_id, drift_report_url
                    )
                    VALUES ($1, $2, $3, $4, $5, $6, $7)
                    """,
                    source,
                    fingerprint,
                    alertname,
                    status_str,
                    decision.reason,
                    decision.dag_run_id,
                    drift_report_url,
                )
        else:
            self._memory_rows.insert(
                0,
                {
                    "id": len(self._memory_rows) + 1,
                    "created_at": datetime.now(UTC),
                    "source": source,
                    "fingerprint": fingerprint,
                    "alertname": alertname,
                    "decision": status_str,
                    "reason": decision.reason,
                    "dag_run_id": decision.dag_run_id,
                    "drift_report_url": drift_report_url,
                },
            )

    async def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        if self._pool:
            async with self._pool.acquire() as conn:
                recs = await conn.fetch(
                    """
                    SELECT id, created_at, source, fingerprint, alertname,
                           decision, reason, dag_run_id, drift_report_url
                    FROM retrain_audit
                    ORDER BY id DESC
                    LIMIT $1
                    """,
                    limit,
                )
                return [dict(r) for r in recs]
        return self._memory_rows[:limit]
