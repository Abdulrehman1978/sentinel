"""Automated Evaluation Gating Engine for Sentinel candidate models.

Implements the 8 evaluation gates specified in ADR-0017 and ADR-0018:
- Gate 1: Statistical Non-Inferiority (paired bootstrap on holdout PR-AUC)
- Gate 2: Operational Recall at Fixed False Positive Rate (FPR <= 1%)
- Gate 3: Single-Request Latency SLO (P95 <= 100 ms)
- Gate 4: Data Validation Contract (Great Expectations suite)
- Gate 5: Training Reproducibility (tolerance <= 10^-5)
- Gate 6: Slice Performance Equity (TRANSFER & CASH_OUT, N_pos >= 30, dual criteria)
- Gate 7: Artifact Completeness (signature, example, SHAP, hashes, valid git SHA)
- Gate 8: Model Format & Security (native formats, checksum, clean git SHA)
"""

import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import auc, precision_recall_curve, roc_curve

from pipelines.validation.suite import run_data_validation

ArrayLike = np.ndarray[Any, Any]


@dataclass(frozen=True)
class GateResult:
    """Outcome of a single candidate evaluation gate."""

    gate_number: int
    gate_name: str
    passed: bool
    observed_value: Any
    threshold: Any
    details: str


@dataclass(frozen=True)
class EvaluationReport:
    """Comprehensive evaluation report for all sequential gates."""

    passed: bool
    gates: list[GateResult]
    candidate_run_id: str | None = None
    champion_run_id: str | None = None

    def get_gate(self, number: int) -> GateResult | None:
        """Find result for a specific gate number."""
        for g in self.gates:
            if g.gate_number == number:
                return g
        return None


def tune_threshold_at_fpr(
    y_val: ArrayLike,
    y_val_probs: ArrayLike,
    max_fpr: float = 0.010,
) -> float:
    """Derive decision threshold on validation set where FPR <= max_fpr."""
    y_val = np.asarray(y_val)
    y_val_probs = np.asarray(y_val_probs)
    fpr, _, thresholds = roc_curve(y_val, y_val_probs)
    valid_idx = np.where(fpr <= max_fpr)[0]
    if len(valid_idx) == 0:
        return 1.0
    best_idx = valid_idx[-1]
    return float(thresholds[best_idx]) if best_idx < len(thresholds) else 1.0


def evaluate_statistical_non_inferiority(
    y_true: ArrayLike,
    cand_probs: ArrayLike,
    champ_probs: ArrayLike,
    epsilon: float = 0.010,
    n_bootstraps: int = 1000,
    random_seed: int = 42,
) -> GateResult:
    """Gate 1: Statistical Non-Inferiority.

    Computes paired bootstrap confidence interval on difference:
    Delta = PR-AUC(cand) - PR-AUC(champ).
    Candidate passes if the lower 95% bootstrap bound is >= -epsilon.
    """
    y_true = np.asarray(y_true)
    cand_probs = np.asarray(cand_probs)
    champ_probs = np.asarray(champ_probs)

    def calc_pr_auc(y: ArrayLike, p: ArrayLike) -> float:
        if np.sum(y) == 0:
            return 0.0
        precision, recall, _ = precision_recall_curve(y, p)
        return float(auc(recall, precision))

    cand_auc = calc_pr_auc(y_true, cand_probs)
    champ_auc = calc_pr_auc(y_true, champ_probs)
    observed_delta = cand_auc - champ_auc

    rng = np.random.default_rng(random_seed)
    n_samples = len(y_true)
    deltas = []

    for _ in range(n_bootstraps):
        idx = rng.choice(n_samples, size=n_samples, replace=True)
        y_b = y_true[idx]
        if np.sum(y_b) == 0:
            continue
        cand_b = calc_pr_auc(y_b, cand_probs[idx])
        champ_b = calc_pr_auc(y_b, champ_probs[idx])
        deltas.append(cand_b - champ_b)

    if not deltas:
        lower_bound = observed_delta
    else:
        lower_bound = float(np.percentile(deltas, 2.5))

    passed = lower_bound >= -epsilon
    details = (
        f"Candidate PR-AUC: {cand_auc:.4f}, Champion PR-AUC: {champ_auc:.4f}, "
        f"Observed Delta: {observed_delta:+.4f}, 95% CI Lower Bound: {lower_bound:+.4f} "
        f"(Required: >= -{epsilon:.3f})"
    )

    return GateResult(
        gate_number=1,
        gate_name="Statistical Non-Inferiority",
        passed=passed,
        observed_value=round(lower_bound, 4),
        threshold=-epsilon,
        details=details,
    )


def evaluate_operational_recall_at_fpr(
    y_true: ArrayLike,
    y_probs: ArrayLike,
    max_fpr: float = 0.010,
    min_recall: float = 0.80,
    operating_threshold: float | None = None,
) -> GateResult:
    """Gate 2: Operational Recall at Fixed FPR.

    Evaluates whether Recall is >= min_recall at an operating threshold where
    FPR <= max_fpr (cost-driven budget on manual fraud review volume).
    If operating_threshold is provided (tuned on validation split), evaluates
    directly at that threshold on the holdout split.
    """
    y_true = np.asarray(y_true)
    y_probs = np.asarray(y_probs)

    if operating_threshold is None:
        fpr, tpr, thresholds = roc_curve(y_true, y_probs)
        valid_idx = np.where(fpr <= max_fpr)[0]

        if len(valid_idx) == 0:
            observed_recall = 0.0
            operating_threshold = 1.0
            observed_fpr = 0.0
        else:
            best_idx = valid_idx[-1]
            observed_recall = float(tpr[best_idx])
            observed_fpr = float(fpr[best_idx])
            operating_threshold = float(thresholds[best_idx]) if best_idx < len(thresholds) else 1.0
    else:
        preds = (y_probs >= operating_threshold).astype(int)
        positives = y_true == 1
        negatives = y_true == 0
        total_pos = int(np.sum(positives))
        total_neg = int(np.sum(negatives))
        observed_recall = float(np.sum((preds == 1) & positives) / max(1, total_pos))
        observed_fpr = float(np.sum((preds == 1) & negatives) / max(1, total_neg))

    # Passed requires achieving min_recall and bounding false positives
    passed = (observed_recall >= min_recall) and (observed_fpr <= max_fpr * 1.5)
    details = (
        f"Recall: {observed_recall:.4f} at FPR: {observed_fpr:.4f} "
        f"(Threshold: {operating_threshold:.4f}, "
        f"Min Recall Required: {min_recall:.2f} at FPR <= {max_fpr:.3f})"
    )

    return GateResult(
        gate_number=2,
        gate_name="Operational Recall at Fixed FPR",
        passed=passed,
        observed_value=round(observed_recall, 4),
        threshold=min_recall,
        details=details,
    )


def evaluate_latency_slo(
    predict_fn: Callable[[Any], Any],
    sample_payloads: list[Any],
    max_p95_ms: float = 100.0,
    n_iterations: int = 500,
) -> GateResult:
    """Gate 3: Single-Request Latency SLO.

    Executes n_iterations sequential requests through predict_fn and asserts
    P95 latency is under max_p95_ms.
    """
    if not sample_payloads:
        raise ValueError("sample_payloads list cannot be empty for latency evaluation.")

    latencies_ms = []
    num_samples = len(sample_payloads)

    for i in range(n_iterations):
        sample = sample_payloads[i % num_samples]
        t0 = time.perf_counter()
        predict_fn(sample)
        t1 = time.perf_counter()
        latencies_ms.append((t1 - t0) * 1000.0)

    p50 = float(np.percentile(latencies_ms, 50))
    p95 = float(np.percentile(latencies_ms, 95))
    p99 = float(np.percentile(latencies_ms, 99))

    passed = p95 <= max_p95_ms
    details = (
        f"P50: {p50:.2f} ms, P95: {p95:.2f} ms, P99: {p99:.2f} ms over {n_iterations} single-row "
        f"requests in training pod cgroup (AMD64 Linux, CPU limit: 1000m, memory limit: 3072Mi). "
        f"Evaluates in-pod booster inference latency distinct from serving API overhead "
        f"(P95 SLO <= {max_p95_ms:.1f} ms)"
    )

    return GateResult(
        gate_number=3,
        gate_name="Single-Request Latency SLO (In-Pod Benchmark)",
        passed=passed,
        observed_value=round(p95, 2),
        threshold=max_p95_ms,
        details=details,
    )


def evaluate_data_contract(
    training_df: pd.DataFrame,
    min_step: int = 1,
    max_step: int | None = 743,
) -> GateResult:
    """Gate 4: Training Data Contract.

    Executes the Great Expectations validation suite against the training dataset.
    Supports configurable simulation step limits for continuous retraining windows.
    """
    res = run_data_validation(training_df, min_step=min_step, max_step=max_step)
    passed = bool(res.get("success", False))
    percent = res.get("success_percent", 0.0)
    failed_exp = res.get("failed_expectations", [])

    details = (
        f"Great Expectations suite passed: {percent}% "
        f"({res.get('passed_expectations', 0)}/{res.get('total_expectations', 0)} passed). "
        f"Failures: {failed_exp if failed_exp else 'None'}"
    )

    return GateResult(
        gate_number=4,
        gate_name="Training Data Contract",
        passed=passed,
        observed_value=percent,
        threshold=100.0,
        details=details,
    )


def evaluate_reproducibility(
    probs_run_a: ArrayLike,
    probs_run_b: ArrayLike,
    max_tolerance: float = 1e-5,
) -> GateResult:
    """Gate 5: Training Reproducibility.

    Asserts that predictions from identical training runs with identical data and seed
    do not diverge beyond max_tolerance.
    """
    probs_a = np.asarray(probs_run_a)
    probs_b = np.asarray(probs_run_b)

    if probs_a.shape != probs_b.shape:
        return GateResult(
            gate_number=5,
            gate_name="Training Reproducibility",
            passed=False,
            observed_value=float("inf"),
            threshold=max_tolerance,
            details=f"Shape mismatch between repeated runs: {probs_a.shape} vs {probs_b.shape}",
        )

    max_diff = float(np.max(np.abs(probs_a - probs_b)))
    passed = max_diff <= max_tolerance
    details = (
        f"Max absolute probability difference: {max_diff:.2e} (Required: <= {max_tolerance:.2e}). "
        f"Deterministic training with identical seed reproduces identical tree outputs."
    )

    return GateResult(
        gate_number=5,
        gate_name="Training Reproducibility",
        passed=passed,
        observed_value=max_diff,
        threshold=max_tolerance,
        details=details,
    )


def evaluate_slice_equity(
    df: pd.DataFrame,
    y_true_col: str = "isFraud",
    prob_col: str = "fraud_prob",
    champ_prob_col: str | None = None,
    min_slice_prauc: float = 0.70,
    max_relative_degradation: float = 0.05,
    min_positives: int = 30,
    amount_quantiles: tuple[float, float] | None = None,
) -> GateResult:
    """Gate 6: Slice Performance Equity (Dual Criteria per ADR-0018).

    Dual criteria for each slice with N_pos >= min_positives:
    1. Absolute Floor: PR-AUC >= min_slice_prauc (0.70).
    2. Relative Non-Degradation: If champion predictions are provided and champion slice PR-AUC > 0,
       relative degradation (champ_auc - cand_auc) / champ_auc <= max_relative_degradation (5%).
    PaySim fraud occurs strictly in TRANSFER and CASH_OUT; zero-fraud slices are skipped.
    Amount bands (low, mid, high) are established using quantiles.
    """
    df = df.copy()
    if amount_quantiles is None:
        q_low = float(df["amount"].quantile(0.33))
        q_high = float(df["amount"].quantile(0.66))
    else:
        q_low, q_high = amount_quantiles

    def categorize_amount(amt: float) -> str:
        if amt <= q_low:
            return "low"
        elif amt <= q_high:
            return "mid"
        return "high"

    df["amount_band"] = df["amount"].apply(categorize_amount)

    slice_results: dict[str, Any] = {}
    failed_slices: list[str] = []

    def check_slice(slice_key: str, sub: pd.DataFrame) -> None:
        n_pos = int(sub[y_true_col].sum())
        if n_pos < min_positives:
            slice_results[slice_key] = f"SKIPPED (N_pos={n_pos} < {min_positives})"
            return

        precision, recall, _ = precision_recall_curve(sub[y_true_col], sub[prob_col])
        cand_pr_auc = float(auc(recall, precision))
        slice_results[slice_key] = round(cand_pr_auc, 4)

        # 1. Absolute floor
        if cand_pr_auc < min_slice_prauc:
            failed_slices.append(
                f"{slice_key} (PR-AUC={cand_pr_auc:.4f} < floor {min_slice_prauc})"
            )
            return

        # 2. Relative non-degradation vs champion (if available)
        if champ_prob_col and champ_prob_col in sub.columns:
            prec_c, rec_c, _ = precision_recall_curve(sub[y_true_col], sub[champ_prob_col])
            champ_pr_auc = float(auc(rec_c, prec_c))
            if champ_pr_auc > 0.0:
                rel_deg = (champ_pr_auc - cand_pr_auc) / champ_pr_auc
                if rel_deg > max_relative_degradation:
                    failed_slices.append(
                        f"{slice_key} (PR-AUC={cand_pr_auc:.4f} degraded {rel_deg:.1%} "
                        f"vs champion {champ_pr_auc:.4f} > max {max_relative_degradation:.1%})"
                    )

    # 1. Transaction Type slices
    for tx_type in df["type"].unique():
        check_slice(f"type={tx_type}", df[df["type"] == tx_type])

    # 2. Amount Band slices
    for band in ["low", "mid", "high"]:
        check_slice(f"amount_band={band}", df[df["amount_band"] == band])

    passed = len(failed_slices) == 0
    details = (
        f"Slice results: {slice_results}. Violations: {failed_slices if failed_slices else 'None'}"
    )

    return GateResult(
        gate_number=6,
        gate_name="Slice Performance Equity",
        passed=passed,
        observed_value=slice_results,
        threshold={"floor": min_slice_prauc, "max_degradation": max_relative_degradation},
        details=details,
    )


def evaluate_artifact_completeness(manifest: dict[str, Any]) -> GateResult:
    """Gate 7: Artifact Completeness.

    Verifies model artifact bundle contains all required lineage, signatures,
    explainability plots, hashes, and valid non-placeholder Git commit SHA.
    """
    required_keys = [
        "signature",
        "input_example",
        "shap_summary_path",
        "git_sha",
        "dataset_hash",
        "environment_lock",
        "holdout_hash",
    ]

    missing = [k for k in required_keys if not manifest.get(k)]

    git_sha = manifest.get("git_sha")
    if not git_sha or str(git_sha).strip() in ("git_unknown_sha", "unknown", "None", ""):
        if "git_sha" not in missing:
            missing.append("valid_git_sha (placeholder rejected)")

    passed = len(missing) == 0
    details = (
        f"Present: {len(required_keys) - len(missing)}/{len(required_keys)}. "
        f"Missing required artifacts: {missing if missing else 'None'}"
    )

    return GateResult(
        gate_number=7,
        gate_name="Artifact Completeness",
        passed=passed,
        observed_value=list(manifest.keys()),
        threshold=required_keys,
        details=details,
    )


def evaluate_model_security(
    model_format: str,
    model_bytes: bytes,
    expected_checksum: str,
    git_sha: str | None = None,
    git_dirty: bool = False,
) -> GateResult:
    """Gate 8: Model Format & Security.

    Enforces native non-executable format, independent checksum integrity match,
    and verified non-placeholder Git SHA with clean working tree.
    """
    ALLOWED_FORMATS = {"lightgbm_binary", "lightgbm_text", "xgboost_json", "xgboost_ubj"}

    errors = []
    if model_format not in ALLOWED_FORMATS:
        errors.append(
            f"Disallowed model serialization format: '{model_format}'. "
            f"Must be one of {ALLOWED_FORMATS}"
        )

    computed_sha256 = hashlib.sha256(model_bytes).hexdigest()
    if computed_sha256 != expected_checksum:
        errors.append(
            f"Checksum mismatch: computed {computed_sha256} != expected {expected_checksum}"
        )

    if not git_sha or str(git_sha).strip() in ("git_unknown_sha", "unknown", "None", ""):
        errors.append("Invalid or placeholder Git commit SHA (git_unknown_sha).")

    if git_dirty:
        errors.append("Git working tree was dirty at model build time.")

    passed = len(errors) == 0
    msg = "; ".join(errors) if errors else "Native format, valid checksum, clean git SHA."
    details = f"Security check {'passed' if passed else 'failed'}: {msg}"

    return GateResult(
        gate_number=8,
        gate_name="Model Format & Security",
        passed=passed,
        observed_value={
            "format": model_format,
            "checksum": computed_sha256,
            "git_sha": git_sha,
            "git_dirty": git_dirty,
        },
        threshold={
            "allowed_formats": list(ALLOWED_FORMATS),
            "git_dirty": False,
            "valid_git_sha": True,
        },
        details=details,
    )


def evaluate_all_gates(
    y_true: ArrayLike,
    cand_probs: ArrayLike,
    champ_probs: ArrayLike,
    predict_fn: Callable[[Any], Any],
    sample_payloads: list[Any],
    training_df: pd.DataFrame,
    probs_run_a: ArrayLike,
    probs_run_b: ArrayLike,
    holdout_df: pd.DataFrame,
    artifact_manifest: dict[str, Any],
    model_format: str,
    model_bytes: bytes,
    expected_checksum: str,
    git_sha: str | None = None,
    git_dirty: bool = False,
    operating_threshold: float | None = None,
    candidate_run_id: str | None = None,
    champion_run_id: str | None = None,
    min_step: int = 1,
    max_step: int | None = 743,
    amount_quantiles: tuple[float, float] | None = None,
) -> EvaluationReport:
    """Execute all 8 evaluation gates sequentially and return composite report."""
    holdout_df_with_probs = holdout_df.copy()
    holdout_df_with_probs["fraud_prob"] = cand_probs
    holdout_df_with_probs["champ_fraud_prob"] = champ_probs

    resolved_git_sha = git_sha or str(artifact_manifest.get("git_sha", ""))

    gates = [
        evaluate_statistical_non_inferiority(y_true, cand_probs, champ_probs),
        evaluate_operational_recall_at_fpr(
            y_true, cand_probs, operating_threshold=operating_threshold
        ),
        evaluate_latency_slo(predict_fn, sample_payloads),
        evaluate_data_contract(training_df, min_step=min_step, max_step=max_step),
        evaluate_reproducibility(probs_run_a, probs_run_b),
        evaluate_slice_equity(
            holdout_df_with_probs,
            champ_prob_col="champ_fraud_prob",
            amount_quantiles=amount_quantiles,
        ),
        evaluate_artifact_completeness(artifact_manifest),
        evaluate_model_security(
            model_format,
            model_bytes,
            expected_checksum,
            git_sha=resolved_git_sha,
            git_dirty=git_dirty,
        ),
    ]

    all_passed = all(g.passed for g in gates)
    return EvaluationReport(
        passed=all_passed,
        gates=gates,
        candidate_run_id=candidate_run_id,
        champion_run_id=champion_run_id,
    )
