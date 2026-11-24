"""Prometheus metrics instrumentation for Sentinel Inference API.

Exposes request counts, latency histograms, prediction score distributions,
feature validity anomalies (null / out-of-range), and queue depth.
"""

from prometheus_client import Counter, Gauge, Histogram

# Middleware HTTP Metrics (SLO Foundation)
HTTP_REQUESTS_TOTAL = Counter(
    "sentinel_http_requests_total",
    "Total HTTP requests received by method, route, and status code",
    ["method", "route", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "sentinel_request_duration_seconds",
    "End-to-end HTTP request processing duration in seconds",
    ["method", "route", "status_code"],
    buckets=(0.005, 0.010, 0.025, 0.050, 0.100, 0.250, 0.500, 1.0, 2.5, 5.0),
)

# Inferences & Latency
PREDICTIONS_TOTAL = Counter(
    "sentinel_predictions_total",
    "Total predictions scored by route, version, and decision",
    ["model_version", "decision", "status"],
)

PREDICTION_LATENCY_SECONDS = Histogram(
    "sentinel_prediction_latency_seconds",
    "End-to-end inference execution duration in seconds",
    ["model_version"],
    buckets=(0.001, 0.002, 0.005, 0.010, 0.025, 0.050, 0.100, 0.250, 0.500, 1.0),
)

PREDICTION_SCORE_DISTRIBUTION = Histogram(
    "sentinel_prediction_score",
    "Distribution of scored fraud probabilities",
    ["model_version"],
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)

# Feature Quality & Bounds
FEATURE_NULL_COUNT = Counter(
    "sentinel_feature_null_count_total",
    "Count of detected null or NaN values in feature inputs",
    ["feature_name"],
)

FEATURE_OUT_OF_RANGE = Counter(
    "sentinel_feature_out_of_range_total",
    "Count of feature inputs violating expected bounds",
    ["feature_name", "bound"],
)

# Async Prediction Store Logging
QUEUE_DEPTH = Gauge(
    "sentinel_prediction_queue_depth",
    "Current number of prediction log records waiting in async in-memory queue",
)

PREDICTIONS_LOGGING_DROPPED_TOTAL = Counter(
    "sentinel_predictions_logging_dropped_total",
    "Total prediction logs dropped due to queue saturation (drop-and-count backpressure)",
)

PREDICTIONS_LOGGED_TOTAL = Counter(
    "sentinel_predictions_logged_total",
    "Total prediction logs successfully written to PostgreSQL",
)

# Model Lifecycle & Health
MODEL_LOAD_STATUS = Gauge(
    "sentinel_model_load_status",
    "Model readiness status (1 for healthy and loaded, 0 for degraded/unloaded)",
    ["model_alias"],
)

MODEL_RELOADS_TOTAL = Counter(
    "sentinel_model_reloads_total",
    "Total model reload attempts by status outcome",
    ["status"],
)

# Initialize feature quality series so Prometheus scrape shows them at 0 before first increment
for feat_name in (
    "amount",
    "oldbalanceOrg",
    "oldbalanceDest",
    "amount_to_oldbalance_orig_ratio",
    "hour_of_day",
):
    FEATURE_NULL_COUNT.labels(feature_name=feat_name)
    FEATURE_OUT_OF_RANGE.labels(feature_name=feat_name, bound="upper")
    FEATURE_OUT_OF_RANGE.labels(feature_name=feat_name, bound="lower")
