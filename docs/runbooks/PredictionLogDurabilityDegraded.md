# Runbook: PredictionLogDurabilityDegraded

**Alert:** `PredictionLogDurabilityDegraded`
**Severity:** Warning
**SLO:** Prediction Log Durability ≥ 99.9% (≤ 0.1% dropped prediction logs over 5m)

---

## What this alert means

The inference API writes prediction records asynchronously to PostgreSQL via a bounded in-memory queue (`SENTINEL_QUEUE_MAX_SIZE`, default 5000) to avoid blocking the `/v1/predict` request path. When the queue fills faster than the batch writer can flush to PostgreSQL, new log records are dropped and `sentinel_predictions_logging_dropped_total` increments.

This alert fires when:
```promql
(
  rate(sentinel_predictions_logging_dropped_total[5m])
  / rate(sentinel_predictions_total[5m])
) > 0.001
```
for **5 minutes**.

---

## Diagnosis

1. **Check dropped-log rate and queue depth in Prometheus**:
   ```promql
   sentinel_prediction_log_queue_depth
   rate(sentinel_predictions_logging_dropped_total[5m])
   ```
2. **Inspect `inference-api` logs for PostgreSQL write errors or timeouts**:
   ```bash
   kubectl logs -n sentinel-serving -l app.kubernetes.io/name=inference-api --tail=100 | grep -i -E "queue|postgres|drop|flush"
   ```
3. **Check PostgreSQL health and connectivity in `sentinel-data`**:
   ```bash
   kubectl get pods -n sentinel-data -l app.kubernetes.io/name=postgres
   kubectl logs -n sentinel-data -l app.kubernetes.io/name=postgres --tail=50
   ```
4. **Verify NetworkPolicy allows `sentinel-serving` -> `sentinel-data:5432`**:
   ```bash
   make test-netpol
   ```

---

## Mitigation & Resolution

1. **PostgreSQL down or slow**:
   - Check PostgreSQL resource limits, disk space (`/data/postgres`), and active locks/connections.
   - Restart or recover PostgreSQL if crashed; the inference API async writer will automatically reconnect and resume flushing.
2. **Sustained traffic spike exceeding flush throughput**:
   - Increase `SENTINEL_QUEUE_BATCH_SIZE` (default `100`) or `SENTINEL_QUEUE_MAX_SIZE` (default `5000`), or scale `inference-api` replicas horizontally via GitOps.
3. **Downstream impact**:
   - While `PredictionLogDurabilityDegraded` is firing, `/v1/predict` continues serving predictions without latency impact, but drift monitoring and delayed-label evaluation in `sentinel-data` will have incomplete prediction coverage for the affected window.
