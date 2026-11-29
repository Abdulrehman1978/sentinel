"""Sentinel Model Training Pipeline.

Trains, evaluates, logs artifacts to MLflow, and registers champion model.
Operating thresholds and champion architecture are selected strictly on the validation partition.
The holdout partition is evaluated once as an immutable evaluation gate.
"""

import argparse
import json
import platform
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import lightgbm as lgb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mlflow
import numpy as np
import pandas as pd
import shap
import shap.explainers._tree as tree_mod
import xgboost as xgb
from mlflow.models.signature import infer_signature
from mlflow.tracking import MlflowClient
from numpy.typing import NDArray
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from pipelines.features.engineering import compute_features_df
from pipelines.training.metrics import evaluate_predictions
from pipelines.training.split import split_temporal_data
from pipelines.validation.contracts import validate_raw_transactions

RANDOM_SEED = 42

# Upstream compatibility patch for XGBoost 2.1+ and SHAP 0.46
_orig_decode_ubjson = tree_mod.decode_ubjson_buffer


def _safe_decode_ubjson_buffer(fd: Any) -> Any:
    """Decode UBJSON buffer and strip bracket notation from base_score if present."""
    jmodel = _orig_decode_ubjson(fd)
    try:
        has_param = (
            isinstance(jmodel, dict)
            and "learner" in jmodel
            and "learner_model_param" in jmodel["learner"]
        )
        if has_param:
            param = jmodel["learner"]["learner_model_param"]
            if "base_score" in param and isinstance(param["base_score"], str):
                param["base_score"] = param["base_score"].strip("[]")
    except Exception:
        pass
    return jmodel


tree_mod.decode_ubjson_buffer = _safe_decode_ubjson_buffer


def get_git_info() -> tuple[str, bool]:
    """Retrieve current commit SHA and whether git working tree has uncommitted modifications."""
    try:
        sha = (
            subprocess.check_output(["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL)
            .decode("utf-8")
            .strip()
        )
        status_out = (
            subprocess.check_output(["git", "status", "--porcelain"], stderr=subprocess.DEVNULL)
            .decode("utf-8")
            .strip()
        )
        is_dirty = len(status_out) > 0
        return sha, is_dirty
    except Exception:
        return "unknown", True


def get_environment_info() -> dict[str, str]:
    """Capture host system metadata."""
    return {
        "os": platform.platform(),
        "python": platform.python_version(),
        "processor": platform.processor(),
        "machine": platform.machine(),
    }


def train_model(
    model_type: str,
    X_train: pd.DataFrame,
    y_train: NDArray[Any],
    scale_pos_weight: float,
) -> tuple[Any, Any]:
    """Train candidate model and return trained estimator and optional scaler."""
    scaler = None
    if model_type == "baseline":
        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        model = LogisticRegression(
            class_weight="balanced",
            max_iter=1000,
            random_state=RANDOM_SEED,
        )
        model.fit(X_train_scaled, y_train)
    elif model_type == "lightgbm":
        model = lgb.LGBMClassifier(
            n_estimators=100,
            learning_rate=0.05,
            class_weight="balanced",
            random_state=RANDOM_SEED,
            n_jobs=-1,
            verbosity=-1,
        )
        model.fit(X_train, y_train)
    elif model_type == "xgboost":
        model = xgb.XGBClassifier(
            n_estimators=100,
            learning_rate=0.05,
            scale_pos_weight=scale_pos_weight,
            random_state=RANDOM_SEED,
            n_jobs=-1,
            eval_metric="logloss",
        )
        model.fit(X_train, y_train)
    else:
        raise ValueError(f"Unknown model_type: {model_type}")
    return model, scaler


def predict_probs(model: Any, scaler: Any, X: pd.DataFrame) -> NDArray[Any]:
    """Predict fraud probabilities using model and optional scaler."""
    if scaler is not None:
        X_eval = scaler.transform(X)
        probs = model.predict_proba(X_eval)[:, 1]
    else:
        probs = model.predict_proba(X)[:, 1]
    return np.asarray(probs, dtype=np.float64)


def run_training(
    data_path: str,
    model_type: str = "lightgbm",
    sample_size: int | None = None,
    register_champion: bool = False,
    tracking_uri: str = "http://localhost:5000",
    output_dir: str = "results/models",
) -> dict[str, Any]:
    """Execute complete end-to-end training and evaluation pipeline."""
    start_time = datetime.now(UTC).isoformat()
    git_sha, git_dirty = get_git_info()
    env_info = get_environment_info()

    print(f"Loading transaction dataset from {data_path}...")
    if sample_size is not None and sample_size > 0:
        df = pd.read_csv(data_path, nrows=sample_size)
        print(f"Loaded sample of {len(df)} rows.")
    else:
        df = pd.read_csv(data_path)
        print(f"Loaded full dataset of {len(df)} rows.")

    # 1. Validate data contracts
    print("Running data quality validation contracts...")
    validation_results = validate_raw_transactions(df)
    if not validation_results["success"]:
        raise ValueError(f"Data contract validation failed: {validation_results['errors']}")

    # 2. Temporal splitting
    print("Partitioning temporal train, validation, and holdout sets...")
    splits = split_temporal_data(df)
    print(f"Train steps {splits.train_step_range}: {len(splits.train_df)} rows")
    print(f"Validation steps {splits.val_step_range}: {len(splits.val_df)} rows")
    print(f"Holdout steps {splits.holdout_step_range}: {len(splits.holdout_df)} rows")
    print(f"Holdout SHA-256 Hash: {splits.holdout_hash}")

    # 3. Feature engineering
    print("Computing serving-safe features...")
    X_train = compute_features_df(splits.train_df)
    y_train = splits.train_df["isFraud"].to_numpy().astype(int)

    X_val = compute_features_df(splits.val_df)
    y_val = splits.val_df["isFraud"].to_numpy().astype(int)

    X_holdout = compute_features_df(splits.holdout_df)
    y_holdout = splits.holdout_df["isFraud"].to_numpy().astype(int)

    neg_count = int(np.sum(y_train == 0))
    pos_count = int(np.sum(y_train == 1))
    scale_pos_weight = float(neg_count / max(1, pos_count))

    # Configure MLflow and S3 storage endpoints (fail closed if credentials missing)
    import os

    if not os.environ.get("AWS_ACCESS_KEY_ID") or not os.environ.get("AWS_SECRET_ACCESS_KEY"):
        raise ValueError(
            "AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY must be set in the environment"
        )
    os.environ.setdefault("MLFLOW_S3_ENDPOINT_URL", "http://localhost:9000")
    os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")

    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment("sentinel-fraud-detection")

    models_to_run = ["baseline", "lightgbm", "xgboost"] if model_type == "all" else [model_type]
    results_summary: dict[str, Any] = {
        "execution_time": start_time,
        "git_sha": git_sha,
        "git_dirty": git_dirty,
        "data_path": data_path,
        "sample_size": sample_size,
        "environment": env_info,
        "holdout_hash": splits.holdout_hash,
        "holdout_step_range": list(splits.holdout_step_range),
        "models": {},
    }

    best_val_pr_auc = -1.0
    best_run_id = ""
    best_model_name = ""

    for m_type in models_to_run:
        run_name = f"sentinel-{m_type}"
        with mlflow.start_run(run_name=run_name) as run:
            run_id = run.info.run_id
            print(f"\n--- Training {m_type} (MLflow Run ID: {run_id}) ---")

            # Train
            model, scaler = train_model(m_type, X_train, y_train, scale_pos_weight)

            # Evaluate on Validation & Tune Decision Threshold exclusively on Validation
            val_probs = predict_probs(model, scaler, X_val)
            val_metrics = evaluate_predictions(y_val, val_probs)
            val_threshold = float(val_metrics["optimal_threshold"])

            # Evaluate on Fixed Holdout ONCE at the pre-determined validation threshold
            holdout_probs = predict_probs(model, scaler, X_holdout)
            holdout_metrics = evaluate_predictions(
                y_holdout, holdout_probs, threshold=val_threshold
            )

            print(f"Validation PR-AUC: {val_metrics['pr_auc']:.4f}")
            print(f"Validation Threshold (tuned on val): {val_threshold:.3f}")
            print(f"Holdout PR-AUC:    {holdout_metrics['pr_auc']:.4f}")
            print(f"Holdout ROC-AUC:   {holdout_metrics['roc_auc']:.4f}")
            print(
                f"Holdout Cost at Val Threshold ({val_threshold:.3f}): "
                f"${holdout_metrics['total_cost_at_optimal']:.2f}"
            )

            # MLflow Tags
            mlflow.set_tag("git_sha", git_sha)
            mlflow.set_tag("git_dirty", str(git_dirty).lower())
            mlflow.set_tag("holdout_hash", splits.holdout_hash)
            mlflow.set_tag("holdout_step_min", splits.holdout_step_range[0])
            mlflow.set_tag("holdout_step_max", splits.holdout_step_range[1])
            mlflow.set_tag(
                "synthetic_data_note",
                "PaySim is synthetic; near-perfect scores reflect synthetic rules.",
            )
            mlflow.set_tag(
                "holdout_fraud_rate_note",
                "Holdout fraud rate (1.54%) reflects volume drop in later steps.",
            )

            # MLflow Parameters
            mlflow.log_params(
                {
                    "model_type": m_type,
                    "train_rows": len(X_train),
                    "val_rows": len(X_val),
                    "holdout_rows": len(X_holdout),
                    "fraud_count_train": pos_count,
                    "random_seed": RANDOM_SEED,
                    "val_optimal_threshold": val_threshold,
                    "cost_fp_assumed": val_metrics["cost_fp_unit"],
                    "cost_fn_assumed": val_metrics["cost_fn_unit"],
                }
            )

            # MLflow Metrics
            mlflow.log_metrics(
                {
                    "val_pr_auc": val_metrics["pr_auc"],
                    "val_roc_auc": val_metrics["roc_auc"],
                    "val_optimal_threshold": val_threshold,
                    "val_total_cost": val_metrics["total_cost_at_optimal"],
                    "holdout_pr_auc": holdout_metrics["pr_auc"],
                    "holdout_roc_auc": holdout_metrics["roc_auc"],
                    "holdout_recall_at_1pct_fpr": holdout_metrics["recall_at_1pct_fpr"],
                    "holdout_f1": holdout_metrics["f1_at_optimal_threshold"],
                    "holdout_total_cost": holdout_metrics["total_cost_at_optimal"],
                    "holdout_precision": holdout_metrics["precision_at_optimal"],
                    "holdout_recall": holdout_metrics["recall_at_optimal"],
                }
            )

            # Explainability (SHAP) for Tree Models
            artifact_dir = Path("results/artifacts")
            artifact_dir.mkdir(parents=True, exist_ok=True)
            shap_path = artifact_dir / f"shap_summary_{m_type}.png"

            if m_type in ["lightgbm", "xgboost"]:
                print(f"Computing SHAP feature importance for {m_type}...")
                try:
                    shap_sample = X_holdout.sample(
                        n=min(300, len(X_holdout)), random_state=RANDOM_SEED
                    )
                    explainer = shap.TreeExplainer(model)
                    shap_values = explainer.shap_values(shap_sample)
                    # Handle binary tree output shapes
                    if isinstance(shap_values, list) and len(shap_values) == 2:
                        vals = shap_values[1]
                    else:
                        vals = shap_values

                    plt.figure(figsize=(10, 6))
                    shap.summary_plot(vals, shap_sample, show=False)
                    plt.title(f"SHAP Feature Importance ({m_type})")
                    plt.tight_layout()
                    plt.savefig(shap_path)
                    plt.close()
                    mlflow.log_artifact(str(shap_path), artifact_path="explainability")
                    print(f"Logged SHAP artifact: {shap_path}")
                except Exception as e:
                    print(f"Warning: SHAP explanation generation failed for {m_type}: {e}")

            # Log uv.lock as environment provenance artifact
            uv_lock = Path("uv.lock")
            if uv_lock.exists():
                mlflow.log_artifact(str(uv_lock), artifact_path="environment")

            # Log Model with Signature & Input Example
            input_example = X_train.iloc[:5]
            signature = infer_signature(X_train, holdout_probs[: len(X_train)])

            if m_type == "lightgbm":
                mlflow.lightgbm.log_model(
                    model,
                    artifact_path="model",
                    signature=signature,
                    input_example=input_example,
                )
            elif m_type == "xgboost":
                mlflow.xgboost.log_model(
                    model,
                    artifact_path="model",
                    signature=signature,
                    input_example=input_example,
                )
            else:
                mlflow.sklearn.log_model(
                    model,
                    artifact_path="model",
                    signature=signature,
                    input_example=input_example,
                )

            results_summary["models"][m_type] = {
                "run_id": run_id,
                "val_pr_auc": val_metrics["pr_auc"],
                "val_threshold": val_threshold,
                "val_cost": val_metrics["total_cost_at_optimal"],
                "holdout_pr_auc": holdout_metrics["pr_auc"],
                "holdout_roc_auc": holdout_metrics["roc_auc"],
                "holdout_cost_at_val_threshold": holdout_metrics["total_cost_at_optimal"],
                "confusion_matrix": holdout_metrics["confusion_matrix"],
            }

            # Select champion strictly based on validation performance
            if val_metrics["pr_auc"] > best_val_pr_auc:
                best_val_pr_auc = val_metrics["pr_auc"]
                best_run_id = run_id
                best_model_name = m_type

    # Register champion model if requested
    if register_champion and best_run_id:
        if git_dirty:
            raise RuntimeError(
                f"Refusing to register champion model from a dirty git working tree. "
                f"Current SHA is {git_sha}, but uncommitted modifications exist. "
                f"Commit all changes to guarantee strict model reproducibility."
            )
        print(
            f"\nRegistering {best_model_name} (Run ID: {best_run_id}) as champion "
            f"based on validation PR-AUC ({best_val_pr_auc:.4f})..."
        )
        model_uri = f"runs:/{best_run_id}/model"
        registered_model_name = "sentinel-fraud-model"

        client = MlflowClient(tracking_uri=tracking_uri)
        # Create model version
        mv = mlflow.register_model(model_uri=model_uri, name=registered_model_name)
        # Assign champion alias
        client.set_registered_model_alias(
            name=registered_model_name,
            alias="champion",
            version=mv.version,
        )
        print(f"Model version {mv.version} registered and assigned alias 'champion'.")
        results_summary["champion"] = {
            "model_name": registered_model_name,
            "version": mv.version,
            "alias": "champion",
            "run_id": best_run_id,
            "selection_basis": "validation_pr_auc",
            "val_pr_auc": best_val_pr_auc,
        }

    # Save raw results JSON
    results_dir = Path(output_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    timestamp_slug = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    out_file = results_dir / f"training_results_{timestamp_slug}.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results_summary, f, indent=2)
    print(f"\nRaw training results saved to: {out_file}")

    return results_summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Sentinel Model Training Pipeline")
    parser.add_argument(
        "--data-path", type=str, default="data/raw/paysim.csv", help="Path to PaySim CSV"
    )
    parser.add_argument(
        "--model-type",
        type=str,
        default="all",
        choices=["baseline", "lightgbm", "xgboost", "all"],
    )
    parser.add_argument(
        "--sample-size", type=int, default=None, help="Optional sample row limit for benchmarking"
    )
    parser.add_argument(
        "--register-champion",
        action="store_true",
        help="Register best model as champion in MLflow",
    )
    parser.add_argument(
        "--tracking-uri",
        type=str,
        default="http://localhost:5000",
        help="MLflow Tracking Server URI",
    )

    args = parser.parse_args()
    run_training(
        data_path=args.data_path,
        model_type=args.model_type,
        sample_size=args.sample_size,
        register_champion=args.register_champion,
        tracking_uri=args.tracking_uri,
    )


if __name__ == "__main__":
    main()
