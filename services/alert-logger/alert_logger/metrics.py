"""Prometheus metrics instrumentation for alert-logger service."""

from prometheus_client import Counter

ALERTS_RECEIVED_TOTAL = Counter(
    "sentinel_alerts_received_total",
    "Total alert instances received via Alertmanager webhook",
    ["alertname", "status", "severity"],
)

WEBHOOK_REQUESTS_TOTAL = Counter(
    "sentinel_alertmanager_webhooks_total",
    "Total Alertmanager webhook calls processed by status code",
    ["status_code"],
)
