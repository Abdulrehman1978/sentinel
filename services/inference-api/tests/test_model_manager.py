"""Tests for ModelManager loading, retry backoff, and last-known-good fallback."""

from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from src.config import Settings
from src.model_manager import ModelManager


@pytest.fixture
def mock_settings() -> Settings:
    return Settings(
        mlflow_tracking_uri="http://mock-mlflow:5000",
        model_name="sentinel-fraud-model",
        model_alias="champion",
        mlflow_max_retries=3,
        mlflow_retry_backoff_base=0.01,
    )


def test_model_manager_loads_metadata_dynamically(mock_settings: Settings) -> None:
    """Verify threshold, version, run ID, and holdout hash are read dynamically from MLflow."""
    manager = ModelManager(mock_settings)

    mock_client = MagicMock()
    mock_mv = MagicMock()
    mock_mv.version = "2"
    mock_mv.run_id = "run_dynamic_987"
    mock_client.get_model_version_by_alias.return_value = mock_mv

    mock_run = MagicMock()
    mock_run.data.tags = {
        "holdout_hash": "dynamic_sha256_hash_123456",
        "git_sha": "commit_sha_abc123",
    }
    mock_run.data.params = {
        "val_optimal_threshold": "0.785",
    }
    mock_client.get_run.return_value = mock_run

    mock_model = MagicMock()
    mock_model.predict_proba.return_value = np.array([[0.1, 0.9]])

    with patch("src.model_manager.MlflowClient", return_value=mock_client):
        with patch.object(manager, "_load_model_artifact", return_value=mock_model):
            with patch.object(manager, "_warmup_model"):
                manager.load_champion_model()

    assert manager.model_version == "2"
    assert manager.model_run_id == "run_dynamic_987"
    assert manager.decision_threshold == 0.785
    assert manager.holdout_hash == "dynamic_sha256_hash_123456"
    assert manager.git_sha == "commit_sha_abc123"
    assert manager.status == "ready"


def test_model_manager_startup_retry_backoff(mock_settings: Settings) -> None:
    """Verify startup retries with backoff when MLflow is initially down."""
    manager = ModelManager(mock_settings)

    mock_client = MagicMock()
    # Fails 2 times with connection error, then succeeds on 3rd attempt
    mock_client.get_model_version_by_alias.side_effect = [
        ConnectionError("MLflow unreachable"),
        ConnectionError("MLflow restarting"),
        MagicMock(version="2", run_id="run_3"),
    ]
    mock_run = MagicMock()
    mock_run.data.tags = {"holdout_hash": "hash_3", "git_sha": "sha_3"}
    mock_run.data.params = {"val_optimal_threshold": "0.75"}
    mock_client.get_run.return_value = mock_run

    mock_model = MagicMock()

    with patch("src.model_manager.MlflowClient", return_value=mock_client):
        with patch.object(manager, "_load_model_artifact", return_value=mock_model):
            with patch.object(manager, "_warmup_model"):
                manager.load_champion_model(max_retries=3)

    assert manager.status == "ready"
    assert manager.model_version == "2"
    champion_calls = [
        c for c in mock_client.get_model_version_by_alias.call_args_list if c.args[1] == "champion"
    ]
    assert len(champion_calls) == 3


def test_failed_reload_preserves_last_known_good_model(mock_settings: Settings) -> None:
    """Verify failed reload preserves the active last-known-good (LKG) model."""
    manager = ModelManager(mock_settings)
    original_model = MagicMock()
    manager.model = original_model
    manager.model_version = "1"
    manager.model_run_id = "lkg_run_001"
    manager.decision_threshold = 0.85
    manager.status = "ready"

    mock_client = MagicMock()
    # Candidate version 2 exists, but model artifact fails to load/deserialize
    mock_client.get_model_version_by_alias.return_value = MagicMock(
        version="2", run_id="bad_run_002"
    )
    mock_run = MagicMock()
    mock_run.data.tags = {"holdout_hash": "new_hash", "git_sha": "new_sha"}
    mock_run.data.params = {"val_optimal_threshold": "0.90"}
    mock_client.get_run.return_value = mock_run

    with patch("src.model_manager.MlflowClient", return_value=mock_client):
        with patch.object(
            manager,
            "_load_model_artifact",
            side_effect=RuntimeError("Corrupted pickle artifact"),
        ):
            reload_result = manager.reload_model()

    # Must report failure
    assert reload_result["success"] is False
    assert "Corrupted pickle artifact" in reload_result["error"]
    assert reload_result["active_model_version"] == "1"

    # LKG state must remain strictly intact
    assert manager.model == original_model
    assert manager.model_version == "1"
    assert manager.model_run_id == "lkg_run_001"
    assert manager.decision_threshold == 0.85
    assert manager.status == "ready"


def test_predict_scoring_and_threshold_decision(mock_settings: Settings) -> None:
    """Verify prediction scoring maps probabilities to FRAUD or LEGITIMATE."""
    manager = ModelManager(mock_settings)
    mock_model = MagicMock()
    # First call: 0.95 (above threshold -> FRAUD)
    # Second call: 0.20 (below threshold -> LEGITIMATE)
    mock_model.predict_proba.side_effect = [
        np.array([[0.05, 0.95]]),
        np.array([[0.80, 0.20]]),
    ]
    manager.model = mock_model
    manager.decision_threshold = 0.78
    manager.status = "ready"

    sample_tx = {
        "step": 50,
        "type": "TRANSFER",
        "amount": 50000.0,
        "nameOrig": "C1",
        "oldbalanceOrg": 50000.0,
        "nameDest": "C2",
        "oldbalanceDest": 0.0,
    }

    prob1, decision1, _, _ = manager.predict(sample_tx)
    assert decision1 == "FRAUD"
    assert prob1 == 0.95

    prob2, decision2, _, _ = manager.predict(sample_tx)
    assert decision2 == "LEGITIMATE"
    assert prob2 == 0.20


def test_load_champion_model_exhausts_retries_raises_runtime_error(
    mock_settings: Settings,
) -> None:
    """Verify that exhausting all retry attempts sets status to failed and raises RuntimeError."""
    manager = ModelManager(mock_settings)
    mock_client = MagicMock()
    mock_client.get_model_version_by_alias.side_effect = ConnectionError(
        "MLflow connection refused"
    )

    with patch("src.model_manager.MlflowClient", return_value=mock_client):
        with pytest.raises(RuntimeError, match="Failed to load champion model after 3 attempts"):
            manager.load_champion_model(max_retries=3)

    assert manager.status == "failed"
    assert manager.model is None


def test_load_model_artifact_fallbacks(mock_settings: Settings) -> None:
    """Verify fallback across xgboost, lightgbm, sklearn, and pyfunc loaders."""
    manager = ModelManager(mock_settings)

    # 1. XGBoost succeeds
    with patch("mlflow.xgboost.load_model", return_value="xgb_model"):
        assert manager._load_model_artifact("models:/m/1") == "xgb_model"

    # 2. XGBoost fails, LightGBM succeeds
    with patch("mlflow.xgboost.load_model", side_effect=Exception("not xgb")):
        with patch("mlflow.lightgbm.load_model", return_value="lgb_model"):
            assert manager._load_model_artifact("models:/m/1") == "lgb_model"

    # 3. XGBoost, LightGBM, and Sklearn fail, pyfunc succeeds
    with patch("mlflow.xgboost.load_model", side_effect=Exception("not xgb")):
        with patch("mlflow.lightgbm.load_model", side_effect=Exception("not lgb")):
            with patch("mlflow.sklearn.load_model", side_effect=Exception("not sklearn")):
                with patch("mlflow.pyfunc.load_model", return_value="pyfunc_model"):
                    assert manager._load_model_artifact("models:/m/1") == "pyfunc_model"

    # 4. All fail -> raises RuntimeError
    with patch("mlflow.xgboost.load_model", side_effect=Exception("fail1")):
        with patch("mlflow.lightgbm.load_model", side_effect=Exception("fail2")):
            with patch("mlflow.sklearn.load_model", side_effect=Exception("fail3")):
                with patch("mlflow.pyfunc.load_model", side_effect=Exception("fail4")):
                    with pytest.raises(RuntimeError, match="Failed to deserialize model"):
                        manager._load_model_artifact("models:/m/1")


def test_predict_shadow_model_enabled(mock_settings: Settings) -> None:
    """Verify challenger shadow model is scored and compared without impacting return decision."""
    settings = Settings(
        shadow_model_alias="challenger",
    )
    manager = ModelManager(settings)

    mock_champ = MagicMock()
    mock_champ.predict_proba.return_value = np.array([[0.10, 0.90]])
    manager.model = mock_champ
    manager.decision_threshold = 0.78
    manager.status = "ready"

    mock_shadow = MagicMock()
    mock_shadow.predict_proba.return_value = np.array([[0.85, 0.15]])
    manager.shadow_model = mock_shadow
    manager.shadow_version = "3"

    sample_tx = {
        "step": 10,
        "type": "TRANSFER",
        "amount": 1000.0,
        "nameOrig": "C1",
        "oldbalanceOrg": 1000.0,
        "nameDest": "C2",
        "oldbalanceDest": 0.0,
    }

    prob, decision, shadow_meta, _ = manager.predict(sample_tx)
    assert prob == 0.90
    assert decision == "FRAUD"
    assert shadow_meta is not None
    assert shadow_meta["shadow_score"] == 0.15
    assert shadow_meta["shadow_decision"] == "LEGITIMATE"


def test_predict_raises_when_not_ready(mock_settings: Settings) -> None:
    """Verify predict raises RuntimeError when no model is active."""
    manager = ModelManager(mock_settings)
    manager.model = None

    with pytest.raises(RuntimeError, match="Model is not ready for inference"):
        manager.predict(
            {
                "step": 1,
                "type": "PAYMENT",
                "amount": 10.0,
                "nameOrig": "C1",
                "oldbalanceOrg": 10.0,
                "nameDest": "M1",
                "oldbalanceDest": 0.0,
            }
        )


def test_reload_model_success_path(mock_settings: Settings) -> None:
    """Verify reload_model successfully loads new champion version."""
    manager = ModelManager(mock_settings)
    manager.model = MagicMock()
    manager.model_version = "1"
    manager.decision_threshold = 0.50
    manager.status = "ready"

    mock_client = MagicMock()
    mock_client.get_model_version_by_alias.return_value = MagicMock(version="2", run_id="run_v2")
    mock_run = MagicMock()
    mock_run.data.tags = {"holdout_hash": "hash_v2", "git_sha": "sha_v2"}
    mock_run.data.params = {"val_optimal_threshold": "0.78"}
    mock_client.get_run.return_value = mock_run

    new_model = MagicMock()
    with patch("src.model_manager.MlflowClient", return_value=mock_client):
        with patch.object(manager, "_load_model_artifact", return_value=new_model):
            with patch.object(manager, "_warmup_model"):
                result = manager.reload_model()

    assert result["success"] is True
    assert result["model_version"] == "2"
    assert result["threshold"] == 0.78
    assert manager.model_version == "2"
    assert manager.model == new_model


def test_warmup_model_varieties(mock_settings: Settings) -> None:
    """Verify _warmup_model exercises both predict_proba and predict."""
    manager = ModelManager(mock_settings)

    # Model with predict_proba
    mock_proba = MagicMock()
    mock_proba.predict_proba.return_value = np.array([[0.5, 0.5]])
    manager._warmup_model(mock_proba)
    assert mock_proba.predict_proba.call_count == 1

    # Model without predict_proba (predict only)
    mock_pred = MagicMock(spec=["predict"])
    mock_pred.predict.return_value = np.array([0])
    manager._warmup_model(mock_pred)
    assert mock_pred.predict.call_count == 1


def test_shadow_mode_evaluation_with_divergent_models(mock_settings: Settings) -> None:
    """Verify shadow mode evaluates divergent models without altering champion score."""
    manager = ModelManager(mock_settings)
    manager.status = "ready"
    manager.decision_threshold = 0.70

    # 1. Champion Model: Predicts High Fraud (0.95 -> FRAUD)
    champion_mock = MagicMock()
    champion_mock.predict_proba.return_value = np.array([[0.05, 0.95]])
    manager.model = champion_mock

    # 2. Challenger (Shadow) Model: Predicts Low Fraud (0.12 -> LEGITIMATE)
    challenger_mock = MagicMock()
    challenger_mock.predict_proba.return_value = np.array([[0.88, 0.12]])
    manager.shadow_model = challenger_mock
    manager.shadow_version = "v_challenger_1"
    manager.shadow_run_id = "run_challenger_99"
    manager.shadow_threshold = 0.50

    sample_tx = {
        "step": 1,
        "type": "TRANSFER",
        "amount": 1000.0,
        "nameOrig": "C123",
        "oldbalanceOrg": 1000.0,
        "nameDest": "C456",
        "oldbalanceDest": 0.0,
    }

    fraud_prob, decision, shadow_res, feats = manager.predict(sample_tx)

    # Assert Champion Decision & Score are completely untouched
    assert fraud_prob == 0.95
    assert decision == "FRAUD"

    # Assert Shadow Evaluation captures the divergent prediction
    assert shadow_res is not None
    assert shadow_res["shadow_score"] == 0.12
    assert shadow_res["shadow_decision"] == "LEGITIMATE"
    assert shadow_res["shadow_version"] == "v_challenger_1"
    assert shadow_res["shadow_score"] != fraud_prob  # Proves deliberate divergence


def test_shadow_mode_failure_never_alters_champion_response(mock_settings: Settings) -> None:
    """Verify that any shadow model exception is swallowed and never alters champion inference."""
    manager = ModelManager(mock_settings)
    manager.status = "ready"
    manager.decision_threshold = 0.70

    champion_mock = MagicMock()
    champion_mock.predict_proba.return_value = np.array([[0.05, 0.95]])
    manager.model = champion_mock

    # Broken shadow model that raises an unexpected exception
    broken_shadow = MagicMock()
    broken_shadow.predict_proba.side_effect = RuntimeError("Broken shadow model weight matrix")
    manager.shadow_model = broken_shadow
    manager.shadow_version = "v_broken"

    sample_tx = {
        "step": 1,
        "type": "TRANSFER",
        "amount": 1000.0,
        "nameOrig": "C123",
        "oldbalanceOrg": 1000.0,
        "nameDest": "C456",
        "oldbalanceDest": 0.0,
    }

    # Should not raise exception
    fraud_prob, decision, shadow_res, feats = manager.predict(sample_tx)

    # Primary response is still 100% valid
    assert fraud_prob == 0.95
    assert decision == "FRAUD"
    assert shadow_res is None  # Handled safely


def _mock_registry(version: str, run_id: str) -> MagicMock:
    client = MagicMock()
    mv = MagicMock(version=version, run_id=run_id)
    client.get_model_version.return_value = mv
    client.get_model_version_by_alias.side_effect = lambda name, alias: (
        mv if alias == "champion" else (_ for _ in ()).throw(LookupError(alias))
    )
    run = MagicMock()
    run.data.tags = {"holdout_hash": "pinned_hash_0001", "git_sha": "sha_pinned"}
    run.data.params = {"val_optimal_threshold": "0.6"}
    client.get_run.return_value = run
    return client


def test_pinned_version_loads_exact_registry_version(mock_settings: Settings) -> None:
    """ADR-0025: SENTINEL_MODEL_VERSION loads models:/<name>/<version>, not the alias."""
    settings = mock_settings.model_copy(update={"model_version": "7"})
    manager = ModelManager(settings)
    client = _mock_registry("7", "run_pinned_7")

    with patch("src.model_manager.MlflowClient", return_value=client):
        with patch.object(manager, "_load_model_artifact", return_value=MagicMock()) as load:
            with patch.object(manager, "_warmup_model"):
                manager.load_champion_model()

    client.get_model_version.assert_called_once_with("sentinel-fraud-model", "7")
    assert load.call_args_list[0].args[0] == "models:/sentinel-fraud-model/7"
    assert manager.model_version == "7"
    assert manager.pinned_version == "7"
    assert manager.load_source == "version-7"
    assert manager.status == "ready"


def test_alias_mode_is_unchanged_without_pin(mock_settings: Settings) -> None:
    manager = ModelManager(mock_settings)
    client = _mock_registry("3", "run_alias_3")

    with patch("src.model_manager.MlflowClient", return_value=client):
        with patch.object(manager, "_load_model_artifact", return_value=MagicMock()) as load:
            with patch.object(manager, "_warmup_model"):
                manager.load_champion_model()

    client.get_model_version.assert_not_called()
    assert load.call_args_list[0].args[0] == "models:/sentinel-fraud-model@champion"
    assert manager.pinned_version is None
    assert manager.load_source == "champion"


def test_reload_with_pin_keeps_the_pinned_version(mock_settings: Settings) -> None:
    """Hot-reload must not silently follow a moved alias when a version is pinned."""
    settings = mock_settings.model_copy(update={"model_version": "7"})
    manager = ModelManager(settings)
    client = _mock_registry("7", "run_pinned_7")

    with patch("src.model_manager.MlflowClient", return_value=client):
        with patch.object(manager, "_load_model_artifact", return_value=MagicMock()) as load:
            with patch.object(manager, "_warmup_model"):
                result = manager.reload_model()

    assert result["success"] is True
    assert result["model_version"] == "7"
    assert load.call_args_list[0].args[0] == "models:/sentinel-fraud-model/7"
    client.get_model_version_by_alias.assert_called_once_with("sentinel-fraud-model", "challenger")


def test_pinned_version_missing_in_registry_fails_closed(mock_settings: Settings) -> None:
    """A pin to a version that does not exist must not fall back to the alias."""
    settings = mock_settings.model_copy(
        update={"model_version": "99", "mlflow_max_retries": 2, "mlflow_retry_backoff_base": 0.0}
    )
    manager = ModelManager(settings)
    client = _mock_registry("7", "run_pinned_7")
    client.get_model_version.side_effect = LookupError("RESOURCE_DOES_NOT_EXIST: version 99")

    with patch("src.model_manager.MlflowClient", return_value=client):
        with pytest.raises(RuntimeError, match="after 2 attempts"):
            manager.load_champion_model()

    client.get_model_version_by_alias.assert_not_called()
    assert manager.status == "failed"
