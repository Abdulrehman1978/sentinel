# Sentinel SLOs — Service Level Objectives

> **Source of truth for SLO definitions, error budgets, and burn-rate arithmetic.**
> All alert expressions, Grafana dashboards, and runbooks reference this document.
> Review and update when traffic patterns, business requirements, or infrastructure change.

---

## 1. SLO Window and Error Budget Policy

**Window:** 7-day rolling window (chosen over 30-day; see [ADR-0021](adr/0021-slo-definitions-and-burn-rates.md)).

| SLI | Target | Error Budget | Budget Duration |
|---|---|---|---|
| Availability | 99.9% | 0.1% of requests | 10.08 min at 10 RPS = 604.8 s = ~6,048 failed req |
| Latency P95 < 100 ms | 95% < 100 ms | 5% of requests slow | — |
| Latency P99 < 250 ms | 99% < 250 ms | 1% of requests slow | — |
| Prediction-log durability | ≥ 99.9% logged | < 0.1% dropped | Measurable via `sentinel_predictions_logging_dropped_total` |
| Model freshness | ≥ 95% requests on model < 7 days old | — | **Pending Phase 7 (drift monitor)** |
| Retrain pipeline success | ≥ 95% DAG runs succeed | — | **Pending Phase 7** |

**Error-budget policy:** When the 7-day availability budget is > 50% consumed:
- Freeze non-critical production deploys
- Mandatory incident review before next deploy
- SRE on-call escalation if fully exhausted

---

## 2. Availability SLI

**Definition (Phase 6):** Fraction of HTTP requests that complete with status code < 500,
measured at the **middleware level** via `sentinel_http_requests_total{status_code!~"5.."}`.

> [!IMPORTANT]
> `sentinel_predictions_total{status="error"}` counts only in-handler scoring failures.
> Middleware-originated 504 (timeout) and 429 (rate limit) responses are **not** captured by it.
> The correct SLI counter is `sentinel_http_requests_total` with a `status_code` label.
> This counter must be implemented in PR E before SLI alerts go live.

**PromQL (error ratio over window):**
```promql
# Error ratio over 1-hour window (fast burn)
(
  sum(rate(sentinel_http_requests_total{status_code=~"5.."}[1h]))
  /
  sum(rate(sentinel_http_requests_total[1h]))
)

# Error ratio over 6-hour window (slow burn)
(
  sum(rate(sentinel_http_requests_total{status_code=~"5.."}[6h]))
  /
  sum(rate(sentinel_http_requests_total[6h]))
)
```

**Burn rates and budget consumption at 10 RPS:**

| Alert | Burn Rate | Window | Budget Consumed | Approx Requests | Short-Window AND | Threshold |
|---|---|---|---|---|---|---|
| Fast burn | 3.36× | 1 h | 2% (~12 s) | ~121 failed req | 5 min | `> 0.00336` |
| Slow burn | 1.40× | 6 h | 5% (~30 s) | ~302 failed req | 30 min | `> 0.00140` |

> [!NOTE]
> At 10 RPS: 1 hour = 36,000 requests. 2% budget = 604.8 s × 0.336 / 3600 × 36,000 ≈ 121 failed requests.
> At 10 RPS: 6 hours = 216,000 requests. 5% budget = 0.14% × 216,000 = 302 failed requests (NOT ~1,080).

**Alert expression (multi-window, to prevent flapping):**
```yaml
# Fast burn — fires when budget is consumed at 3.36× over 1h AND confirmed in 5m
- alert: InferenceAvailabilityBurnRateFast
  expr: |
    (
      sum(rate(sentinel_http_requests_total{status_code=~"5.."}[1h]))
      / sum(rate(sentinel_http_requests_total[1h]))
    ) > 0.00336
    and
    (
      sum(rate(sentinel_http_requests_total{status_code=~"5.."}[5m]))
      / sum(rate(sentinel_http_requests_total[5m]))
    ) > 0.00336
  for: 0m
  labels:
    severity: critical
  annotations:
    summary: "Inference availability fast burn (3.36× budget)"
    runbook: "https://github.com/Abdulrehman1978/sentinel/blob/main/docs/runbooks/InferenceAvailabilityBurnRateFast.md"

# Slow burn — fires when budget is consumed at 1.40× over 6h AND confirmed in 30m
- alert: InferenceAvailabilityBurnRateSlow
  expr: |
    (
      sum(rate(sentinel_http_requests_total{status_code=~"5.."}[6h]))
      / sum(rate(sentinel_http_requests_total[6h]))
    ) > 0.00140
    and
    (
      sum(rate(sentinel_http_requests_total{status_code=~"5.."}[30m]))
      / sum(rate(sentinel_http_requests_total[30m]))
    ) > 0.00140
  for: 0m
  labels:
    severity: warning
  annotations:
    summary: "Inference availability slow burn (1.40× budget)"
    runbook: "https://github.com/Abdulrehman1978/sentinel/blob/main/docs/runbooks/InferenceAvailabilityBurnRateSlow.md"
```

---

## 3. Latency SLI

**Definition:** Fraction of requests with response duration < 100 ms (P95 target),
measured as a **bucket ratio** using histogram buckets at `le="0.1"` and `le="0.25"`.

> [!IMPORTANT]
> Do NOT use `histogram_quantile` for SLO alerts — it is expensive, inaccurate under low cardinality,
> and cannot be used in multi-window expressions without double computation.
> Use bucket ratios: `rate(histogram_bucket{le="0.1"}[W]) / rate(histogram_count[W])`.

**Histogram metric:** `sentinel_request_duration_seconds_bucket` with labels `{route="/v1/predict"}`.
Buckets at `le="0.025"`, `le="0.05"`, `le="0.1"`, `le="0.25"` are required.

**PromQL (slow fraction — requests NOT below threshold):**
```promql
# Fraction of /v1/predict requests slower than 100ms (P95 latency SLI)
1 - (
  sum(rate(sentinel_request_duration_seconds_bucket{route="/v1/predict",le="0.1"}[W]))
  / sum(rate(sentinel_request_duration_seconds_count{route="/v1/predict"}[W]))
)
```

**Burn rates and budget consumption:**

| Alert | Burn Rate | Window | P95 Slow Fraction | Short-Window AND | Threshold |
|---|---|---|---|---|---|
| Fast burn | — | 1 h | > 16.8% | 5 min | `> 0.168` |
| Slow burn | — | 6 h | > 7.0% | 30 min | `> 0.070` |

**Alert expression:**
```yaml
# Latency fast burn — >16.8% requests > 100ms in 1h, confirmed in 5m
- alert: InferenceLatencyP95BurnRateFast
  expr: |
    (1 - (
      sum(rate(sentinel_request_duration_seconds_bucket{route="/v1/predict",le="0.1"}[1h]))
      / sum(rate(sentinel_request_duration_seconds_count{route="/v1/predict"}[1h]))
    )) > 0.168
    and
    (1 - (
      sum(rate(sentinel_request_duration_seconds_bucket{route="/v1/predict",le="0.1"}[5m]))
      / sum(rate(sentinel_request_duration_seconds_count{route="/v1/predict"}[5m]))
    )) > 0.168
  for: 0m
  labels:
    severity: critical
  annotations:
    summary: "Inference latency P95 fast burn (>16.8% requests > 100ms)"
    runbook: "https://github.com/Abdulrehman1978/sentinel/blob/main/docs/runbooks/InferenceLatencyP95BurnRateFast.md"

# Latency slow burn — >7.0% requests > 100ms in 6h, confirmed in 30m
- alert: InferenceLatencyP95BurnRateSlow
  expr: |
    (1 - (
      sum(rate(sentinel_request_duration_seconds_bucket{route="/v1/predict",le="0.1"}[6h]))
      / sum(rate(sentinel_request_duration_seconds_count{route="/v1/predict"}[6h]))
    )) > 0.070
    and
    (1 - (
      sum(rate(sentinel_request_duration_seconds_bucket{route="/v1/predict",le="0.1"}[30m]))
      / sum(rate(sentinel_request_duration_seconds_count{route="/v1/predict"}[30m]))
    )) > 0.070
  for: 0m
  labels:
    severity: warning
  annotations:
    summary: "Inference latency P95 slow burn (>7.0% requests > 100ms)"
    runbook: "https://github.com/Abdulrehman1978/sentinel/blob/main/docs/runbooks/InferenceLatencyP95BurnRateSlow.md"
```

**Fault calibration hypothesis (to be empirically calibrated post-deploy):**
The CPU-throttle numbers (30–40m CPU limit under 30–50 RPS load) are working hypotheses based on baseline single-threaded inference runtime (~2–4 ms CPU time per transaction). At 10 RPS, a 50m CPU limit is hypothesized to add only ~20–30 ms of scheduling delay, which would fail to breach the 100 ms threshold. A 30–40m limit under 30–50 RPS is hypothesized to induce sufficient CPU contention to push > 16.8% of requests past 100 ms. These figures must be calibrated and confirmed with measured raw data during the Phase 6 test execution and recorded in the runbook.

---

## 4. Prediction-Log Durability SLI

**Definition:** Fraction of predictions successfully persisted to Postgres
(`1 - dropped_count / total_count`).

**PromQL:**
```promql
# Durability error rate (Phase 6 — measurable)
rate(sentinel_predictions_logging_dropped_total[5m])
/ rate(sentinel_predictions_total[5m])
```

**Target:** < 0.1% dropped over any 5-minute window.

**Alert:**
```yaml
- alert: PredictionLogDurabilityDegraded
  expr: |
    (
      rate(sentinel_predictions_logging_dropped_total[5m])
      / rate(sentinel_predictions_total[5m])
    ) > 0.001
  for: 5m
  labels:
    severity: warning
```

---

## 5. Model Freshness SLI (Pending Phase 7)

**Definition:** Fraction of requests scored by a model trained within the last 7 days.
Requires `sentinel_model_training_timestamp_seconds` gauge from the drift monitor.

**Status:** ⏳ Pending Phase 7 (drift monitor deployment). Metric does not exist yet.

---

## 6. Retrain Pipeline Success SLI (Pending Phase 7)

**Definition:** Fraction of Airflow retrain DAG runs that complete successfully.
Requires StatsD-exported Airflow metrics.

**Status:** ⏳ Pending Phase 7. Metric does not exist yet.

---

## 7. Fault Injection Overlay Procedures

To verify alerts without ad-hoc cluster edits, Sentinel maintains declarative fault overlays under `infra/k8s/overlays/`:
- `infra/k8s/overlays/fault-availability`: Injects 504 Gateway Timeouts by lowering `SENTINEL_REQUEST_TIMEOUT_SECONDS` to `0.001` (1 ms).
- `infra/k8s/overlays/fault-latency`: Injects CPU throttling by capping container CPU limits to `35m` (hypothesis).

> [!WARNING]
> Direct `kubectl apply -k` against a live cluster conflicts with Argo CD's automated reconciliation (`selfHeal: true`), which detects manual drift and immediately reverts changes to match the Git state within seconds. Use one of two supported execution procedures:

### Procedure A: Pure GitOps (Recommended for CI / Scheduled Tests)
1. Commit a temporary branch updating `infra/argocd/applications/sentinel-serving.yaml` to point `path: infra/k8s/overlays/fault-availability` (or `fault-latency`).
2. Argo CD automatically synchronizes and rolls out the fault overlay.
3. Observe alert firing in Alertmanager and Grafana.
4. Revert the commit back to `path: infra/k8s/overlays/dev` and push to restore healthy state via GitOps.

### Procedure B: Controlled Breakglass (Manual Operator Testing with selfHeal Pause)
When testing interactively without pushing temporary commits to Git:

```bash
# 1. Pause Argo CD selfHeal on the serving application
kubectl patch app sentinel-serving -n argocd --type merge -p '{"spec":{"syncPolicy":{"automated":{"selfHeal":false}}}}'

# 2. Apply the fault overlay
kubectl apply -k infra/k8s/overlays/fault-availability   # or fault-latency
kubectl rollout status deployment/inference-api -n sentinel-serving

# 3. Verify alert fires in Alertmanager
curl -s http://localhost:9093/api/v2/alerts | jq '.[].labels.alertname'

# 4. Revert to standard dev configuration
kubectl apply -k infra/k8s/overlays/dev
kubectl rollout status deployment/inference-api -n sentinel-serving

# 5. Re-enable Argo CD selfHeal and trigger immediate reconciliation
kubectl patch app sentinel-serving -n argocd --type merge -p '{"spec":{"syncPolicy":{"automated":{"selfHeal":true}}}}'
kubectl annotate app sentinel-serving -n argocd argocd.argoproj.io/refresh=hard --overwrite
```

---

## 8. Error-Budget Policy

In accordance with AGENTS.md §11.2 and Google SRE principles, the error budget is an agreed-upon mechanism balancing release velocity against system reliability.

### Budget Depletion States & Consequences

| Budget Consumed (7d) | Operational State | Permitted Actions | Restrictions & Enforced Actions |
|---|---|---|---|
| **0% – 75%** | **Green (Normal)** | Normal feature releases, model retraining, pipeline updates | Standard automated CI/CD and canary testing |
| **75% – 99%** | **Yellow (Warning)** | Critical bugfixes, reliability patches, model retrains with proven parity | Non-urgent feature PRs require peer review sign-off; investigate slow-burn alerts |
| **≥ 100%** | **Red (Exhausted)** | **Emergency reliability and security fixes only** | **Release Freeze**: All non-critical deployments blocked. Argo CD auto-sync halted for new features. Retrain DAG deployments blocked until budget recovers. Mandatory postmortem within 48h. |

### Governance Rules on Budget Exhaustion
1. **Deployment Freeze**: When the 7-day error budget is 100% depleted (availability drops below 99.9% or >5% of requests exceed 100ms over 7 days), all standard application releases are paused.
2. **Team Effort Reallocation**: 100% of engineering bandwidth pivots to reliability tasks: root-cause remediation, performance optimization, queue backpressure tuning, or test gap closure.
3. **Emergency Override Protocol**: A frozen deployment can only be bypassed if it directly fixes an active production outage or addresses an actively exploited CVE, requiring written approval from the Platform Lead documented in `docs/postmortems/`.
4. **Budget Recovery**: The budget naturally resets as the rolling 7-day evaluation window moves forward past the incident window. Releases resume once the rolling budget consumption drops below 80%.

---

## 9. SLO Arithmetic Reference

All numbers assume steady **10 RPS** (baseline for local dev/demo):

```
7-day window        = 7 × 24 × 60 × 60   = 604,800 seconds
7-day requests      = 10 × 604,800         = 6,048,000 requests

Availability budget (0.1%)  = 604.8 seconds = 6,048 failed requests

Fast burn (3.36×/1h):
  Budget consumed/hour       = 3.36 × 0.1% × 3600  = 12.1 seconds ≈ 121 failed req
  Error rate threshold        = 3.36 × 0.1%          = 0.336%

Slow burn (1.40×/6h):
  Budget consumed/6h         = 1.40 × 0.1% × 21600 = 30.2 seconds ≈ 302 failed req
  Error rate threshold        = 1.40 × 0.1%          = 0.14%

Latency budget (5% slow):
  Fast (1h): > 16.8% requests slow (3.36 × 5%)
  Slow (6h): > 7.0% requests slow  (1.40 × 5%)
```

> [!WARNING]
> The slow-burn availability budget is ~302 failed requests at 10 RPS (0.14% × 216,000).
> An earlier draft incorrectly stated ~1,080. This was corrected on 2026-11-24.
