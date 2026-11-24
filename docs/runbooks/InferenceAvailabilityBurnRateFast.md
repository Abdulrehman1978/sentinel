# Runbook: InferenceAvailabilityBurnRateFast

**Alert:** `InferenceAvailabilityBurnRateFast`
**Severity:** Critical
**SLO:** Availability 99.9% / 7-day rolling window
**Burn rate:** 3.36× over 1 hour (AND confirmed in 5-minute window)

---

## What this alert means

The inference API is returning HTTP 5xx responses at a rate that would exhaust **2% of the
7-day error budget in 1 hour** if sustained. At 10 RPS baseline, this corresponds to
approximately **~121 failed requests in 1 hour** (0.336% of 36,000 requests).

This alert fires when:
```
rate(sentinel_http_requests_total{status_code=~"5.."}[1h])
/ rate(sentinel_http_requests_total[1h])
> 0.00336
AND
rate(sentinel_http_requests_total{status_code=~"5.."}[5m])
/ rate(sentinel_http_requests_total[5m])
> 0.00336
```

The 5-minute short-window confirmation prevents false positives from brief traffic spikes.

> [!IMPORTANT]
> `sentinel_http_requests_total` is a middleware-level counter that captures all HTTP responses
> including 504 (timeout) and 429 (rate limit). Scoring-only failures visible in
> `sentinel_predictions_total{status="error"}` are a subset of this.

---

## Fault test calibration & injection procedure

> [!IMPORTANT]
> The timeout fault test is used to deliberately fire this alert during Phase 6 acceptance.
> The fault lowers `SENTINEL_REQUEST_TIMEOUT_SECONDS` to `0.001` (1 ms), causing in-flight requests
> to terminate with 504 Gateway Timeout at the middleware layer.
>
> **Calibrated values:**
> - Injected fault: `SENTINEL_REQUEST_TIMEOUT_SECONDS=0.001` (1 ms)
> - Load RPS: `10` RPS
> - Injected error rate: 100% (504 status codes captured by middleware counter)

> [!WARNING]
> Direct `kubectl apply` conflicts with Argo CD `selfHeal: true`. When testing manually, pause selfHeal first:

```bash
# 1. Pause Argo CD selfHeal
kubectl patch app sentinel-serving -n argocd --type merge -p '{"spec":{"syncPolicy":{"automated":{"selfHeal":false}}}}'

# 2. Apply timeout fault overlay
kubectl apply -k infra/k8s/overlays/fault-availability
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

## Immediate response (< 5 minutes)

1. **Check the Grafana dashboard** → Inference API → Availability panel. Confirm the error
   rate is above threshold and not a Prometheus scrape gap.

2. **Check pod status:**
   ```bash
   kubectl get pods -n sentinel-serving
   kubectl describe pod -n sentinel-serving <inference-api-pod>
   ```

3. **Check recent pod logs:**
   ```bash
   kubectl logs -n sentinel-serving -l app=inference-api --since=10m --tail=200
   ```
   Look for: OOMKilled, model load failures, Postgres connection errors, timeout errors.

4. **Check error distribution by status code:**
   ```promql
   sum by (status_code) (rate(sentinel_http_requests_total[5m]))
   ```
   - `504` → timeout fault or downstream latency spike (Postgres, model load)
   - `500` → unhandled exception in prediction handler
   - `429` → rate limiter triggered (unexpected traffic spike)

---

## Diagnosis by error type

### 504 Timeout
- Check `SENTINEL_REQUEST_TIMEOUT_SECONDS` env var in the deployment:
  ```bash
  kubectl get deployment -n sentinel-serving inference-api -o jsonpath='{.spec.template.spec.containers[0].env}'
  ```
- Check if a fault overlay is active (dev kustomization):
  ```bash
  kubectl get configmap -n sentinel-serving
  ```
- Check Postgres latency: `kubectl logs -n sentinel-data <postgres-pod> --since=5m`

### 500 Internal Server Error
- Check if the model is loaded:
  ```promql
  sentinel_model_load_success_total - sentinel_model_load_failure_total
  ```
- Look for MLflow connectivity issues or feature computation errors in logs.

### OOMKilled pod
- See runbook: [PodOOMKilled.md](PodOOMKilled.md)

---

## Mitigation

| Cause | Mitigation |
|---|---|
| Pod OOMKilled | Increase memory limit; check for memory leak; restart pod |
| Model not loaded | Restart pod; verify MLflow registry accessible; check GHCR image pull |
| Postgres down | Check `sentinel-data` namespace; `kubectl rollout restart deployment postgres` |
| Fault overlay active | Revert: `kubectl apply -k infra/k8s/overlays/dev` and trigger Argo sync |
| Traffic spike causing 429 | Scale replicas or increase `SENTINEL_RATE_LIMIT`; investigate traffic source |

---

## Recovery verification

Error rate back below threshold:
```promql
rate(sentinel_http_requests_total{status_code=~"5.."}[5m])
/ rate(sentinel_http_requests_total[5m]) < 0.001
```

Alert should auto-resolve within 5–10 minutes of error rate dropping below 0.00336.

---

## References

- [ADR-0021](../adr/0021-slo-definitions-and-burn-rates.md) — SLO arithmetic
- [docs/SLOs.md](../SLOs.md) — full SLO definitions
