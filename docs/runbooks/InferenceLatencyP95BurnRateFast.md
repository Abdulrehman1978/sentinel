# Runbook: InferenceLatencyP95BurnRateFast

**Alert:** `InferenceLatencyP95BurnRateFast`
**Severity:** Critical
**SLO:** Latency — 95% of requests complete in < 100 ms / 7-day rolling window
**Trigger:** > 16.8% of requests exceed 100 ms in 1 hour (AND confirmed in 5 min)

---

## What this alert means

More than 16.8% of `POST /v1/predict` requests are taking longer than 100 ms,
computed as a bucket ratio over a 1-hour window and confirmed in a 5-minute window:

```promql
(1 - (
  sum(rate(sentinel_request_duration_seconds_bucket{route="/v1/predict",le="0.1"}[1h]))
  / sum(rate(sentinel_request_duration_seconds_count{route="/v1/predict"}[1h]))
)) > 0.168
AND
(1 - (
  sum(rate(sentinel_request_duration_seconds_bucket{route="/v1/predict",le="0.1"}[5m]))
  / sum(rate(sentinel_request_duration_seconds_count{route="/v1/predict"}[5m]))
)) > 0.168
```

16.8% = 3.36 × the latency budget rate (5% of requests slow).

---

## Fault test calibration hypothesis & procedure

> [!IMPORTANT]
> The CPU-throttle fault test is used to deliberately fire this alert during Phase 6 acceptance.
> The initial parameters (30–40m CPU limit under 30–50 RPS load) are **pre-deployment hypotheses**:
> at 10 RPS, a 50m CPU limit is hypothesized to add only 20–30 ms of latency, which fails to breach
> the 100 ms threshold.
>
> **Calibrated values (to be measured and recorded post-deploy):**
> - Hypothesis CPU limit: `30–40m` (Calibrated: `___m`)
> - Hypothesis Load RPS: `30–50 RPS` (Calibrated: `___`)
> - Measured slow fraction at threshold: `___%`
>
> Update this runbook with the calibrated values during the Phase 6 acceptance test.

> [!WARNING]
> Direct `kubectl apply` conflicts with Argo CD `selfHeal: true`. When testing manually, pause selfHeal first:

```bash
# 1. Pause Argo CD selfHeal
kubectl patch app sentinel-serving -n argocd --type merge -p '{"spec":{"syncPolicy":{"automated":{"selfHeal":false}}}}'

# 2. Apply CPU-throttle fault overlay
kubectl apply -k infra/k8s/overlays/fault-latency
kubectl rollout status deployment/inference-api -n sentinel-serving

# 3. Verify alert fires in Alertmanager
curl -s http://localhost:9093/api/v2/alerts | jq '.[].labels.alertname'

# 4. Revert to standard dev configuration
kubectl apply -k infra/k8s/overlays/dev
kubectl rollout status deployment/inference-api -n sentinel-serving

# 5. Re-enable Argo CD selfHeal and trigger immediate sync
kubectl patch app sentinel-serving -n argocd --type merge -p '{"spec":{"syncPolicy":{"automated":{"selfHeal":true}}}}'
kubectl annotate app sentinel-serving -n argocd argocd.argoproj.io/refresh=hard --overwrite
```

---

## Diagnosis

1. **Check current latency distribution:**
   ```promql
   # Fraction of requests in each bucket
   sum(rate(sentinel_request_duration_seconds_bucket{route="/v1/predict"}[5m]))
   by (le)
   / scalar(sum(rate(sentinel_request_duration_seconds_count{route="/v1/predict"}[5m])))
   ```

2. **Check CPU throttling:**
   ```bash
   kubectl top pods -n sentinel-serving
   # Look for high CPU usage relative to limit
   kubectl describe pod -n sentinel-serving <pod> | grep -A5 "Limits\|Requests"
   ```

3. **Check model inference latency metric:**
   ```promql
   histogram_quantile(0.95, rate(sentinel_predictions_latency_seconds_bucket[5m]))
   ```
   If in-pod model inference P95 is high → model is too large for current CPU
   If in-pod model inference is fast but API P95 is slow → check Postgres logging latency

4. **Check logging queue depth:**
   ```promql
   sentinel_predictions_logging_queue_depth
   ```
   A saturated queue may cause backpressure if the async writer is blocking.

---

## Mitigation

| Cause | Mitigation |
|---|---|
| CPU throttle fault active | Revert fault overlay |
| CPU under-provisioned for load | Increase CPU limit; scale replicas |
| Postgres logging slow | Check DB index health; verify async queue is non-blocking |
| Model too large for CPU | Pin to lighter model; check if challenger was recently promoted |
| Feature computation slow | Profile `pipelines.features` on a hot input; check for join/agg bottlenecks |

---

## References

- [ADR-0021](../adr/0021-slo-definitions-and-burn-rates.md) — latency SLI bucket-ratio decision
- [docs/SLOs.md](../SLOs.md) — full latency SLO arithmetic
