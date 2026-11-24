# Sentinel Alert Logger

The Sentinel Alert Logger is an authenticated webhook receiver service for Prometheus Alertmanager notifications.

## Architecture & Responsibilities

1. **Authentication**: Enforces Bearer token authentication on all inbound webhook requests (`Authorization: Bearer <token>`).
2. **Schema Validation**: Validates the official Alertmanager v4 JSON webhook schema (`AlertmanagerWebhookPayload`).
3. **Structured Observability**:
   - Emits structured single-line JSON logs for every alert instance with `alertname`, `status`, `severity`, `summary`, `description`, `runbook`, and timestamps.
   - Exposes Prometheus metrics on `/metrics`:
     - `sentinel_alerts_received_total{alertname, status, severity}`
     - `sentinel_alertmanager_webhooks_total{status_code}`
4. **Audit Trail**: Maintains an in-memory ring-buffer history of recent alerts accessible via `GET /v1/alerts/history`.
5. **Security**: Multi-stage Docker container running as an unprivileged user (UID `10001`) with no package management or build tools in the runtime image.
