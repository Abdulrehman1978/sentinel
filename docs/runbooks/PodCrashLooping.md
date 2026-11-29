# Runbook: PodCrashLooping

**Alert:** `PodCrashLooping`
**Severity:** Critical
**Trigger:** A pod in a Sentinel namespace has restarted > 2 times in 15 minutes

---

## What this alert means

A pod is entering a crash loop — it starts, fails, and Kubernetes restarts it repeatedly.
This can cause service degradation or complete outage depending on the pod.

**Typical PromQL expression:**
```promql
- alert: PodCrashLooping
  expr: rate(kube_pod_container_status_restarts_total{namespace=~"sentinel-.*"}[15m]) * 60 * 15 > 2
  for: 5m
  labels:
    severity: critical
  annotations:
    summary: "Pod {{ $labels.pod }} in {{ $labels.namespace }} is crash-looping"
    runbook: "https://github.com/Abdulrehman1978/sentinel/blob/main/docs/runbooks/PodCrashLooping.md"
```

---

## Immediate response

1. **Identify the crashing pod:**
   ```bash
   kubectl get pods -n <namespace> --sort-by='.status.containerStatuses[0].restartCount'
   ```

2. **Get the reason for the last crash:**
   ```bash
   kubectl describe pod -n <namespace> <pod-name>
   # Look for: Last State, Reason, Exit Code, OOMKilled
   ```

3. **Get the crash logs (from the previous container instance):**
   ```bash
   kubectl logs -n <namespace> <pod-name> --previous --tail=100
   ```

---

## Diagnosis by exit code

| Exit Code | Meaning | Common cause |
|---|---|---|
| `137` | OOMKilled | Memory limit too low; memory leak. See [PodOOMKilled.md](PodOOMKilled.md) |
| `1` | Application error | Python exception; config error; missing env var |
| `2` | Config/argument error | Incorrect entrypoint or CLI args |
| `143` | SIGTERM timeout | Graceful shutdown took too long (>30s) |

---

## Pod-specific guidance

### inference-api
- Exit 1 → Check env vars: `SENTINEL_MLFLOW_TRACKING_URI`, `SENTINEL_DB_URL`, `SENTINEL_MODEL_ALIAS`
- Exit 137 → Check if `SENTINEL_BATCH_MAX_SIZE` is set too high; check memory limit

### airflow-scheduler
- Exit 1 → Check DAG parse errors: `kubectl exec -n sentinel-mlops <scheduler> -- airflow dags report`
- DB connection failure → Check Postgres in `sentinel-data` namespace
- **PostgreSQL password rotation:** A changed Postgres password in the `database-credentials` Secret does **not** change the password already stored in the persistent Postgres volume; password rotation requires running `ALTER USER <role> WITH PASSWORD '...';` against the database.

### mlflow-tracking
- Exit 1 → Check MinIO connectivity and `MLFLOW_S3_ENDPOINT_URL`
- Port conflict → Check service definitions

---

## Mitigation

1. Fix the root cause (see above)
2. If immediate fix is not available, cordon the crashing pod:
   ```bash
   kubectl delete pod -n <namespace> <pod-name> --grace-period=0
   # Kubernetes will recreate it; this buys time for the deployment to stabilise
   ```

---

## References

- [PodOOMKilled.md](PodOOMKilled.md) — if exit code is 137
- [ADR-0012](../adr/0012-volume-ownership-and-pod-security.md) — PSA and security context
