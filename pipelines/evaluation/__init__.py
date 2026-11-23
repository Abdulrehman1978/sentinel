"""Automated model evaluation and progressive delivery gates."""

from pipelines.evaluation.gates import (
    EvaluationReport,
    GateResult,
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

__all__ = [
    "GateResult",
    "EvaluationReport",
    "evaluate_statistical_non_inferiority",
    "evaluate_operational_recall_at_fpr",
    "evaluate_latency_slo",
    "evaluate_data_contract",
    "evaluate_reproducibility",
    "evaluate_slice_equity",
    "evaluate_artifact_completeness",
    "evaluate_model_security",
    "evaluate_all_gates",
]
