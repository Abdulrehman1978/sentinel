"""FastAPI service & background stream runner for Sentinel Traffic Simulator."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Annotated, Any

import httpx
from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest
from pydantic import BaseModel, Field

from .config import Settings
from .generator import DriftType, PatternType, TransactionGenerator
from .label_emitter import DelayedLabelEmitter

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("sentinel.traffic.simulator")

SIM_REQUESTS_TOTAL = Counter(
    "sentinel_sim_requests_total",
    "Total simulated prediction requests sent",
    ["status_code"],
)
SIM_LABELS_EMITTED_TOTAL = Counter(
    "sentinel_sim_labels_emitted_total",
    "Total delayed true labels emitted to prediction_logs",
)
SIM_DRIFT_ACTIVE = Gauge(
    "sentinel_sim_drift_active",
    "Active drift injection flags (1=active, 0=inactive)",
    ["drift_type"],
)

security = HTTPBearer(auto_error=False)


class DriftInjectRequest(BaseModel):
    drift_type: DriftType
    amount_multiplier: float = Field(default=12.0, gt=0.0)
    new_category_rate: float = Field(default=0.25, ge=0.0, le=1.0)
    emit_unseen_literal: bool = False


class StreamStartRequest(BaseModel):
    rps: float = Field(default=2.0, gt=0.0, le=100.0)
    pattern: PatternType = "steady"


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create FastAPI application for the Traffic Simulator."""
    cfg = settings or Settings()
    generator = TransactionGenerator(seed=cfg.seed)
    emitter = DelayedLabelEmitter(
        database_url=cfg.database_url,
        delay_seconds=cfg.label_delay_seconds,
    )

    state: dict[str, Any] = {
        "streaming": False,
        "rps": cfg.default_rps,
        "pattern": "steady",
        "stream_task": None,
        "http_client": None,
    }

    def verify_auth(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
    ) -> None:
        if not cfg.auth_token:
            return
        if not credentials or credentials.scheme.lower() != "bearer":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing token")
        if credentials.credentials != cfg.auth_token:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    AuthDep = Annotated[None, Depends(verify_auth)]

    async def _send_one(client: httpx.AsyncClient) -> None:
        tx = generator.next_transaction()
        try:
            resp = await client.post(
                f"{cfg.target_url.rstrip('/')}/v1/predict",
                json=tx.payload,
                timeout=5.0,
            )
            SIM_REQUESTS_TOTAL.labels(status_code=str(resp.status_code)).inc()
            if resp.status_code == 200:
                data = resp.json()
                req_id = data.get("request_id")
                if req_id:
                    await emitter.schedule(req_id, tx.true_label)
        except Exception as exc:
            SIM_REQUESTS_TOTAL.labels(status_code="error").inc()
            logger.debug("Simulator request error: %s", exc)

    async def _stream_loop() -> None:
        tick = 0
        while state["streaming"]:
            eff_rps = generator.effective_rps(state["rps"], state["pattern"], tick)
            count = max(1, round(eff_rps))
            client: httpx.AsyncClient = state["http_client"]
            await asyncio.gather(*[_send_one(client) for _ in range(count)])
            tick += 1
            await asyncio.sleep(1.0)

    def _sync_drift_gauges() -> None:
        SIM_DRIFT_ACTIVE.labels(drift_type="covariate_shift").set(
            1.0 if generator.drift.covariate_shift else 0.0
        )
        SIM_DRIFT_ACTIVE.labels(drift_type="new_category_rate").set(
            1.0 if generator.drift.new_category_rate > 0.0 else 0.0
        )
        SIM_DRIFT_ACTIVE.labels(drift_type="concept_drift").set(
            1.0 if generator.drift.concept_drift else 0.0
        )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        state["http_client"] = httpx.AsyncClient()
        await emitter.start()
        _sync_drift_gauges()
        if cfg.autostart:
            state["streaming"] = True
            state["stream_task"] = asyncio.create_task(_stream_loop())
        try:
            yield
        finally:
            state["streaming"] = False
            if state["stream_task"]:
                state["stream_task"].cancel()
                try:
                    await state["stream_task"]
                except asyncio.CancelledError:
                    pass
            await emitter.stop()
            if state["http_client"]:
                await state["http_client"].aclose()

    app = FastAPI(title="Sentinel Traffic Simulator", version="1.0.0", lifespan=lifespan)
    app.state.generator = generator
    app.state.emitter = emitter

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz() -> dict[str, str]:
        return {"status": "ready"}

    @app.get("/metrics")
    async def metrics() -> Response:
        SIM_LABELS_EMITTED_TOTAL._value.set(float(emitter.emitted_count))
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/v1/status")
    async def get_status() -> dict[str, Any]:
        return {
            "streaming": state["streaming"],
            "rps": state["rps"],
            "pattern": state["pattern"],
            "seed": generator.seed,
            "tx_count": generator._tx_counter,
            "labels_emitted": emitter.emitted_count,
            "labels_failed": emitter.failed_count,
            "drift": {
                "covariate_shift": generator.drift.covariate_shift,
                "amount_multiplier": generator.drift.amount_multiplier,
                "new_category_rate": generator.drift.new_category_rate,
                "concept_drift": generator.drift.concept_drift,
            },
        }

    @app.get("/v1/injections")
    async def get_injections() -> list[dict[str, Any]]:
        return [asdict(ev) for ev in generator.drift.injections]

    @app.post("/v1/drift/inject")
    async def inject_drift(req: DriftInjectRequest, _auth: AuthDep) -> dict[str, Any]:
        event = generator.inject_drift(
            drift_type=req.drift_type,
            amount_multiplier=req.amount_multiplier,
            new_category_rate=req.new_category_rate,
            emit_unseen_literal=req.emit_unseen_literal,
        )
        _sync_drift_gauges()
        logger.info("Injected drift: %s", asdict(event))
        return asdict(event)

    @app.post("/v1/drift/reset")
    async def reset_drift(_auth: AuthDep) -> dict[str, Any]:
        event = generator.reset_drift()
        _sync_drift_gauges()
        logger.info("Reset all drift flags: %s", asdict(event))
        return asdict(event)

    @app.post("/v1/stream/start")
    async def start_stream(req: StreamStartRequest, _auth: AuthDep) -> dict[str, Any]:
        state["rps"] = req.rps
        state["pattern"] = req.pattern
        if not state["streaming"]:
            state["streaming"] = True
            state["stream_task"] = asyncio.create_task(_stream_loop())
        return {"streaming": True, "rps": state["rps"], "pattern": state["pattern"]}

    @app.post("/v1/stream/stop")
    async def stop_stream(_auth: AuthDep) -> dict[str, Any]:
        state["streaming"] = False
        if state["stream_task"]:
            state["stream_task"].cancel()
            try:
                await state["stream_task"]
            except asyncio.CancelledError:
                pass
            state["stream_task"] = None
        return {"streaming": False}

    return app


app = create_app()
