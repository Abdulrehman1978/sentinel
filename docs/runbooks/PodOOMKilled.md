# Runbook: PodOOMKilled

**Alert:** `PodOOMKilled`
**Severity:** Critical
**Trigger:** A pod container was terminated with reason `OOMKilled` (exit code 137)

---

## What this alert means

A container was killed by the Linux kernel Out-of-Memory killer because it exceeded its
configured memory limit. The container is restarted by Kubernetes, but the incident
interrupted any in-flight requests and may cause data loss (dropped prediction logs).

**Typical PromQL expression:**
```promql
- alert: PodOOMKilled
  expr: |
    kube_pod_container_status_last_terminated_reason{namespace=~"sentinel-.*",reason="OOMKilled"} == 1
  for: 0m
  labels:
    severity: critical
  annotations:
    summary: "Pod {{ $labels.pod }} container {{ $labels.container }} was OOMKilled in {{ $labels.namespace }}"
    runbook: "https://github.com/Abdulrehman1978/sentinel/blob/main/docs/runbooks/PodOOMKilled.md"
```

---

## Immediate response

1. **Confirm OOMKill:**
   ```bash
   kubectl describe pod -n <namespace> <pod-name>
   # Look for: "Last State: Terminated, Reason: OOMKilled, Exit Code: 137"
   ```

2. **Check current memory usage:**
   ```bash
   kubectl top pod -n <namespace> <pod-name>
   ```

3. **Get logs from the killed container:**
   ```bash
   kubectl logs -n <namespace> <pod-name> --previous --tail=200
   ```

---

## Sentinel-specific OOM patterns

### Training job pod (sentinel-mlops)

The Phase 5 OOM isolation test confirmed that training job pods are properly isolated using a synthetic memory allocator test workload (`results/phase5_oom_test.json`), where a test pod with a strict 256Mi limit was intentionally forced to allocate past its cgroup ceiling:
- The synthetic allocator container was terminated with exit code 137 (`OOMKilled`)
- An OOMKilled training pod does **not** restart the Airflow scheduler (`airflow_scheduler_restarts: 0` verified during OOM event)

**If a training pod OOMs:**
- Check `retrain_and_gate.py` memory configuration: `SENTINEL_TRAINING_MEMORY_LIMIT_GIB`
- 6.7 GiB peak during full XGBoost training is expected (documented in Phase 5)
- Increase the KPO pod memory limit if the training dataset has grown

### inference-api pod (sentinel-serving)

- Typical working memory: 400–600 MB (model loaded, feature cache warm)
- If OOMKilling at >1 GiB: check for memory leak in prediction logging queue
- Check `sentinel_predictions_logging_queue_depth` — if perpetually growing, the writer is falling behind and buffers are accumulating
- Investigate whether the champion model changed: a larger model (more trees) has a higher inference footprint

### MLflow tracking server (sentinel-mlops)

- If OOMKilling on model load requests: MLflow may be loading full model artifacts into memory for requests
- Apply `GUNICORN_CMD_ARGS="--worker-class=gevent --workers=1"` to reduce concurrent workers

---

## Mitigation options

| Option | When to use |
|---|---|
| Increase memory limit in manifest | Root cause is confirmed load growth; fix is permanent |
| Reduce memory request (not limit) | Pod is competing for scheduling on a constrained node |
| Enable async drop-and-count on logging queue | Logging queue is leaking under load |
| Scale down batch size | inference-api is loading large batches into memory |
| Check ADR-0004 gate | Ensure cluster `memory.stat anon` does not exceed 4.5 GiB after fix |

---

## ADR-0004 memory gate

After any memory limit change, verify:
```bash
# WSL2 host — Docker container cgroup
cat /proc/meminfo | grep MemAvailable
# Or from Windows PowerShell:
docker stats sentinel-control-plane --no-stream --format "{{.MemUsage}}"
```

Report both `memory.stat anon` and `memory.current` from the cgroup. Gate criterion is
**`memory.stat anon` < 4.5 GiB** at idle.

---

## Evidence preserved

The Phase 5 OOM isolation test is documented in:
- `results/phase5_oom_test.json` — cgroup isolation evidence
- `results/phase5_oom_describe.txt` — raw `kubectl describe pod` output
- `results/historical/phase5_pre_reconciliation/` — pre-reconciliation copies

---

## References

- [ADR-0004](../adr/0004-orchestrator-selection.md) — memory governance gate
- [ADR-0021](../adr/0021-slo-definitions-and-burn-rates.md) — memory measurement method
