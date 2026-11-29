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

## Fault test calibration

> [!IMPORTANT]
> The CPU-throttle fault test is used to deliberately fire this alert.
> A 50m CPU limit at 10 RPS may only increase latency to 20–30 ms, which does NOT
> push > 16.8% of requests past 100 ms.
>
> **Calibrated values (record here after first test):**
> - CPU limit: `___m` (try 30–40m)
> - Load RPS: `30–50 RPS` (indicative 5s bursts under `35m` CPU limit: 30 RPS `p95=485.03ms` [overlapped rollout], 40 RPS `p95=206.30ms`, 50 RPS `p95=213.81ms`)
> - Measured slow fraction at threshold: `> 95% > 100ms` during indicative bursts; sustained multi-minute firing of `InferenceLatencyP95BurnRateFast` is **unproven** in Phase 6.
>
> Note: `SENTINEL_RATE_LIMIT` (`1000/minute` in `dev`) must be lifted before Phase 9 sustained k6 load tests (>16.6 RPS).

**To apply the latency fault:**
```bash
# Apply CPU-throttle fault overlay (separate from default dev kustomization)
kubectl apply -k infra/k8s/overlays/fault-latency
# Verify Argo syncs to the fault overlay (or apply directly for testing)
kubectl rollout status deployment/inference-api -n sentinel-serving
```

**To revert:**
```bash
kubectl apply -k infra/k8s/overlays/dev
kubectl rollout status deployment/inference-api -n sentinel-serving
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
