"""FastAPI application for Sentinel Retrain Orchestrator."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from pydantic import BaseModel, Field

from .audit import RetrainAuditStore, TriggerDecision
from .config import Settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("sentinel.retrain.orchestrator")

RETRAIN_TRIGGERS_TOTAL = Counter(
    "sentinel_retrain_triggers_total",
    "Total retrain trigger decisions by outcome and reason",
    ["decision", "reason"],
)

security = HTTPBearer(auto_error=False)


class AlertItem(BaseModel):
    status: str = "firing"
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    fingerprint: str = ""


class AlertmanagerWebhook(BaseModel):
    status: str = "firing"
    alerts: list[AlertItem] = Field(default_factory=list)


class ManualRetrainRequest(BaseModel):
    reason: str = Field(default="manual_operator_trigger", min_length=1)
    drift_report_url: str = ""
    sample_size: int | None = None


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings()
    store = RetrainAuditStore(
        database_url=cfg.database_url,
        cooldown_seconds=cfg.cooldown_seconds,
        max_retrains_per_day=cfg.max_retrains_per_day,
    )

    def verify_auth(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
    ) -> str:
        if not credentials or credentials.scheme.lower() != "bearer":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing token")
        if credentials.credentials != cfg.auth_token:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
        return credentials.credentials

    AuthDep = Annotated[str, Depends(verify_auth)]

    async def _trigger_airflow(
        reason: str,
        drift_report_url: str,
        sample_size: int | None = None,
    ) -> str:
        dag_run_id = f"sentinel_{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}_{uuid4().hex[:6]}"
        conf: dict[str, Any] = {
            "trigger_reason": reason,
            "drift_report_url": drift_report_url,
        }
        if sample_size is not None:
            conf["sample_size"] = sample_size

        url = f"{cfg.airflow_url.rstrip('/')}/api/v1/dags/{cfg.airflow_dag_id}/dagRuns"
        auth = (
            httpx.BasicAuth(cfg.airflow_username, cfg.airflow_password)
            if cfg.airflow_username and cfg.airflow_password
            else httpx.USE_CLIENT_DEFAULT
        )
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                url,
                json={"dag_run_id": dag_run_id, "conf": conf},
                auth=auth,
            )
            resp.raise_for_status()
        return dag_run_id

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await store.start()
        try:
            yield
        finally:
            await store.stop()

    app = FastAPI(title="Sentinel Retrain Orchestrator", version="1.0.0", lifespan=lifespan)
    app.state.store = store
    app.state.trigger_airflow = _trigger_airflow

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz() -> dict[str, str]:
        return {"status": "ready"}

    @app.get("/metrics")
    async def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/v1/retrains")
    async def list_retrains(_token: AuthDep, limit: int = 50) -> list[dict[str, Any]]:
        rows = await store.list_recent(limit=limit)
        for r in rows:
            if isinstance(r.get("created_at"), datetime):
                r["created_at"] = r["created_at"].isoformat()
        return rows

    @app.post("/webhook")
    async def receive_alertmanager(
        payload: AlertmanagerWebhook,
        _token: AuthDep,
    ) -> dict[str, Any]:
        results: list[dict[str, Any]] = []
        for alert in payload.alerts:
            alertname = alert.labels.get("alertname", "UnknownDriftAlert")
            if alert.status != "firing":
                results.append(
                    {"alertname": alertname, "decision": "ignored", "reason": "resolved"}
                )
                continue

            fingerprint = alert.fingerprint or f"{alertname}:{alert.labels.get('severity', 'warn')}"
            report_url = alert.annotations.get("drift_report_url", "")
            check = await store.check_and_record_pending(
                source="alertmanager",
                fingerprint=fingerprint,
                alertname=alertname,
                drift_report_url=report_url,
            )
            if not check.accepted:
                RETRAIN_TRIGGERS_TOTAL.labels(decision="rejected", reason=check.reason).inc()
                results.append(
                    {"alertname": alertname, "decision": "rejected", "reason": check.reason}
                )
                continue

            try:
                dag_run_id = await app.state.trigger_airflow(
                    reason=f"alert:{alertname}",
                    drift_report_url=report_url,
                )
                outcome = TriggerDecision(accepted=True, reason="approved", dag_run_id=dag_run_id)
                await store.record_outcome(
                    "alertmanager", fingerprint, alertname, outcome, report_url
                )
                RETRAIN_TRIGGERS_TOTAL.labels(decision="accepted", reason="approved").inc()
                results.append(
                    {
                        "alertname": alertname,
                        "decision": "accepted",
                        "reason": "approved",
                        "dag_run_id": dag_run_id,
                    }
                )
            except Exception as exc:
                err_reason = f"airflow_error:{type(exc).__name__}"
                outcome = TriggerDecision(accepted=False, reason=err_reason)
                await store.record_outcome(
                    "alertmanager", fingerprint, alertname, outcome, report_url
                )
                RETRAIN_TRIGGERS_TOTAL.labels(decision="rejected", reason=err_reason).inc()
                results.append(
                    {"alertname": alertname, "decision": "rejected", "reason": err_reason}
                )

        return {"processed": len(results), "results": results}

    @app.post("/v1/retrain")
    async def manual_retrain(req: ManualRetrainRequest, _token: AuthDep) -> dict[str, Any]:
        fingerprint = f"manual:{uuid4().hex[:8]}"
        check = await store.check_and_record_pending(
            source="manual",
            fingerprint=fingerprint,
            alertname="ManualRetrain",
            drift_report_url=req.drift_report_url,
        )
        if not check.accepted:
            RETRAIN_TRIGGERS_TOTAL.labels(decision="rejected", reason=check.reason).inc()
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=check.reason)

        dag_run_id = await app.state.trigger_airflow(
            reason=req.reason,
            drift_report_url=req.drift_report_url,
            sample_size=req.sample_size,
        )
        outcome = TriggerDecision(accepted=True, reason="manual_approved", dag_run_id=dag_run_id)
        await store.record_outcome(
            "manual", fingerprint, "ManualRetrain", outcome, req.drift_report_url
        )
        RETRAIN_TRIGGERS_TOTAL.labels(decision="accepted", reason="manual_approved").inc()
        return {"decision": "accepted", "dag_run_id": dag_run_id, "reason": req.reason}

    return app
