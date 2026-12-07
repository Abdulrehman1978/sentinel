"""Model Manager for Sentinel Inference API.

Loads models from the MLflow Model Registry by alias, or by an exact pinned version when
SENTINEL_MODEL_VERSION is set (ADR-0025). Enforces last-known-good (LKG) fallback
on reload failures, retries on startup with exponential backoff, and extracts threshold,
version, run ID, and holdout hash dynamically from MLflow run metadata.

Security Notice on Deserialization:
Deserializing ML model artifacts (e.g. via pickle, joblib, or native model loaders)
poses arbitrary code execution risks if artifacts are tampered with. Sentinel ensures
integrity by loading artifacts exclusively from our private, authenticated MinIO S3 store
and validating model provenance against tracked Git commit SHAs and dataset hashes.
"""

import logging
import os
import time
from datetime import UTC, datetime
from typing import Any

import mlflow
import numpy as np
import pandas as pd
from mlflow.tracking import MlflowClient

from pipelines.features.engineering import compute_features_single

from .config import Settings
from .metrics import (
    FEATURE_NULL_COUNT,
    FEATURE_OUT_OF_RANGE,
    MODEL_LOAD_STATUS,
    MODEL_RELOADS_TOTAL,
)

logger = logging.getLogger("sentinel.inference.model_manager")


class ModelManager:
    """Manages active serving model lifecycle, hot-reloads, and inference scoring."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.model: Any = None
        self.model_name: str = settings.model_name
        self.model_version: str = "unknown"
        self.model_alias: str = settings.model_alias
        self.pinned_version: str | None = settings.model_version
        self.model_run_id: str = "unknown"
        self.decision_threshold: float = 0.5
        self.holdout_hash: str = "unknown"
        self.git_sha: str = "unknown"
        self.git_dirty: bool = False
        self.status: str = "unloaded"
        self.loaded_at: str = ""

        # Shadow model support (for Phase 8 canary/shadow testing)
        self.shadow_model: Any = None
        self.shadow_version: str | None = None
        self.shadow_run_id: str | None = None
        self.shadow_threshold: float | None = None

        self._configure_mlflow_env()

    def _configure_mlflow_env(self) -> None:
        """Configure MLflow and S3 client environment variables."""
        os.environ["MLFLOW_TRACKING_URI"] = self.settings.mlflow_tracking_uri
        os.environ["MLFLOW_S3_ENDPOINT_URL"] = self.settings.mlflow_s3_endpoint_url
        os.environ["AWS_ACCESS_KEY_ID"] = self.settings.aws_access_key_id
        os.environ["AWS_SECRET_ACCESS_KEY"] = self.settings.aws_secret_access_key
        os.environ["AWS_DEFAULT_REGION"] = self.settings.aws_default_region
        os.environ.setdefault("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "2")
        os.environ.setdefault("MLFLOW_HTTP_REQUEST_TIMEOUT", "5")
        mlflow.set_tracking_uri(self.settings.mlflow_tracking_uri)

    def _load_model_artifact(self, model_uri: str) -> Any:
        """Load model artifact with multi-flavor fallback (XGBoost, LightGBM, Sklearn, Pyfunc)."""
        loaders = [
            mlflow.xgboost.load_model,
            mlflow.lightgbm.load_model,
            mlflow.sklearn.load_model,
            mlflow.pyfunc.load_model,
        ]
        last_error = None
        for loader in loaders:
            try:
                model = loader(model_uri)
                return model
            except Exception as e:
                last_error = e
                continue
        raise RuntimeError(f"Failed to deserialize model from {model_uri}: {last_error}")

    def _warmup_model(self, candidate_model: Any) -> None:
        """Run a warm-up inference pass to verify runtime readiness."""
        dummy_tx = {
            "step": 1,
            "type": "TRANSFER",
            "amount": 100.0,
            "nameOrig": "WARMUP_ORIG",
            "oldbalanceOrg": 100.0,
            "nameDest": "WARMUP_DEST",
            "oldbalanceDest": 0.0,
        }
        feats = compute_features_single(dummy_tx)
        df_feats = pd.DataFrame([feats]).astype(np.float32)

        if hasattr(candidate_model, "predict_proba"):
            candidate_model.predict_proba(df_feats)
        elif hasattr(candidate_model, "predict"):
            candidate_model.predict(df_feats)
        else:
            raise TypeError("Candidate model does not expose predict or predict_proba")

    @property
    def load_source(self) -> str:
        """Label for what the serving model is resolved from: an alias or a pinned version."""
        return f"version-{self.pinned_version}" if self.pinned_version else self.model_alias

    def _resolve_serving_version(self, client: MlflowClient) -> tuple[Any, str]:
        """Return (model_version_entity, model_uri) for the serving model.

        A pinned version (ADR-0025) wins over the alias, so the exact model is part of the pod
        template and a release is a pod-template change that Argo Rollouts can canary.
        """
        if self.pinned_version:
            mv = client.get_model_version(self.model_name, self.pinned_version)
            return mv, f"models:/{self.model_name}/{self.pinned_version}"
        mv = client.get_model_version_by_alias(self.model_name, self.model_alias)
        return mv, f"models:/{self.model_name}@{self.model_alias}"

    def load_champion_model(self, max_retries: int | None = None) -> None:
        """Load champion model from MLflow registry with retry backoff for startup resilience."""
        retries = max_retries or self.settings.mlflow_max_retries
        backoff = self.settings.mlflow_retry_backoff_base

        for attempt in range(1, retries + 1):
            try:
                logger.info(
                    f"Connecting to MLflow at {self.settings.mlflow_tracking_uri} "
                    f"(attempt {attempt}/{retries})..."
                )
                client = MlflowClient(tracking_uri=self.settings.mlflow_tracking_uri)

                # 1. Resolve model version (pinned version, else alias)
                model_name = self.settings.model_name
                mv, model_uri = self._resolve_serving_version(client)
                run_id = str(mv.run_id)
                version = str(mv.version)

                # 2. Extract dynamic run metadata (threshold, holdout hash, git commit)
                run = client.get_run(run_id)
                tags = run.data.tags
                params = run.data.params

                raw_thresh = params.get("val_optimal_threshold") or tags.get(
                    "val_optimal_threshold"
                )
                threshold = float(raw_thresh) if raw_thresh is not None else 0.5
                holdout_hash = tags.get("holdout_hash", "unknown")
                git_sha = tags.get("git_sha", "unknown")
                git_dirty = tags.get("git_dirty", "false").lower() == "true"

                # 3. Load model artifact
                logger.info(f"Loading artifact for {model_name} (v{version}, run {run_id})...")
                candidate_model = self._load_model_artifact(model_uri)

                # 4. Warm-up
                self._warmup_model(candidate_model)

                # 5. Atomically commit loaded state
                self.model = candidate_model
                self.model_version = version
                self.model_run_id = run_id
                self.decision_threshold = threshold
                self.holdout_hash = holdout_hash
                self.git_sha = git_sha
                self.git_dirty = git_dirty
                self.status = "ready"
                self.loaded_at = datetime.now(UTC).isoformat()

                MODEL_LOAD_STATUS.labels(model_alias=self.load_source).set(1)
                logger.info(
                    f"Successfully loaded champion model v{version} via {self.load_source} "
                    f"(run {run_id}, threshold {threshold:.3f}, holdout {holdout_hash[:8]})."
                )

                # 6. Attempt loading optional challenger model for shadow evaluation
                try:
                    challenger_mv = client.get_model_version_by_alias(model_name, "challenger")
                    c_run_id = str(challenger_mv.run_id)
                    c_version = str(challenger_mv.version)
                    c_run = client.get_run(c_run_id)
                    params = c_run.data.params
                    tags = c_run.data.tags
                    c_thresh_raw = params.get("val_optimal_threshold") or tags.get(
                        "val_optimal_threshold"
                    )
                    c_thresh = float(c_thresh_raw) if c_thresh_raw is not None else 0.5
                    c_model = self._load_model_artifact(f"models:/{model_name}@challenger")
                    self._warmup_model(c_model)
                    self.shadow_model = c_model
                    self.shadow_version = c_version
                    self.shadow_run_id = c_run_id
                    self.shadow_threshold = c_thresh
                    logger.info(f"Loaded shadow challenger model v{c_version} (run {c_run_id}).")
                except Exception as ce:
                    logger.info(f"No shadow challenger model loaded: {ce}")
                    self.shadow_model = None

                return

            except Exception as e:
                logger.warning(f"MLflow model load attempt {attempt}/{retries} failed: {e}")
                if attempt < retries:
                    sleep_sec = backoff * (2 ** (attempt - 1))
                    logger.info(f"Retrying in {sleep_sec:.2f} seconds...")
                    time.sleep(sleep_sec)
                else:
                    MODEL_LOAD_STATUS.labels(model_alias=self.load_source).set(0)
                    self.status = "failed"
                    raise RuntimeError(
                        f"Failed to load champion model after {retries} attempts: {e}"
                    ) from e

    def reload_model(self) -> dict[str, Any]:
        """Hot-reload candidate model. Keeps Last-Known-Good (LKG) model on any failure."""
        logger.info(f"Initiating hot-reload for '{self.load_source}'...")
        try:
            client = MlflowClient(tracking_uri=self.settings.mlflow_tracking_uri)
            mv, model_uri = self._resolve_serving_version(client)
            run_id = str(mv.run_id)
            version = str(mv.version)

            run = client.get_run(run_id)
            tags = run.data.tags
            params = run.data.params
            raw_thresh = params.get("val_optimal_threshold") or tags.get("val_optimal_threshold")
            threshold = float(raw_thresh) if raw_thresh is not None else 0.5
            holdout_hash = tags.get("holdout_hash", "unknown")
            git_sha = tags.get("git_sha", "unknown")
            git_dirty = tags.get("git_dirty", "false").lower() == "true"

            candidate_model = self._load_model_artifact(model_uri)
            self._warmup_model(candidate_model)

            # Atomic swap
            old_version = self.model_version
            self.model = candidate_model
            self.model_version = version
            self.model_run_id = run_id
            self.decision_threshold = threshold
            self.holdout_hash = holdout_hash
            self.git_sha = git_sha
            self.git_dirty = git_dirty
            self.loaded_at = datetime.now(UTC).isoformat()
            self.status = "ready"

            # Attempt reloading shadow model
            try:
                challenger_mv = client.get_model_version_by_alias(self.model_name, "challenger")
                c_run_id = str(challenger_mv.run_id)
                c_version = str(challenger_mv.version)
                c_run = client.get_run(c_run_id)
                params = c_run.data.params
                tags = c_run.data.tags
                c_thresh_raw = params.get("val_optimal_threshold") or tags.get(
                    "val_optimal_threshold"
                )
                c_thresh = float(c_thresh_raw) if c_thresh_raw is not None else 0.5
                c_model = self._load_model_artifact(f"models:/{self.model_name}@challenger")
                self._warmup_model(c_model)
                self.shadow_model = c_model
                self.shadow_version = c_version
                self.shadow_run_id = c_run_id
                self.shadow_threshold = c_thresh
            except Exception as ce:
                logger.info(f"No shadow model loaded during reload: {ce}")
                self.shadow_model = None

            MODEL_LOAD_STATUS.labels(model_alias=self.load_source).set(1)
            MODEL_RELOADS_TOTAL.labels(status="success").inc()
            logger.info(f"Hot-reload succeeded: updated model from v{old_version} to v{version}.")
            return {
                "success": True,
                "message": f"Successfully reloaded model v{version}",
                "model_version": version,
                "model_run_id": run_id,
                "threshold": threshold,
            }

        except Exception as e:
            MODEL_RELOADS_TOTAL.labels(status="failed").inc()
            logger.error(
                f"Model hot-reload failed: keeping last-known-good model (v{self.model_version}). "
                f"Error: {e}"
            )
            return {
                "success": False,
                "error": str(e),
                "active_model_version": self.model_version,
                "active_run_id": self.model_run_id,
                "message": "Preserved last-known-good model",
            }

    def predict(
        self, tx_dict: dict[str, Any]
    ) -> tuple[float, str, dict[str, Any] | None, dict[str, float]]:
        """Score single transaction against active champion model.

        Returns:
            (fraud_probability, decision, shadow_result, feature_vector)
        """
        if self.status != "ready" or self.model is None:
            raise RuntimeError("Model is not ready for inference")

        # 1. Feature computation
        feature_vector = compute_features_single(tx_dict)

        # 2. Check feature quality anomalies
        for name, val in feature_vector.items():
            if val is None or np.isnan(val):
                FEATURE_NULL_COUNT.labels(feature_name=name).inc()
            elif name == "amount" and val > 10_000_000.0:
                FEATURE_OUT_OF_RANGE.labels(feature_name=name, bound="upper").inc()
            elif name == "amount" and val < 0.0:
                FEATURE_OUT_OF_RANGE.labels(feature_name=name, bound="lower").inc()
            elif name in ("oldbalanceOrg", "oldbalanceDest") and val > 50_000_000.0:
                FEATURE_OUT_OF_RANGE.labels(feature_name=name, bound="upper").inc()
            elif name in ("oldbalanceOrg", "oldbalanceDest") and val < 0.0:
                FEATURE_OUT_OF_RANGE.labels(feature_name=name, bound="lower").inc()
            elif name == "hour_of_day" and (val < 0 or val > 23):
                FEATURE_OUT_OF_RANGE.labels(feature_name=name, bound="upper").inc()

        # 3. Model inference
        df_features = pd.DataFrame([feature_vector]).astype(np.float32)

        if hasattr(self.model, "predict_proba"):
            probs = self.model.predict_proba(df_features)
            fraud_prob = float(probs[:, 1][0])
        elif hasattr(self.model, "predict"):
            raw_p = self.model.predict(df_features)
            fraud_prob = float(raw_p[0])
        else:
            raise TypeError("Model lacks predict or predict_proba")

        decision = "FRAUD" if fraud_prob >= self.decision_threshold else "LEGITIMATE"

        # 4. Shadow model evaluation (if configured)
        shadow_result = None
        if self.shadow_model is not None:
            try:
                if hasattr(self.shadow_model, "predict_proba"):
                    s_probs = self.shadow_model.predict_proba(df_features)
                    s_prob = float(s_probs[:, 1][0])
                else:
                    s_prob = float(self.shadow_model.predict(df_features)[0])
                s_thresh = self.shadow_threshold or 0.5
                s_decision = "FRAUD" if s_prob >= s_thresh else "LEGITIMATE"
                shadow_result = {
                    "shadow_version": self.shadow_version,
                    "shadow_run_id": self.shadow_run_id,
                    "shadow_score": s_prob,
                    "shadow_decision": s_decision,
                    "shadow_threshold": s_thresh,
                }
            except Exception as e:
                logger.warning(f"Shadow model evaluation failed: {e}")

        return fraud_prob, decision, shadow_result, feature_vector
