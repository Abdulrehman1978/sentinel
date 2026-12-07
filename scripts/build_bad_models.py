#!/usr/bin/env python3
"""scripts/build_bad_models.py

Register deliberately bad model versions for the Phase 8 rollback scenarios (ADR-0025,
PHASE 8 plan section 5). Each one wraps a good base version (default: the current ``champion``)
with ``pipelines.chaos.bad_models.BadModel``:

    uv run python scripts/build_bad_models.py --kind shuffled
    uv run python scripts/build_bad_models.py --kind slow --slow-ms 300

The new version copies the base run's ``val_optimal_threshold`` param and ``holdout_hash`` /
``git_sha`` tags (the inference API reads them at load time) and is tagged
``sentinel.bad_model=<kind>`` and ``sentinel.base_version=<N>``. **No alias is moved.** To
release it as a canary, pin it with ``SENTINEL_MODEL_VERSION`` (the release script in PR 8.4).

Requires MLFLOW_TRACKING_URI / MLFLOW_S3_ENDPOINT_URL / AWS_* in the environment, e.g. via
port-forwards to the kind cluster's MLflow and MinIO.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import mlflow
from mlflow.tracking import MlflowClient

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from pipelines.chaos.bad_models import BAD_KINDS, BadModel  # noqa: E402

COPIED_PARAMS = ("val_optimal_threshold",)
COPIED_TAGS = ("holdout_hash", "git_sha", "git_dirty")
EXPERIMENT = "sentinel-bad-models"


def resolve_base(client: MlflowClient, model_name: str, base_version: str | None) -> Any:
    if base_version:
        return client.get_model_version(model_name, base_version)
    return client.get_model_version_by_alias(model_name, "champion")


def copied_metadata(
    params: dict[str, str], tags: dict[str, str]
) -> tuple[dict[str, str], dict[str, str]]:
    """Params/tags the inference API needs from the base run. Missing threshold is an error."""
    if "val_optimal_threshold" not in params and "val_optimal_threshold" not in tags:
        raise ValueError("base run has no val_optimal_threshold; refusing to build a bad model")
    out_params = {k: params[k] for k in COPIED_PARAMS if k in params}
    if "val_optimal_threshold" not in out_params:
        out_params["val_optimal_threshold"] = tags["val_optimal_threshold"]
    out_tags = {k: tags[k] for k in COPIED_TAGS if k in tags}
    return out_params, out_tags


def build(*, model_name: str, kind: str, slow_ms: int, base_version: str | None) -> dict[str, Any]:
    client = MlflowClient()
    base = resolve_base(client, model_name, base_version)
    base_run = client.get_run(str(base.run_id))
    params, tags = copied_metadata(dict(base_run.data.params), dict(base_run.data.tags))
    base_uri = f"models:/{model_name}/{base.version}"
    signature = mlflow.models.get_model_info(base_uri).signature

    mlflow.set_experiment(EXPERIMENT)
    with mlflow.start_run(run_name=f"bad-{kind}-from-v{base.version}") as run:
        mlflow.log_params({**params, "bad_model_kind": kind, "slow_ms": slow_ms})
        mlflow.set_tags(
            {
                **tags,
                "sentinel.bad_model": kind,
                "sentinel.base_version": str(base.version),
                "sentinel.purpose": "phase8-rollback-evidence",
            }
        )
        mlflow.pyfunc.log_model(
            name="model",
            python_model=BadModel(kind=kind, slow_ms=slow_ms),  # type: ignore[arg-type]
            artifacts={"base_model": base_uri},
            signature=signature,
        )
        run_id = run.info.run_id

    mv = mlflow.register_model(f"runs:/{run_id}/model", model_name)
    client.set_model_version_tag(model_name, str(mv.version), "sentinel.bad_model", kind)
    client.update_model_version(
        model_name,
        str(mv.version),
        description=(
            f"DELIBERATELY BAD ({kind}) wrapper of v{base.version} for Phase 8 rollback evidence. "
            "Never promote."
        ),
    )
    return {
        "model_name": model_name,
        "bad_version": str(mv.version),
        "kind": kind,
        "slow_ms": slow_ms if kind == "slow" else None,
        "base_version": str(base.version),
        "run_id": run_id,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Register a deliberately bad model version")
    parser.add_argument("--kind", choices=BAD_KINDS, required=True)
    parser.add_argument("--slow-ms", type=int, default=300)
    parser.add_argument("--base-version", default=None, help="default: current champion")
    parser.add_argument("--model-name", default="sentinel-fraud-model")
    args = parser.parse_args(argv)

    if not os.environ.get("MLFLOW_TRACKING_URI"):
        parser.error("MLFLOW_TRACKING_URI must be set (e.g. http://localhost:5000)")

    result = build(
        model_name=args.model_name,
        kind=args.kind,
        slow_ms=args.slow_ms,
        base_version=args.base_version,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
