"""Evidently-based drift, data quality, and rolling model quality evaluator.

Statistical methods are fixed explicitly (ADR-0024) rather than left to Evidently's
sample-size-dependent defaults:

* Input features: Population Stability Index (PSI) per column, drifted when
  PSI >= ``psi_threshold`` (default 0.2, the conventional "significant shift" level).
* Prediction scores: two-sample Kolmogorov-Smirnov test on ``fraud_probability``,
  drifted when the p-value < ``ks_p_value_threshold`` (default 0.01) AND the KS
  statistic >= ``ks_statistic_threshold`` (default 0.1). The effect-size gate stops
  large windows from flagging statistically significant but negligible shifts.
"""

import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import boto3
import pandas as pd
from botocore.client import Config
from evidently import Report
from evidently.presets import DataDriftPreset
from scipy.stats import ks_2samp
from sklearn.metrics import average_precision_score

DEFAULT_PSI_THRESHOLD = 0.2
DEFAULT_KS_P_VALUE_THRESHOLD = 0.01
DEFAULT_KS_STATISTIC_THRESHOLD = 0.1


@dataclass(frozen=True)
class KSResult:
    """Two-sample KS outcome for the prediction score distribution."""

    statistic: float
    p_value: float
    drifted: bool


def ks_prediction_drift(
    reference_scores: "pd.Series[float]",
    current_scores: "pd.Series[float]",
    p_value_threshold: float = DEFAULT_KS_P_VALUE_THRESHOLD,
    statistic_threshold: float = DEFAULT_KS_STATISTIC_THRESHOLD,
) -> KSResult | None:
    """Return KS drift on score distributions, or None when either side is empty."""
    ref = reference_scores.dropna().astype(float)
    cur = current_scores.dropna().astype(float)
    if len(ref) == 0 or len(cur) == 0:
        return None
    ks = ks_2samp(ref, cur)
    statistic = float(ks.statistic)
    p_value = float(ks.pvalue)
    return KSResult(
        statistic=statistic,
        p_value=p_value,
        drifted=p_value < p_value_threshold and statistic >= statistic_threshold,
    )


@dataclass
class DriftEvaluationResult:
    """Structured outcome of a single drift & quality evaluation window."""

    timestamp: str
    sample_count: int
    drift_share: float
    drifted_columns_count: int
    feature_scores: dict[str, float]
    prediction_drift_score: float
    prediction_ks_p_value: float | None
    prediction_drifted: bool
    feature_drifted: bool
    null_rate: float
    rolling_pr_auc: float | None
    label_coverage: float
    window_drifted: bool
    alert_active: bool
    consecutive_drifted_windows: int
    report_s3_uri: str = ""
    details: dict[str, Any] = field(default_factory=dict)


class HysteresisTracker:
    """Prevents alert flapping by requiring N consecutive drifted windows to fire."""

    def __init__(self, required_windows: int = 3, clear_windows: int = 2) -> None:
        self.required_windows = required_windows
        self.clear_windows = clear_windows
        self.consecutive_drifted = 0
        self.consecutive_clean = 0
        self.alert_active = False

    def update(self, window_drifted: bool) -> bool:
        if window_drifted:
            self.consecutive_drifted += 1
            self.consecutive_clean = 0
            if self.consecutive_drifted >= self.required_windows:
                self.alert_active = True
        else:
            self.consecutive_clean += 1
            self.consecutive_drifted = 0
            if self.consecutive_clean >= self.clear_windows:
                self.alert_active = False
        return self.alert_active


def evaluate_window(
    reference_df: pd.DataFrame,
    current_df: pd.DataFrame,
    feature_columns: list[str],
    drift_share_threshold: float = 0.3,
    hysteresis: HysteresisTracker | None = None,
    s3_client: Any = None,
    drift_bucket: str = "sentinel-drift",
    psi_threshold: float = DEFAULT_PSI_THRESHOLD,
    ks_p_value_threshold: float = DEFAULT_KS_P_VALUE_THRESHOLD,
    ks_statistic_threshold: float = DEFAULT_KS_STATISTIC_THRESHOLD,
) -> DriftEvaluationResult:
    """Run PSI feature drift, KS prediction drift and quality/PR-AUC checks on a window.

    A window counts as drifted when the share of PSI-drifted features reaches
    ``drift_share_threshold`` OR the KS test rejects the score distribution.
    """
    tracker = hysteresis or HysteresisTracker()
    cols = [c for c in feature_columns if c in reference_df.columns and c in current_df.columns]
    ref_sub = reference_df[cols].copy()
    cur_sub = current_df[cols].copy()

    preset = DataDriftPreset(
        drift_share=drift_share_threshold,
        method="psi",
        threshold=psi_threshold,
    )
    snap = Report([preset]).run(
        current_data=cur_sub,
        reference_data=ref_sub,
    )
    report_dict = snap.dict()

    drift_share = 0.0
    drifted_count = 0
    feature_scores: dict[str, float] = {}
    for metric in report_dict.get("metrics", []):
        m_name = str(metric.get("metric_name", ""))
        val = metric.get("value")
        if m_name.startswith("DriftedColumnsCount") and isinstance(val, dict):
            drift_share = float(val.get("share", 0.0))
            drifted_count = int(val.get("count", 0))
        elif m_name.startswith("ValueDrift") and isinstance(val, (int, float)):
            # e.g. "ValueDrift(column=amount,method=psi,threshold=0.2)" -> "amount"
            col_name = (
                m_name.split("column=", 1)[1].split(",", 1)[0].rstrip(")")
                if "column=" in m_name
                else m_name
            )
            feature_scores[col_name] = float(val)

    # Prediction score drift: two-sample KS test on the fraud_probability distribution.
    pred_drift = 0.0
    pred_p_value: float | None = None
    prediction_drifted = False
    if "fraud_probability" in reference_df.columns and "fraud_probability" in current_df.columns:
        ks = ks_prediction_drift(
            reference_df["fraud_probability"],
            current_df["fraud_probability"],
            p_value_threshold=ks_p_value_threshold,
            statistic_threshold=ks_statistic_threshold,
        )
        if ks is not None:
            pred_drift = ks.statistic
            pred_p_value = ks.p_value
            prediction_drifted = ks.drifted

    null_rate = float(cur_sub.isna().mean().mean()) if len(cur_sub) > 0 else 0.0

    # Rolling PR-AUC when delayed labels exist
    rolling_pr_auc: float | None = None
    label_coverage = 0.0
    if (
        "actual_label" in current_df.columns
        and "fraud_probability" in current_df.columns
        and len(current_df) > 0
    ):
        labeled = current_df.dropna(subset=["actual_label"])
        label_coverage = float(len(labeled) / len(current_df))
        if len(labeled) >= 10 and labeled["actual_label"].nunique() >= 2:
            rolling_pr_auc = float(
                average_precision_score(
                    labeled["actual_label"].astype(int),
                    labeled["fraud_probability"].astype(float),
                )
            )

    feature_drifted = drift_share >= drift_share_threshold
    window_drifted = feature_drifted or prediction_drifted
    alert_active = tracker.update(window_drifted)

    now_str = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    report_uri = ""
    if s3_client is not None:
        with tempfile.TemporaryDirectory() as tmpdir:
            html_path = Path(tmpdir) / "drift_report.html"
            json_path = Path(tmpdir) / "drift_report.json"
            snap.save_html(str(html_path))
            json_path.write_text(snap.json(), encoding="utf-8")
            html_key = f"reports/{now_str}/drift_report.html"
            json_key = f"reports/{now_str}/drift_report.json"
            s3_client.upload_file(str(html_path), drift_bucket, html_key)
            s3_client.upload_file(str(json_path), drift_bucket, json_key)
            report_uri = f"s3://{drift_bucket}/{html_key}"

    return DriftEvaluationResult(
        timestamp=datetime.now(UTC).isoformat(),
        sample_count=len(current_df),
        drift_share=drift_share,
        drifted_columns_count=drifted_count,
        feature_scores=feature_scores,
        prediction_drift_score=pred_drift,
        prediction_ks_p_value=pred_p_value,
        prediction_drifted=prediction_drifted,
        feature_drifted=feature_drifted,
        null_rate=null_rate,
        rolling_pr_auc=rolling_pr_auc,
        label_coverage=label_coverage,
        window_drifted=window_drifted,
        alert_active=alert_active,
        consecutive_drifted_windows=tracker.consecutive_drifted,
        report_s3_uri=report_uri,
        details={"metrics_count": len(report_dict.get("metrics", []))},
    )


def build_s3_client(endpoint_url: str, access_key: str, secret_key: str) -> Any:
    """Build boto3 S3 client for MinIO."""
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(signature_version="s3v4"),
        region_name="us-east-1",
    )
