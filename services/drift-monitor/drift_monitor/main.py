"""FastAPI service for Sentinel Drift & Quality Monitor."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Any

import asyncpg
import pandas as pd
from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Gauge, generate_latest

from .config import Settings
from .evaluator import DriftEvaluationResult, HysteresisTracker, build_s3_client, evaluate_window

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("sentinel.drift.monitor")

DRIFT_SHARE = Gauge("sentinel_drift_share", "Share of drifted features in current window")
FEATURE_DRIFT_SCORE = Gauge(
    "sentinel_feature_drift_score",
    "Per-feature Population Stability Index (PSI) vs reference window",
    ["feature"],
)
PREDICTION_DRIFT_SCORE = Gauge(
    "sentinel_prediction_drift_score",
    "Two-sample KS statistic of fraud_probability vs reference window",
)
ROLLING_PR_AUC = Gauge("sentinel_rolling_pr_auc", "Rolling PR-AUC on delayed ground-truth labels")
LABEL_COVERAGE = Gauge("sentinel_label_coverage", "Fraction of current window with arrived labels")
DRIFT_CONSECUTIVE_WINDOWS = Gauge(
    "sentinel_drift_consecutive_windows",
    "Consecutive drifted evaluation windows",
)
DRIFT_ALERT_ACTIVE = Gauge(
    "sentinel_drift_alert_active",
    "Hysteresis-gated drift alert state (1=firing, 0=clear)",
)
DRIFT_LAST_EVAL_TS = Gauge(
    "sentinel_drift_last_report_timestamp",
    "Unix timestamp of last drift evaluation",
)

FEATURE_COLUMNS = ["amount", "oldbalanceOrg", "oldbalanceDest", "type"]


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings()
    hysteresis = HysteresisTracker(
        required_windows=cfg.hysteresis_windows,
        clear_windows=cfg.clear_windows,
    )
    state: dict[str, Any] = {
        "pool": None,
        "s3": None,
        "reference_df": None,
        "last_result": None,
        "task": None,
        "running": False,
    }

    async def _fetch_current_window() -> pd.DataFrame:
        if not state["pool"]:
            return pd.DataFrame()
        async with state["pool"].acquire() as conn:
            rows = await conn.fetch(
                f"""
                SELECT (raw_features->>'amount')::double precision AS amount,
                       (raw_features->>'oldbalanceOrg')::double precision AS "oldbalanceOrg",
                       (raw_features->>'oldbalanceDest')::double precision AS "oldbalanceDest",
                       (raw_features->>'type')::text AS type,
                       score AS fraud_probability,
                       label AS actual_label
                FROM prediction_logs
                WHERE "timestamp" >= NOW() - INTERVAL '{cfg.window_minutes} minutes'
                ORDER BY "timestamp" DESC
                LIMIT 5000
                """
            )
            if not rows:
                return pd.DataFrame()
            return pd.DataFrame([dict(r) for r in rows])

    async def _ensure_reference_df() -> pd.DataFrame:
        if state["reference_df"] is not None:
            return state["reference_df"]
        # Bootstrap reference window from earliest prediction_logs if S3 reference absent
        if state["pool"]:
            async with state["pool"].acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT (raw_features->>'amount')::double precision AS amount,
                           (raw_features->>'oldbalanceOrg')::double precision AS "oldbalanceOrg",
                           (raw_features->>'oldbalanceDest')::double precision AS "oldbalanceDest",
                           (raw_features->>'type')::text AS type,
                           score AS fraud_probability
                    FROM prediction_logs
                    ORDER BY "timestamp" ASC
                    LIMIT 2000
                    """
                )
                if len(rows) >= cfg.min_samples:
                    state["reference_df"] = pd.DataFrame([dict(r) for r in rows])
                    return state["reference_df"]
        return pd.DataFrame()

    def _publish_metrics(res: DriftEvaluationResult) -> None:
        DRIFT_SHARE.set(res.drift_share)
        for feat, score in res.feature_scores.items():
            FEATURE_DRIFT_SCORE.labels(feature=feat).set(score)
        PREDICTION_DRIFT_SCORE.set(res.prediction_drift_score)
        LABEL_COVERAGE.set(res.label_coverage)
        if res.rolling_pr_auc is not None:
            ROLLING_PR_AUC.set(res.rolling_pr_auc)
        DRIFT_CONSECUTIVE_WINDOWS.set(float(res.consecutive_drifted_windows))
        DRIFT_ALERT_ACTIVE.set(1.0 if res.alert_active else 0.0)
        DRIFT_LAST_EVAL_TS.set(time.time())

    async def run_once() -> DriftEvaluationResult | None:
        ref_df = await _ensure_reference_df()
        cur_df = await _fetch_current_window()
        if len(ref_df) < cfg.min_samples or len(cur_df) < cfg.min_samples:
            return None
        res = evaluate_window(
            reference_df=ref_df,
            current_df=cur_df,
            feature_columns=FEATURE_COLUMNS,
            drift_share_threshold=cfg.drift_share_threshold,
            hysteresis=hysteresis,
            s3_client=state["s3"],
            drift_bucket=cfg.drift_bucket,
            psi_threshold=cfg.psi_threshold,
            ks_p_value_threshold=cfg.ks_p_value_threshold,
            ks_statistic_threshold=cfg.ks_statistic_threshold,
        )
        _publish_metrics(res)
        state["last_result"] = asdict(res)
        return res

    async def _loop() -> None:
        while state["running"]:
            try:
                await run_once()
            except Exception as exc:
                logger.warning("Drift monitor evaluation error: %s", exc)
            await asyncio.sleep(cfg.poll_interval_seconds)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if cfg.database_url:
            state["pool"] = await asyncpg.create_pool(dsn=cfg.database_url, min_size=1, max_size=3)
        if cfg.aws_access_key_id and cfg.aws_secret_access_key:
            state["s3"] = build_s3_client(
                cfg.s3_endpoint_url,
                cfg.aws_access_key_id,
                cfg.aws_secret_access_key,
            )
        state["running"] = True
        state["task"] = asyncio.create_task(_loop())
        try:
            yield
        finally:
            state["running"] = False
            if state["task"]:
                state["task"].cancel()
                try:
                    await state["task"]
                except asyncio.CancelledError:
                    pass
            if state["pool"]:
                await state["pool"].close()

    app = FastAPI(title="Sentinel Drift & Quality Monitor", version="1.0.0", lifespan=lifespan)
    app.state.run_once = run_once
    app.state.state = state
    app.state.hysteresis = hysteresis

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz() -> dict[str, str]:
        return {"status": "ready"}

    @app.get("/metrics")
    async def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/v1/status")
    async def get_status() -> dict[str, Any]:
        return {
            "alert_active": hysteresis.alert_active,
            "consecutive_drifted_windows": hysteresis.consecutive_drifted,
            "last_result": state["last_result"],
        }

    @app.post("/v1/evaluate")
    async def trigger_evaluate() -> dict[str, Any]:
        res = await run_once()
        if res is None:
            return {"evaluated": False, "reason": "insufficient_samples"}
        return {"evaluated": True, "result": asdict(res)}

    return app
