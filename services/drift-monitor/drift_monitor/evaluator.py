"""Evidently-based drift, data quality, and rolling model quality evaluator."""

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
from sklearn.metrics import average_precision_score


@dataclass
class DriftEvaluationResult:
    """Structured outcome of a single drift & quality evaluation window."""

    timestamp: str
    sample_count: int
    drift_share: float
    drifted_columns_count: int
    feature_scores: dict[str, float]
    prediction_drift_score: float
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
) -> DriftEvaluationResult:
    """Run Evidently DataDriftPreset + quality/PR-AUC checks on a window."""
    tracker = hysteresis or HysteresisTracker()
    cols = [c for c in feature_columns if c in reference_df.columns and c in current_df.columns]
    ref_sub = reference_df[cols].copy()
    cur_sub = current_df[cols].copy()

    snap = Report([DataDriftPreset(drift_share=drift_share_threshold)]).run(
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
            col_name = m_name.split("column=", 1)[-1].rstrip(")") if "column=" in m_name else m_name
            feature_scores[col_name] = float(val)

    # Prediction score drift (mean shift normalized, or ValueDrift if fraud_probability present)
    pred_drift = 0.0
    if "fraud_probability" in reference_df.columns and "fraud_probability" in current_df.columns:
        ref_mean = float(reference_df["fraud_probability"].mean())
        cur_mean = float(current_df["fraud_probability"].mean())
        pred_drift = abs(cur_mean - ref_mean)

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

    window_drifted = drift_share >= drift_share_threshold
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
