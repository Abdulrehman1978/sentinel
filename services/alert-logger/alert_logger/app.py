"""FastAPI application for Sentinel Alert Logger.

Receives authenticated Alertmanager webhooks, emits structured JSON logs,
tracks Prometheus alert counters, and maintains an in-memory audit log.
"""

import json
import logging
from collections import deque
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .config import Settings
from .metrics import ALERTS_RECEIVED_TOTAL, WEBHOOK_REQUESTS_TOTAL
from .schemas import AlertmanagerWebhookPayload

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("sentinel.alert.logger")

security = HTTPBearer(auto_error=False)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Factory creating the Alert Logger FastAPI application."""
    current_settings = settings or Settings()
    app = FastAPI(
        title="Sentinel Alert Logger",
        version="1.0.0",
        description="Authenticated webhook receiver for Alertmanager notifications",
    )
    app.state.settings = current_settings
    app.state.history = deque(maxlen=current_settings.max_history_size)

    def verify_auth(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
    ) -> str:
        """Verify the Bearer token in the Authorization header."""
        if not credentials or credentials.scheme.lower() != "bearer":
            WEBHOOK_REQUESTS_TOTAL.labels(status_code="401").inc()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing or invalid Bearer authentication scheme",
            )
        if credentials.credentials != current_settings.auth_token:
            WEBHOOK_REQUESTS_TOTAL.labels(status_code="401").inc()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authorization token",
            )
        return credentials.credentials

    AuthTokenDep = Annotated[str, Depends(verify_auth)]

    @app.get("/healthz", summary="Liveness probe")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", summary="Readiness probe")
    async def readyz() -> dict[str, str]:
        return {"status": "ready"}

    @app.get("/metrics", summary="Prometheus scrape endpoint")
    async def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/v1/alerts/history", summary="Query recent alert audit history")
    async def get_history(
        _token: AuthTokenDep,
    ) -> list[dict[str, Any]]:
        return list(app.state.history)

    @app.post("/webhook", summary="Receive Alertmanager webhook")
    @app.post("/alerts", summary="Receive Alertmanager webhook alias")
    async def receive_webhook(
        payload: AlertmanagerWebhookPayload,
        _token: AuthTokenDep,
    ) -> dict[str, Any]:
        processed_count = 0
        now_iso = datetime.now(UTC).isoformat()

        for alert in payload.alerts:
            alertname = alert.labels.get("alertname", "UnknownAlert")
            severity = alert.labels.get("severity", "none")
            alert_status = alert.status
            summary = alert.annotations.get("summary", "")
            description = alert.annotations.get("description", "")
            runbook_url = alert.annotations.get("runbook_url", alert.annotations.get("runbook", ""))

            # Increment Prometheus counter
            ALERTS_RECEIVED_TOTAL.labels(
                alertname=alertname,
                status=alert_status,
                severity=severity,
            ).inc()

            # Structured JSON log line
            log_record = {
                "event": "alertmanager_notification",
                "received_at": now_iso,
                "alertname": alertname,
                "status": alert_status,
                "severity": severity,
                "summary": summary,
                "description": description,
                "runbook_url": runbook_url,
                "labels": alert.labels,
                "annotations": alert.annotations,
                "startsAt": alert.startsAt,
                "endsAt": alert.endsAt,
                "fingerprint": alert.fingerprint,
            }
            logger.info(json.dumps(log_record))

            # Store in audit history
            app.state.history.append(log_record)
            processed_count += 1

        WEBHOOK_REQUESTS_TOTAL.labels(status_code="200").inc()
        return {
            "status": "success",
            "receiver": payload.receiver,
            "processed_alerts": processed_count,
        }

    return app
