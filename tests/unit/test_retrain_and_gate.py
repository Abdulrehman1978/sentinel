"""Unit tests for pipelines/training/retrain_and_gate.py."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from pipelines.training.retrain_and_gate import get_git_info, run_pipeline

FIXTURE_PATH = Path("tests/fixtures/paysim_sample.csv")


def test_get_git_info() -> None:
    sha, dirty = get_git_info()
    assert isinstance(sha, str)
    assert len(sha) > 0
    assert isinstance(dirty, bool)


def test_run_pipeline_oom_test(tmp_path: Path) -> None:
    with patch("time.sleep", return_value=None):
        with patch("builtins.range", return_value=[0]):
            res = run_pipeline(
                mode="oom_test",
                data_path="dummy.csv",
                output_dir=str(tmp_path),
                register_challenger=False,
                tracking_uri=None,
            )
            assert res.get("status") == "oom_not_triggered"


def test_run_pipeline_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        run_pipeline(
            mode="passing",
            data_path=str(tmp_path / "non_existent.csv"),
            output_dir=str(tmp_path),
            register_challenger=False,
            tracking_uri=None,
        )


def test_run_pipeline_rejected_inferior(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MLFLOW_ALLOW_FILE_STORE", "true")
    out_dir = tmp_path / "results"
    out_dir.mkdir(parents=True, exist_ok=True)

    mock_client = MagicMock()
    mock_version = MagicMock()
    mock_version.version = "1"
    mock_version.run_id = "test_champ_run_001"
    mock_client.get_model_version_by_alias.return_value = mock_version

    with (
        patch("pipelines.training.retrain_and_gate.MlflowClient", return_value=mock_client),
        patch("pipelines.training.retrain_and_gate.mlflow") as mock_mlflow,
    ):
        mock_active_run = MagicMock()
        mock_active_run.info.run_id = "test_cand_run_001"
        mock_mlflow.start_run.return_value.__enter__.return_value = mock_active_run

        champ_booster = MagicMock()
        champ_booster.predict.return_value = np.zeros(20)
        mock_mlflow.lightgbm.load_model.return_value = champ_booster

        result = run_pipeline(
            mode="rejected_inferior",
            data_path=str(FIXTURE_PATH),
            output_dir=str(out_dir),
            register_challenger=True,
            tracking_uri=f"file://{tmp_path}/mlruns",
        )

        assert "metadata" in result
        assert result["metadata"]["mode"] == "rejected_inferior"
        assert result["gates_evaluation"]["all_passed"] is False
        assert result["gates_evaluation"]["challenger_promoted"] is False
        assert result["gates_evaluation"]["champion_preserved"] is True

        report_file = out_dir / "phase5_rejected_inferior.json"
        assert report_file.exists()
        with open(report_file) as f:
            saved_data = json.load(f)
            assert saved_data["metadata"]["candidate_run_id"] == "test_cand_run_001"
