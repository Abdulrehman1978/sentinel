"""Sentinel Real-Time Fraud Inference API.

FastAPI application providing sub-15ms fraud prediction scoring, batch evaluation,
Prometheus observability, MLflow dynamic model loading with last-known-good fallback,
RFC 7807 problem details, rate limiting, and async bounded prediction logging.
"""

import asyncio
import logging
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any, Literal, cast

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from starlette.concurrency import run_in_threadpool

from pipelines.features.engineering import FEATURE_NAMES

from .config import Settings, get_settings
from .logging_queue import AsyncPredictionLogger
from .metrics import (
    PREDICTION_LATENCY_SECONDS,
    PREDICTION_SCORE_DISTRIBUTION,
    PREDICTIONS_TOTAL,
)
from .model_manager import ModelManager
from .schemas import (
    BatchPredictionResponse,
    BatchTransactionInput,
    ModelMetadataResponse,
    PredictionResponse,
    ProblemDetails,
    TransactionInput,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("sentinel.inference.api")

limiter = Limiter(key_func=get_remote_address, default_limits=["200/minute"])


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application startup, resilient model loading, and graceful worker shutdown."""
    settings = app.state.settings
    logger.info("Initializing Sentinel Inference API...")

    # 1. Initialize ModelManager and start asynchronous model loading
    # Running model load in a background task keeps the liveness probe (/healthz)
    # responsive immediately while the readiness probe (/readyz) tracks model status.
    model_mgr = ModelManager(settings)
    app.state.model_manager = model_mgr

    async def _async_load_model() -> None:
        try:
            await asyncio.to_thread(model_mgr.load_champion_model)
        except Exception as e:
            logger.error(f"Failed initial model load: {e}. Pod starting in degraded state.")

    load_task = asyncio.create_task(_async_load_model())

    # 2. Start async non-blocking prediction logger
    pred_logger = AsyncPredictionLogger(settings)
    await pred_logger.start()
    app.state.prediction_logger = pred_logger

    logger.info("Sentinel Inference API is ready to serve traffic.")
    yield

    # Shutdown
    logger.info("Draining background workers and shutting down...")
    if not load_task.done():
        load_task.cancel()
    await pred_logger.stop()
    logger.info("Shutdown complete.")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory for Sentinel Inference API."""
    current_settings = settings or get_settings()

    app = FastAPI(
        title="Sentinel Fraud Inference API",
        version="1.0.0",
        description=(
            "Low-latency financial fraud prediction with automated ML lifecycle integration"
        ),
        lifespan=lifespan,
    )
    app.state.settings = current_settings
    app.state.limiter = limiter

    # Exception Handlers (RFC 7807 Problem Details)
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = [
            {"loc": list(err["loc"]), "msg": err["msg"], "type": err["type"]}
            for err in exc.errors()
        ]
        problem = ProblemDetails(
            type="https://sentinel.local/errors/invalid-request",
            title="Request Validation Error",
            status=422,
            detail="The supplied transaction payload failed validation constraints.",
            instance=request.url.path,
            invalid_params=errors,
        )
        return JSONResponse(
            status_code=422,
            content=problem.model_dump(),
        )

    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        problem = ProblemDetails(
            type="https://sentinel.local/errors/rate-limit-exceeded",
            title="Too Many Requests",
            status=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: {exc.detail}",
            instance=request.url.path,
        )
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content=problem.model_dump(),
        )

    # Middleware: Request Payload Size Limit & Processing Timeout
    @app.middleware("http")
    async def request_guard_middleware(request: Request, call_next: Any) -> Response:
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > current_settings.max_request_size_bytes:
            problem = ProblemDetails(
                type="https://sentinel.local/errors/payload-too-large",
                title="Payload Too Large",
                status=413,
                detail=(
                    f"Request size exceeds limit of {current_settings.max_request_size_bytes} bytes"
                ),
                instance=request.url.path,
            )
            return JSONResponse(
                status_code=413,
                content=problem.model_dump(),
            )

        try:
            response: Response = await asyncio.wait_for(
                call_next(request),
                timeout=current_settings.request_timeout_seconds,
            )
            return response
        except TimeoutError:
            problem = ProblemDetails(
                type="https://sentinel.local/errors/request-timeout",
                title="Request Timeout",
                status=504,
                detail=(
                    f"Request processing exceeded timeout limit of "
                    f"{current_settings.request_timeout_seconds}s"
                ),
                instance=request.url.path,
            )
            return JSONResponse(
                status_code=504,
                content=problem.model_dump(),
            )

    # Routes
    @app.get("/healthz", summary="Liveness probe")
    async def healthz() -> dict[str, str]:
        """Kubernetes liveness probe indicating process is active."""
        return {"status": "ok"}

    @app.get("/readyz", summary="Readiness probe")
    async def readyz(request: Request) -> Response:
        """Kubernetes readiness probe verifying model is loaded and ready."""
        model_mgr: ModelManager = request.app.state.model_manager
        if model_mgr.status == "ready" and model_mgr.model is not None:
            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content={"status": "ready", "version": model_mgr.model_version},
            )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "not_ready", "reason": f"Model status: {model_mgr.status}"},
        )

    @app.get("/metrics", summary="Prometheus metrics")
    async def get_metrics() -> Response:
        """Expose Prometheus telemetry."""
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/v1/model", response_model=ModelMetadataResponse, summary="Model metadata")
    async def get_model_metadata(request: Request) -> ModelMetadataResponse:
        """Return truthful metadata retrieved from the active model's MLflow run."""
        model_mgr: ModelManager = request.app.state.model_manager
        return ModelMetadataResponse(
            model_name=model_mgr.model_name,
            model_version=model_mgr.model_version,
            model_alias=model_mgr.model_alias,
            run_id=model_mgr.model_run_id,
            decision_threshold=model_mgr.decision_threshold,
            holdout_hash=model_mgr.holdout_hash,
            git_sha=model_mgr.git_sha,
            git_dirty=model_mgr.git_dirty,
            features=list(FEATURE_NAMES),
            status=model_mgr.status,
            loaded_at=model_mgr.loaded_at,
        )

    @app.post("/v1/model/reload", summary="Hot-reload model")
    async def reload_model(request: Request) -> dict[str, Any]:
        """Trigger hot-reload of active model. Falls back to last-known-good on failure."""
        model_mgr: ModelManager = request.app.state.model_manager
        res: dict[str, Any] = model_mgr.reload_model()
        return res

    @app.post(
        "/v1/predict",
        response_model=PredictionResponse,
        summary="Real-time transaction fraud scoring",
    )
    @limiter.limit(current_settings.rate_limit)
    async def predict_single(request: Request, tx: TransactionInput) -> PredictionResponse:
        """Score single transaction for fraud probability against operating threshold."""
        model_mgr: ModelManager = request.app.state.model_manager
        pred_logger: AsyncPredictionLogger = request.app.state.prediction_logger

        if model_mgr.status != "ready":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Inference model is not ready",
            )

        start_time = time.perf_counter()
        tx_dict = tx.model_dump()

        try:
            fraud_prob, decision, shadow_res, feats = await run_in_threadpool(
                model_mgr.predict, tx_dict
            )
        except Exception as e:
            logger.error(f"Prediction scoring failed: {e}")
            PREDICTIONS_TOTAL.labels(
                model_version=model_mgr.model_version, decision="ERROR", status="error"
            ).inc()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Inference computation error: {e}",
            ) from e

        latency_ms = (time.perf_counter() - start_time) * 1000.0

        # Prometheus metrics
        PREDICTIONS_TOTAL.labels(
            model_version=model_mgr.model_version, decision=decision, status="success"
        ).inc()
        PREDICTION_LATENCY_SECONDS.labels(model_version=model_mgr.model_version).observe(
            latency_ms / 1000.0
        )
        PREDICTION_SCORE_DISTRIBUTION.labels(model_version=model_mgr.model_version).observe(
            fraud_prob
        )

        response = PredictionResponse(
            fraud_probability=round(fraud_prob, 5),
            decision=cast(Literal["FRAUD", "LEGITIMATE"], decision),
            threshold=model_mgr.decision_threshold,
            model_name=model_mgr.model_name,
            model_version=model_mgr.model_version,
            model_run_id=model_mgr.model_run_id,
            latency_ms=round(latency_ms, 2),
            shadow_evaluation=shadow_res,
        )

        # Async bounded logging to PostgreSQL (drop-and-count backpressure)
        log_record = {
            "request_id": response.request_id,
            "timestamp": datetime.now(UTC).isoformat(),
            "model_name": response.model_name,
            "model_version": response.model_version,
            "model_run_id": response.model_run_id,
            "raw_features": tx_dict,
            "score": response.fraud_probability,
            "decision": response.decision,
            "threshold": response.threshold,
            "shadow_score": shadow_res["shadow_score"] if shadow_res else None,
            "shadow_decision": shadow_res["shadow_decision"] if shadow_res else None,
            "label": None,
            "labeled_at": None,
            "latency_ms": response.latency_ms,
        }
        pred_logger.enqueue(log_record)

        return response

    @app.post(
        "/v1/predict:batch",
        response_model=BatchPredictionResponse,
        summary="Batch transaction fraud scoring",
    )
    @limiter.limit(current_settings.rate_limit)
    async def predict_batch(
        request: Request, batch: BatchTransactionInput
    ) -> BatchPredictionResponse:
        """Score bounded batch of transactions."""
        model_mgr: ModelManager = request.app.state.model_manager
        pred_logger: AsyncPredictionLogger = request.app.state.prediction_logger

        if len(batch.transactions) > current_settings.max_batch_size:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Batch size {len(batch.transactions)} exceeds limit of "
                    f"{current_settings.max_batch_size}"
                ),
            )

        if model_mgr.status != "ready":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Inference model is not ready",
            )

        start_time = time.perf_counter()
        predictions: list[PredictionResponse] = []

        for tx in batch.transactions:
            item_start = time.perf_counter()
            tx_dict = tx.model_dump()
            fraud_prob, decision, shadow_res, _ = model_mgr.predict(tx_dict)
            item_latency = (time.perf_counter() - item_start) * 1000.0

            PREDICTIONS_TOTAL.labels(
                model_version=model_mgr.model_version, decision=decision, status="success"
            ).inc()
            PREDICTION_SCORE_DISTRIBUTION.labels(model_version=model_mgr.model_version).observe(
                fraud_prob
            )

            p_resp = PredictionResponse(
                fraud_probability=round(fraud_prob, 5),
                decision=cast(Literal["FRAUD", "LEGITIMATE"], decision),
                threshold=model_mgr.decision_threshold,
                model_name=model_mgr.model_name,
                model_version=model_mgr.model_version,
                model_run_id=model_mgr.model_run_id,
                latency_ms=round(item_latency, 2),
                shadow_evaluation=shadow_res,
            )
            predictions.append(p_resp)

            # Async logging
            pred_logger.enqueue(
                {
                    "request_id": p_resp.request_id,
                    "timestamp": datetime.now(UTC).isoformat(),
                    "model_name": p_resp.model_name,
                    "model_version": p_resp.model_version,
                    "model_run_id": p_resp.model_run_id,
                    "raw_features": tx_dict,
                    "score": p_resp.fraud_probability,
                    "decision": p_resp.decision,
                    "threshold": p_resp.threshold,
                    "shadow_score": shadow_res["shadow_score"] if shadow_res else None,
                    "shadow_decision": shadow_res["shadow_decision"] if shadow_res else None,
                    "label": None,
                    "labeled_at": None,
                    "latency_ms": p_resp.latency_ms,
                }
            )

        total_latency_ms = (time.perf_counter() - start_time) * 1000.0
        return BatchPredictionResponse(
            predictions=predictions,
            count=len(predictions),
            total_latency_ms=round(total_latency_ms, 2),
        )

    return app


app = create_app()
