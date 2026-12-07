"""Tests for the Phase 8 deliberately bad model wrappers and their build script."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

import mlflow
import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

from pipelines.chaos.bad_models import (
    BadModel,
    corrupt_feature_mapping,
    positive_class_scores,
)
from pipelines.features.engineering import FEATURE_NAMES

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "build_bad_models.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_bad_models", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_bad_models"] = module
    spec.loader.exec_module(module)
    return module


def _features(n: int = 400, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    data = rng.normal(0.0, 1.0, size=(n, len(FEATURE_NAMES))).astype(np.float32)
    data[:, 0] = rng.lognormal(5.0, 1.5, n)  # amount-like scale differs from the rest
    return pd.DataFrame(data, columns=FEATURE_NAMES).astype(np.float32)


@pytest.fixture(scope="module")
def base_model() -> LogisticRegression:
    x = _features()
    y = (x["amount"] > x["amount"].median()).astype(int)
    return LogisticRegression(max_iter=1000).fit(x, y)


def test_corrupt_feature_mapping_rotates_values_and_keeps_names() -> None:
    df = pd.DataFrame({"a": [1.0, 4.0], "b": [2.0, 5.0], "c": [3.0, 6.0]}, dtype=np.float32)
    out = corrupt_feature_mapping(df)
    assert list(out.columns) == ["a", "b", "c"]
    assert out.dtypes.tolist() == df.dtypes.tolist()
    assert out.iloc[0].tolist() == [3.0, 1.0, 2.0]
    assert df.iloc[0].tolist() == [1.0, 2.0, 3.0]  # input not mutated


def test_corrupt_feature_mapping_needs_two_columns() -> None:
    with pytest.raises(ValueError):
        corrupt_feature_mapping(pd.DataFrame({"a": [1.0]}))


def test_shuffled_model_gives_silently_wrong_scores(base_model: LogisticRegression) -> None:
    bad = BadModel(kind="shuffled")
    bad.base_model = base_model
    x = _features(seed=1)
    good_scores = positive_class_scores(base_model, x)
    bad_scores = bad.predict(None, x)
    assert bad_scores.shape == (len(x),)
    assert np.all((bad_scores >= 0.0) & (bad_scores <= 1.0))
    # No exception, but the scores are materially different: what score-sanity analysis catches.
    assert float(np.mean(np.abs(bad_scores - good_scores))) > 0.2


def test_slow_model_sleeps_and_keeps_scores(base_model: LogisticRegression) -> None:
    bad = BadModel(kind="slow", slow_ms=250)
    bad.base_model = base_model
    x = _features(n=5, seed=2)
    with patch("pipelines.chaos.bad_models.time.sleep") as sleep:
        scores = bad.predict(None, x)
    sleep.assert_called_once_with(0.25)
    np.testing.assert_allclose(scores, positive_class_scores(base_model, x))


def test_bad_model_validates_arguments_and_load_state() -> None:
    with pytest.raises(ValueError):
        BadModel(kind="broken")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        BadModel(kind="slow", slow_ms=-1)
    with pytest.raises(RuntimeError):
        BadModel(kind="shuffled").predict(None, _features(n=2))


def test_pyfunc_round_trip_like_the_inference_api(
    base_model: LogisticRegression, tmp_path: Path
) -> None:
    """Save base + wrapper with MLflow and load via pyfunc, as ModelManager's last fallback does."""
    base_path = tmp_path / "base"
    mlflow.sklearn.save_model(base_model, str(base_path))
    bad_path = tmp_path / "bad"
    mlflow.pyfunc.save_model(
        str(bad_path),
        python_model=BadModel(kind="shuffled"),
        artifacts={"base_model": str(base_path)},
    )
    loaded = mlflow.pyfunc.load_model(str(bad_path))
    x = _features(n=50, seed=3)
    scores = np.asarray(loaded.predict(x))
    assert scores.shape == (50,)
    assert float(scores[0]) == pytest.approx(
        float(positive_class_scores(base_model, corrupt_feature_mapping(x.iloc[[0]]))[0])
    )


def test_copied_metadata_requires_threshold() -> None:
    script = _load_script()
    params, tags = script.copied_metadata(
        {"val_optimal_threshold": "0.41", "other": "x"},
        {"holdout_hash": "h", "git_sha": "s", "unrelated": "u"},
    )
    assert params == {"val_optimal_threshold": "0.41"}
    assert tags == {"holdout_hash": "h", "git_sha": "s"}
    params, _ = script.copied_metadata({}, {"val_optimal_threshold": "0.5"})
    assert params == {"val_optimal_threshold": "0.5"}
    with pytest.raises(ValueError):
        script.copied_metadata({}, {})
