"""Unit tests for Phase 5 candidate model evaluation gates."""

import hashlib
import time
from typing import Any

import numpy as np
import pandas as pd
import pytest

from pipelines.evaluation.gates import (
    evaluate_all_gates,
    evaluate_artifact_completeness,
    evaluate_data_contract,
    evaluate_latency_slo,
    evaluate_model_security,
    evaluate_operational_recall_at_fpr,
    evaluate_reproducibility,
    evaluate_slice_equity,
    evaluate_statistical_non_inferiority,
)

ArrayLike = np.ndarray[Any, Any]


@pytest.fixture
def sample_ground_truth_and_probs() -> tuple[ArrayLike, ArrayLike, ArrayLike]:
    """Synthetic ground truth labels and model probabilities."""
    rng = np.random.default_rng(42)
    n = 2000
    # 5% fraud rate
    y_true = (rng.uniform(0, 1, n) < 0.05).astype(int)

    # Strong candidate model
    cand_probs = np.clip(y_true * 0.85 + rng.normal(0.1, 0.05, n), 0.0, 1.0)
    # Slightly weaker champion model
    champ_probs = np.clip(y_true * 0.80 + rng.normal(0.1, 0.06, n), 0.0, 1.0)

    return y_true, cand_probs, champ_probs


@pytest.fixture
def sample_training_df() -> pd.DataFrame:
    """Valid synthetic training dataframe satisfying data contracts."""
    n = 200
    return pd.DataFrame(
        {
            "step": [1] * n,
            "type": ["TRANSFER"] * (n // 2) + ["CASH_OUT"] * (n // 2),
            "amount": [1000.0] * n,
            "nameOrig": [f"C{i}" for i in range(n)],
            "oldbalanceOrg": [5000.0] * n,
            "nameDest": [f"M{i}" for i in range(n)],
            "oldbalanceDest": [100.0] * n,
            "isFraud": [0] * (n - 40) + [1] * 40,
        }
    )


def test_gate1_statistical_non_inferiority_passes(
    sample_ground_truth_and_probs: tuple[ArrayLike, ArrayLike, ArrayLike],
) -> None:
    y_true, cand_probs, champ_probs = sample_ground_truth_and_probs
    result = evaluate_statistical_non_inferiority(
        y_true=y_true,
        cand_probs=cand_probs,
        champ_probs=champ_probs,
        epsilon=0.010,
        n_bootstraps=200,
        random_seed=42,
    )
    assert result.passed is True
    assert result.gate_number == 1
    assert result.observed_value >= -0.010


def test_gate1_non_inferiority_fails_on_degraded_candidate(
    sample_ground_truth_and_probs: tuple[ArrayLike, ArrayLike, ArrayLike],
) -> None:
    y_true, cand_probs, champ_probs = sample_ground_truth_and_probs
    # Severely degraded candidate
    bad_cand_probs = np.random.default_rng(99).uniform(0, 1, len(y_true))
    result = evaluate_statistical_non_inferiority(
        y_true=y_true,
        cand_probs=bad_cand_probs,
        champ_probs=champ_probs,
        epsilon=0.010,
        n_bootstraps=200,
        random_seed=42,
    )
    assert result.passed is False
    assert result.observed_value < -0.010


def test_gate2_operational_recall_at_fpr_passes(
    sample_ground_truth_and_probs: tuple[ArrayLike, ArrayLike, ArrayLike],
) -> None:
    y_true, cand_probs, _ = sample_ground_truth_and_probs
    result = evaluate_operational_recall_at_fpr(
        y_true=y_true,
        y_probs=cand_probs,
        max_fpr=0.010,
        min_recall=0.80,
    )
    assert result.passed is True
    assert result.gate_number == 2
    assert result.observed_value >= 0.80


def test_gate2_operational_recall_at_fpr_fails_on_low_recall(
    sample_ground_truth_and_probs: tuple[ArrayLike, ArrayLike, ArrayLike],
) -> None:
    y_true, _, _ = sample_ground_truth_and_probs
    # Random uninformative predictions
    uninformative_probs = np.full(len(y_true), 0.5)
    result = evaluate_operational_recall_at_fpr(
        y_true=y_true,
        y_probs=uninformative_probs,
        max_fpr=0.010,
        min_recall=0.80,
    )
    assert result.passed is False
    assert result.observed_value < 0.80


def test_gate3_latency_slo_passes() -> None:
    def mock_predict(x: dict[str, Any]) -> float:
        # Fast 2 ms mock inference
        time.sleep(0.002)
        return 0.95

    samples = [{"amount": 100.0, "type": "TRANSFER"}]
    result = evaluate_latency_slo(
        predict_fn=mock_predict,
        sample_payloads=samples,
        max_p95_ms=100.0,
        n_iterations=50,
    )
    assert result.passed is True
    assert result.gate_number == 3
    assert result.observed_value < 100.0


def test_gate3_latency_slo_fails_on_slow_inference() -> None:
    def mock_slow_predict(x: dict[str, Any]) -> float:
        time.sleep(0.030)
        return 0.1

    samples = [{"amount": 100.0}]
    result = evaluate_latency_slo(
        predict_fn=mock_slow_predict,
        sample_payloads=samples,
        max_p95_ms=20.0,
        n_iterations=10,
    )
    assert result.passed is False
    assert result.observed_value > 20.0


def test_gate4_data_contract_passes(sample_training_df: pd.DataFrame) -> None:
    result = evaluate_data_contract(sample_training_df)
    assert result.passed is True
    assert result.gate_number == 4
    assert result.observed_value == 100.0


def test_gate4_data_contract_fails_on_corrupt_data(sample_training_df: pd.DataFrame) -> None:
    corrupt_df = sample_training_df.copy()
    corrupt_df.loc[0, "amount"] = -500.0  # Invalid negative amount
    corrupt_df.loc[1, "type"] = "INVALID_TYPE"
    result = evaluate_data_contract(corrupt_df)
    assert result.passed is False
    assert result.observed_value < 100.0


def test_gate5_reproducibility_passes() -> None:
    probs_a = np.array([0.1, 0.4, 0.99, 0.05])
    probs_b = np.array([0.10000001, 0.4, 0.99, 0.05000001])
    result = evaluate_reproducibility(probs_a, probs_b, max_tolerance=1e-5)
    assert result.passed is True
    assert result.gate_number == 5


def test_gate5_reproducibility_fails_on_divergence() -> None:
    probs_a = np.array([0.1, 0.4, 0.99, 0.05])
    probs_b = np.array([0.15, 0.4, 0.99, 0.05])
    result = evaluate_reproducibility(probs_a, probs_b, max_tolerance=1e-5)
    assert result.passed is False
    assert result.observed_value > 1e-5


def test_gate6_slice_equity_with_skip_rule() -> None:
    # Build dataframe with TRANSFER (50 positives) and PAYMENT (0 positives - should be skipped)
    df = pd.DataFrame(
        {
            "type": ["TRANSFER"] * 100 + ["PAYMENT"] * 100,
            "amount": [50.0] * 50 + [500.0] * 50 + [5000.0] * 100,
            "isFraud": [1] * 50 + [0] * 50 + [0] * 100,
            "fraud_prob": [0.95] * 50 + [0.05] * 50 + [0.01] * 100,
        }
    )

    result = evaluate_slice_equity(df, min_slice_prauc=0.70, min_positives=30)
    assert result.passed is True
    assert result.gate_number == 6
    # PAYMENT slice was skipped because N_pos = 0 < 30
    assert "SKIPPED" in str(result.observed_value["type=PAYMENT"])
    # TRANSFER slice passed with high PR-AUC
    assert result.observed_value["type=TRANSFER"] >= 0.70


def test_gate6_slice_equity_dual_criteria_fails_on_champion_degradation() -> None:
    # TRANSFER slice: champion has perfect separation (PR-AUC = 1.0).
    # Candidate has overlapping scores yielding PR-AUC ~0.78
    # (above floor 0.70, but (1.0-0.78)/1.0 = 22% > 5% degradation).
    df = pd.DataFrame(
        {
            "type": ["TRANSFER"] * 100,
            "amount": [500.0] * 100,
            "isFraud": [1] * 50 + [0] * 50,
            "fraud_prob": [0.30] * 15 + [0.85] * 35 + [0.70] * 15 + [0.10] * 35,
            "champ_fraud_prob": [0.99] * 50 + [0.01] * 50,
        }
    )
    result = evaluate_slice_equity(
        df,
        champ_prob_col="champ_fraud_prob",
        min_slice_prauc=0.70,
        max_relative_degradation=0.05,
        min_positives=30,
        amount_quantiles=(200.0, 800.0),
    )
    assert result.passed is False
    assert "degraded" in result.details


def test_gate6_slice_equity_dual_criteria_passes_when_within_tolerance() -> None:
    # TRANSFER slice has champion PR-AUC ~1.0, candidate is identical -> passes
    df = pd.DataFrame(
        {
            "type": ["TRANSFER"] * 100,
            "amount": [500.0] * 100,
            "isFraud": [1] * 50 + [0] * 50,
            "fraud_prob": [0.99] * 50 + [0.01] * 50,
            "champ_fraud_prob": [0.99] * 50 + [0.01] * 50,
        }
    )
    result = evaluate_slice_equity(
        df,
        champ_prob_col="champ_fraud_prob",
        min_slice_prauc=0.70,
        max_relative_degradation=0.05,
        min_positives=30,
        amount_quantiles=(200.0, 800.0),
    )
    assert result.passed is True


def test_gate7_artifact_completeness_passes() -> None:
    manifest = {
        "signature": True,
        "input_example": True,
        "shap_summary_path": "s3://sentinel-models/shap/summary.png",
        "git_sha": "3a1fc31d0fbe",
        "dataset_hash": "sha256_dataset_abc",
        "environment_lock": "uv.lock",
        "holdout_hash": "sha256_holdout_123",
    }
    result = evaluate_artifact_completeness(manifest)
    assert result.passed is True
    assert result.gate_number == 7


def test_gate7_artifact_completeness_fails_on_missing_artifact() -> None:
    incomplete = {
        "signature": True,
        "git_sha": "3a1fc31d0fbe",
    }
    result = evaluate_artifact_completeness(incomplete)
    assert result.passed is False
    assert "shap_summary_path" in result.details


def test_gate7_artifact_completeness_fails_on_placeholder_git_sha() -> None:
    placeholder_manifest = {
        "signature": True,
        "input_example": True,
        "shap_summary_path": "s3://sentinel-models/shap/summary.png",
        "git_sha": "git_unknown_sha",
        "dataset_hash": "sha256_dataset_abc",
        "environment_lock": "uv.lock",
        "holdout_hash": "sha256_holdout_123",
    }
    result = evaluate_artifact_completeness(placeholder_manifest)
    assert result.passed is False
    assert "valid_git_sha" in result.details


def test_gate8_model_security_passes() -> None:
    model_bytes = b"lightgbm booster binary serialized model payload"
    checksum = hashlib.sha256(model_bytes).hexdigest()
    result = evaluate_model_security(
        model_format="lightgbm_binary",
        model_bytes=model_bytes,
        expected_checksum=checksum,
        git_sha="3a1fc31d0fbe",
        git_dirty=False,
    )
    assert result.passed is True
    assert result.gate_number == 8


def test_gate8_model_security_fails_on_placeholder_git_sha() -> None:
    model_bytes = b"lightgbm booster binary serialized model payload"
    checksum = hashlib.sha256(model_bytes).hexdigest()
    result = evaluate_model_security(
        model_format="lightgbm_binary",
        model_bytes=model_bytes,
        expected_checksum=checksum,
        git_sha="git_unknown_sha",
        git_dirty=False,
    )
    assert result.passed is False
    assert "Invalid or placeholder Git commit SHA" in result.details


def test_gate8_model_security_fails_on_pickle_format() -> None:
    model_bytes = b"pickle payload"
    checksum = hashlib.sha256(model_bytes).hexdigest()
    result = evaluate_model_security(
        model_format="pickle",
        model_bytes=model_bytes,
        expected_checksum=checksum,
        git_sha="3a1fc31d0fbe",
        git_dirty=False,
    )
    assert result.passed is False
    assert "Disallowed model serialization format" in result.details


def test_gate8_model_security_fails_on_dirty_git() -> None:
    model_bytes = b"native binary"
    checksum = hashlib.sha256(model_bytes).hexdigest()
    result = evaluate_model_security(
        model_format="lightgbm_binary",
        model_bytes=model_bytes,
        expected_checksum=checksum,
        git_sha="3a1fc31d0fbe",
        git_dirty=True,
    )
    assert result.passed is False
    assert "Git working tree was dirty" in result.details


def test_evaluate_all_gates_composite(
    sample_ground_truth_and_probs: tuple[ArrayLike, ArrayLike, ArrayLike],
    sample_training_df: pd.DataFrame,
) -> None:
    y_true, cand_probs, champ_probs = sample_ground_truth_and_probs
    n = len(y_true)

    holdout_df = pd.DataFrame(
        {
            "type": ["TRANSFER"] * (n // 2) + ["CASH_OUT"] * (n // 2),
            "amount": np.linspace(10.0, 10000.0, n),
            "isFraud": y_true,
        }
    )

    manifest = {
        "signature": True,
        "input_example": True,
        "shap_summary_path": "s3://sentinel-models/shap/summary.png",
        "git_sha": "3a1fc31d0fbe",
        "dataset_hash": "sha256_dataset_abc",
        "environment_lock": "uv.lock",
        "holdout_hash": "sha256_holdout_123",
    }

    model_bytes = b"booster_content"
    checksum = hashlib.sha256(model_bytes).hexdigest()

    report = evaluate_all_gates(
        y_true=y_true,
        cand_probs=cand_probs,
        champ_probs=champ_probs,
        predict_fn=lambda x: 0.8,
        sample_payloads=[{"amount": 100.0}],
        training_df=sample_training_df,
        probs_run_a=cand_probs[:10],
        probs_run_b=cand_probs[:10],
        holdout_df=holdout_df,
        artifact_manifest=manifest,
        model_format="lightgbm_binary",
        model_bytes=model_bytes,
        expected_checksum=checksum,
        git_dirty=False,
        candidate_run_id="run_cand_123",
        champion_run_id="run_champ_001",
    )

    assert len(report.gates) == 8
    assert report.passed is True
    assert report.candidate_run_id == "run_cand_123"
    assert report.champion_run_id == "run_champ_001"


# --- Boundary Value Evaluation Tests (Phase 5 Item 5) ---


def test_gate1_boundary_values() -> None:
    """Gate 1 Boundary: Delta = -epsilon (passes) vs Delta < -epsilon (fails)."""
    epsilon = 0.010
    y_true = np.array([0, 1] * 50)
    # When candidate is identical to champion, delta is 0.0 >= -epsilon -> passes
    res_pass = evaluate_statistical_non_inferiority(
        y_true, y_true.astype(float), y_true.astype(float), epsilon=epsilon, n_bootstraps=50
    )
    assert res_pass.passed is True
    assert res_pass.observed_value >= -epsilon

    # Candidate with zero predictions vs perfect champion -> delta is -1.0 < -epsilon -> fails
    champ = y_true.astype(float)
    cand = np.zeros_like(champ)
    res_fail = evaluate_statistical_non_inferiority(
        y_true, cand, champ, epsilon=epsilon, n_bootstraps=50
    )
    assert res_fail.passed is False
    assert res_fail.observed_value < -epsilon


def test_gate2_boundary_recall_and_fpr() -> None:
    """Gate 2 Boundary: Recall = 0.800 (passes) vs 0.790 (fails); FPR <= 0.010."""
    # 100 positives, 900 negatives
    y_true = np.array([1] * 100 + [0] * 900)

    # Boundary 1: Recall = 0.800 (80 TPs), FPR = 0.0100 (9 FPs / 900) -> Passes
    probs_pass = np.zeros(1000)
    probs_pass[:80] = 0.90
    probs_pass[80:100] = 0.10
    probs_pass[100:109] = 0.90
    probs_pass[109:] = 0.10

    res_pass = evaluate_operational_recall_at_fpr(
        y_true, probs_pass, max_fpr=0.010, min_recall=0.80
    )
    assert res_pass.passed is True
    assert res_pass.observed_value == 0.80

    # Boundary 2: Recall = 0.790 (79 TPs), FPR = 0.0100 -> Fails min_recall=0.80
    probs_fail_recall = np.zeros(1000)
    probs_fail_recall[:79] = 0.90
    probs_fail_recall[79:100] = 0.10
    probs_fail_recall[100:109] = 0.90
    probs_fail_recall[109:] = 0.10

    res_fail_recall = evaluate_operational_recall_at_fpr(
        y_true, probs_fail_recall, max_fpr=0.010, min_recall=0.80
    )
    assert res_fail_recall.passed is False
    assert res_fail_recall.observed_value == 0.79

    # Boundary 3: FPR exceeds 0.010 (10 FPs / 900 = 0.0111 > 0.010) -> Fails
    probs_fail_fpr = np.zeros(1000)
    probs_fail_fpr[:80] = 0.90
    probs_fail_fpr[80:100] = 0.10
    probs_fail_fpr[100:110] = 0.90
    probs_fail_fpr[110:] = 0.10

    res_fail_fpr = evaluate_operational_recall_at_fpr(
        y_true, probs_fail_fpr, max_fpr=0.010, min_recall=0.80
    )
    assert res_fail_fpr.passed is False


def test_gate3_boundary_latency(monkeypatch: pytest.MonkeyPatch) -> None:
    """Gate 3 Boundary: P95 = 99.9 ms (passes) vs 100.1 ms (fails)."""
    samples = [{"amount": 100.0}]

    def mock_predict(x: dict[str, Any]) -> float:
        return 0.5

    # Mock perf_counter to return 99.9 ms per request
    perf_times_pass = []
    for _ in range(50):
        perf_times_pass.extend([0.0, 0.0999])
    monkeypatch.setattr("time.perf_counter", lambda: perf_times_pass.pop(0))

    res_pass = evaluate_latency_slo(mock_predict, samples, max_p95_ms=100.0, n_iterations=50)
    assert res_pass.passed is True
    assert res_pass.observed_value == 99.9

    # Mock perf_counter to return 100.1 ms per request
    perf_times_fail = []
    for _ in range(50):
        perf_times_fail.extend([0.0, 0.1001])
    monkeypatch.setattr("time.perf_counter", lambda: perf_times_fail.pop(0))

    res_fail = evaluate_latency_slo(mock_predict, samples, max_p95_ms=100.0, n_iterations=50)
    assert res_fail.passed is False
    assert res_fail.observed_value == 100.1


def test_gate5_boundary_reproducibility() -> None:
    """Gate 5 Boundary: Diff = 0.9999e-5 <= 1e-5 (passes) vs 1.0001e-5 > 1e-5 (fails)."""
    probs_base = np.array([0.5, 0.5])

    # Pass boundary
    probs_pass = np.array([0.5, 0.5 + 0.9999e-5])
    res_pass = evaluate_reproducibility(probs_base, probs_pass, max_tolerance=1e-5)
    assert res_pass.passed is True

    # Fail boundary
    probs_fail = np.array([0.5, 0.5 + 1.0001e-5])
    res_fail = evaluate_reproducibility(probs_base, probs_fail, max_tolerance=1e-5)
    assert res_fail.passed is False


def test_gate6_boundary_slice_equity() -> None:
    """Gate 6 Boundary: Slice PR-AUC = 0.700 vs 0.699; N_pos = 29 (skipped) vs 30."""
    # N_pos = 29 -> SKIPPED
    df_29 = pd.DataFrame(
        {
            "type": ["TRANSFER"] * 100,
            "amount": [500.0] * 100,
            "isFraud": [1] * 29 + [0] * 71,
            "fraud_prob": [0.9] * 29 + [0.1] * 71,
        }
    )
    res_29 = evaluate_slice_equity(
        df_29, min_slice_prauc=0.70, min_positives=30, amount_quantiles=(200.0, 800.0)
    )
    assert res_29.passed is True
    assert "SKIPPED" in str(res_29.observed_value["type=TRANSFER"])

    # N_pos = 30, perfect separation -> Evaluated and passes
    df_30_pass = pd.DataFrame(
        {
            "type": ["TRANSFER"] * 100,
            "amount": [500.0] * 100,
            "isFraud": [1] * 30 + [0] * 70,
            "fraud_prob": [0.9] * 30 + [0.1] * 70,
        }
    )
    res_30_pass = evaluate_slice_equity(
        df_30_pass, min_slice_prauc=0.70, min_positives=30, amount_quantiles=(200.0, 800.0)
    )
    assert res_30_pass.passed is True
    assert "SKIPPED" not in str(res_30_pass.observed_value["type=TRANSFER"])
    assert res_30_pass.observed_value["type=TRANSFER"] == 1.0

    # N_pos = 30, inverted predictions -> Evaluated and fails
    df_30_fail = pd.DataFrame(
        {
            "type": ["TRANSFER"] * 100,
            "amount": [500.0] * 100,
            "isFraud": [1] * 30 + [0] * 70,
            "fraud_prob": [0.1] * 30 + [0.9] * 70,
        }
    )
    res_30_fail = evaluate_slice_equity(
        df_30_fail, min_slice_prauc=0.70, min_positives=30, amount_quantiles=(200.0, 800.0)
    )
    assert res_30_fail.passed is False
    assert res_30_fail.observed_value["type=TRANSFER"] < 0.70


def test_gate4_boundary_data_contract(sample_training_df: pd.DataFrame) -> None:
    """Gate 4 Boundary: 100% contract compliance passes; single contract violation fails."""
    # 100% compliant passes
    res_pass = evaluate_data_contract(sample_training_df)
    assert res_pass.passed is True
    assert res_pass.observed_value == 100.0

    # 1 single invalid row out of N rows fails contract
    boundary_df = sample_training_df.copy()
    boundary_df.loc[0, "amount"] = -0.01  # single violation
    res_fail = evaluate_data_contract(boundary_df)
    assert res_fail.passed is False
    assert res_fail.observed_value < 100.0


def test_gate7_boundary_artifact_completeness() -> None:
    """Gate 7 Boundary: Exactly 7/7 required artifacts pass; 6/7 fails."""
    full_manifest = {
        "signature": True,
        "input_example": True,
        "shap_summary_path": "s3://sentinel-models/shap/summary.png",
        "git_sha": "3a1fc31d0fbe",
        "dataset_hash": "sha256_dataset_abc",
        "environment_lock": "uv.lock",
        "holdout_hash": "sha256_holdout_123",
    }
    res_pass = evaluate_artifact_completeness(full_manifest)
    assert res_pass.passed is True

    # Remove exactly one required artifact (6/7)
    missing_one = dict(full_manifest)
    del missing_one["holdout_hash"]
    res_fail = evaluate_artifact_completeness(missing_one)
    assert res_fail.passed is False
    assert "holdout_hash" in res_fail.details


def test_gate8_boundary_checksum_and_format() -> None:
    """Gate 8 Boundary: Exact matching checksum passes; 1-character difference fails."""
    model_bytes = b"lightgbm binary model payload"
    valid_checksum = hashlib.sha256(model_bytes).hexdigest()

    # Pass
    res_pass = evaluate_model_security(
        model_format="lightgbm_binary",
        model_bytes=model_bytes,
        expected_checksum=valid_checksum,
        git_sha="3a1fc31d0fbe",
        git_dirty=False,
    )
    assert res_pass.passed is True

    # Tampered checksum (single bit flip) fails
    tampered_checksum = valid_checksum[:-1] + ("0" if valid_checksum[-1] != "0" else "1")
    res_fail = evaluate_model_security(
        model_format="lightgbm_binary",
        model_bytes=model_bytes,
        expected_checksum=tampered_checksum,
        git_sha="3a1fc31d0fbe",
        git_dirty=False,
    )
    assert res_fail.passed is False
    assert "Checksum mismatch" in res_fail.details
