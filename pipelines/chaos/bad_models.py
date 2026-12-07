"""Deliberately bad models for the Phase 8 rollback scenarios (AGENTS.md §10.3 item 5).

These wrap a *good*, already-registered model version and break it in one controlled way, so a
canary release of the wrapped version must be aborted by Argo Rollouts analysis:

* ``shuffled`` - corrupted feature mapping. Feature values are rotated across columns while the
  column names stay the same, so the model never raises an error but its scores are wrong. The
  score-sanity analysis (score distribution vs the stable version) must catch it.
* ``slow`` - adds a fixed delay per ``predict`` call. The p95-latency analysis must catch it.

The classes live in ``pipelines/`` (copied into the inference image) so MLflow pickles them by
reference and the inference API can load them as ordinary pyfunc models. Production code has no
fault flags: the badness exists only inside these registered model versions, which
``scripts/build_bad_models.py`` creates and tags ``sentinel.bad_model``.
"""

from __future__ import annotations

import time
from typing import Any, Literal

import mlflow
import numpy as np
import numpy.typing as npt
import pandas as pd
from mlflow.pyfunc.model import PythonModel

BadKind = Literal["shuffled", "slow"]
BAD_KINDS: tuple[BadKind, ...] = ("shuffled", "slow")


def corrupt_feature_mapping(features: pd.DataFrame) -> pd.DataFrame:
    """Rotate each row's values one column to the right, keeping column names and dtypes.

    Column ``i`` receives the value that belonged to column ``i - 1``. Names are unchanged, so
    libraries that check feature names (e.g. XGBoost) accept the frame and the error is silent.
    """
    if features.shape[1] < 2:
        raise ValueError("need at least two feature columns to corrupt the mapping")
    rotated = np.roll(features.to_numpy(), shift=1, axis=1)
    return pd.DataFrame(rotated, columns=features.columns, index=features.index).astype(
        features.dtypes.to_dict()
    )


def load_native_model(model_uri: str) -> Any:
    """Load a registered model with its native flavor so ``predict_proba`` is available.

    Mirrors the inference API's loader order (XGBoost, LightGBM, scikit-learn).
    """
    errors: list[str] = []
    for loader in (
        mlflow.xgboost.load_model,
        mlflow.lightgbm.load_model,
        mlflow.sklearn.load_model,
    ):
        try:
            return loader(model_uri)
        except Exception as exc:  # noqa: BLE001 - try the next flavor
            errors.append(f"{loader.__module__}: {exc}")
    raise RuntimeError(f"could not load {model_uri} with a native flavor: {errors}")


def positive_class_scores(model: Any, features: pd.DataFrame) -> npt.NDArray[np.float64]:
    """Fraud probabilities (positive class) from a classifier or a score-returning model."""
    if hasattr(model, "predict_proba"):
        return np.asarray(model.predict_proba(features), dtype=np.float64)[:, 1]
    return np.asarray(model.predict(features), dtype=np.float64).reshape(-1)


class BadModel(PythonModel):
    """A pyfunc wrapper that breaks a good base model in one controlled way."""

    def __init__(self, kind: BadKind, slow_ms: int = 300) -> None:
        if kind not in BAD_KINDS:
            raise ValueError(f"kind must be one of {BAD_KINDS}, got {kind!r}")
        if slow_ms < 0:
            raise ValueError("slow_ms must be >= 0")
        self.kind = kind
        self.slow_ms = slow_ms
        self.base_model: Any = None

    def load_context(self, context: Any) -> None:
        self.base_model = load_native_model(context.artifacts["base_model"])

    # ``model_input`` is annotated ``Any`` on purpose: MLflow 3 derives input validation from
    # predict() type hints, and the logged signature (copied from the base model) already
    # describes the input. The inference API always passes a float32 DataFrame.
    def predict(
        self, context: Any, model_input: Any, params: Any = None
    ) -> npt.NDArray[np.float64]:
        if self.base_model is None:
            raise RuntimeError("base model not loaded")
        if not isinstance(model_input, pd.DataFrame):
            model_input = pd.DataFrame(model_input)
        if self.kind == "slow":
            time.sleep(self.slow_ms / 1000.0)
            return positive_class_scores(self.base_model, model_input)
        return positive_class_scores(self.base_model, corrupt_feature_mapping(model_input))
