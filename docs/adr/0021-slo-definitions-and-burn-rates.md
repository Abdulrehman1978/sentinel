# ADR-0021: SLO Definitions, Burn-Rate Arithmetic, and Monitoring Stack Correctness

**Date:** 2026-11-24
**Status:** Accepted
**Deciders:** Project maintainer

---

## Context

Sentinel's inference API must meet production-grade reliability targets. The observability
stack (Phase 6) needs Prometheus alert rules, Grafana dashboards, and runbooks that are
mathematically correct, non-flapping, and testable.

This ADR records:
1. The choice of a 7-day SLO window
2. Full burn-rate arithmetic
3. Correctness requirements for the availability SLI counter
4. Latency SLI bucket-ratio approach
5. Infrastructure decisions that affect alert correctness

---

## Decision 1: 7-Day Rolling SLO Window

**Decision:** Use a **7-day rolling window** (not 30-day).

**Rationale:**

| Window | Pros | Cons |
|---|---|---|
| 30-day | Industry standard for large-scale SaaS | Error budget is 4.3× larger → long time to notice slow degradation; burn rates numerically identical to Google SRE book |
| 7-day | Faster feedback on week-to-week reliability trends; matching local dev/demo cycles | Smaller budget means higher sensitivity to brief outages |

A 7-day window is appropriate for a project where sprint velocity and demo cycles are weekly.
The burn-rate multipliers differ from the 30-day case — they are derived fresh below.

**Derivation:**
```
Window      = 7 days = 604,800 seconds
Budget      = 0.1% × 604,800 = 604.8 seconds

Fast burn target: consume 2% budget in 1 hour
  Budget remaining after 1h of fast burn = 2% × 604.8 = 12.096 s
  Error rate required = 12.096 / 3600 = 0.00336 = 3.36× budget rate (0.1%)

Slow burn target: consume 5% budget in 6 hours
  Budget remaining after 6h of slow burn = 5% × 604.8 = 30.24 s
  Error rate required = 30.24 / 21600 = 0.00140 = 1.40× budget rate (0.1%)
```

---

## Decision 2: Multi-Window Alert Expressions

**Decision:** Each alert requires **both** a long and a short window to prevent flapping.

| Alert | Long window | Short window | Threshold |
|---|---|---|---|
| Fast burn | 1 h | 5 min | > 0.00336 (availability) / > 0.168 (latency) |
| Slow burn | 6 h | 30 min | > 0.00140 (availability) / > 0.070 (latency) |

A single long-window expression clears slowly and flaps on transient spikes.
The `AND` with the short window requires the condition to be sustained at the alert moment.

---

## Decision 3: Availability SLI Counter

**Decision:** Base the availability SLI on a **middleware-level HTTP counter**
`sentinel_http_requests_total{status_code="..."}`, not on
`sentinel_predictions_total{status="error"}`.

**Reason:** `sentinel_predictions_total{status="error"}` counts only scoring failures
inside the prediction handler. Middleware-originated responses — 504 (request timeout
from `SENTINEL_REQUEST_TIMEOUT_SECONDS`), 429 (rate limit), and unhandled 5xx — do NOT
increment it. A timeout fault test (`SENTINEL_REQUEST_TIMEOUT_SECONDS=0.05`) would
produce 504s that are invisible to the availability alert if `predictions_total` is used.

**Implementation (PR E prerequisite):** Add a `sentinel_http_requests_total` counter
with a `status_code` label in the middleware layer, before routing. This counter captures
every HTTP response regardless of origin.

---

## Decision 4: Latency SLI as Bucket Ratio

**Decision:** Use `rate(histogram_bucket{le="0.1"}[W]) / rate(histogram_count[W])`
to compute the fraction of requests below 100 ms, not `histogram_quantile`.

**Reason:** `histogram_quantile` is an approximation that is inaccurate under low cardinality,
expensive at alert evaluation time, and cannot be used in multi-window `AND` expressions without
double computation. Bucket ratios are exact for the chosen bucket boundary, cheap, and composable.

**Required buckets:** `le` values at `0.025`, `0.05`, `0.1`, `0.25` (already present in
`services/inference-api/src/metrics.py` as of Phase 5).

---

## Decision 5: ADR-0004 Memory Gate — Measurement Method

**Decision:** ADR-0004's memory gate uses `memory.stat anon` from the Docker container
cgroup, not `memory.current`.

**Reason:** `memory.current` includes kernel page cache, which is reclaimed under pressure
and is not a reliable indicator of application working set. `memory.stat anon` measures
anonymous pages (actual application RAM) and aligns with the `autoMemoryReclaim=gradual`
setting in `.wslconfig`.

**Requirement after Phase 6 deploy:** Report both `anon` and `memory.current` to confirm
the ADR-0004 gate remains green with the monitoring stack added.

---

## Decision 6: Prometheus Storage

**Decision:** Use a **host-mounted directory** (`hostPath`) pre-chowned to UID 65534
(the `nobody` user that Prometheus runs as), not `local-path` provisioner.

**Reason:**
- `local-path` stores data inside the Kind node container, which is deleted when the cluster
  is destroyed
- `local-path` does **not** support online resize
- A host-mounted directory at a fixed path (`/prometheus-data`) persists across cluster rebuilds
  and is resizable by expanding the directory

---

## Decision 7: cAdvisor Scrape TLS

**Decision:** Use the Kubernetes API server proxy path with the pod's service account CA
certificate (`/var/run/secrets/kubernetes.io/serviceaccount/ca.crt`).

**Decision explicitly rejected:** `tls_config: insecure_skip_verify: true`. This disables
TLS verification entirely and should not appear in any manifest, ADR, or runbook.

---

## Decision 8: MinIO Metrics Authentication & Verification

**Empirical Verification (Completed 2026-11-24):**
1. MinIO Pod inspection: `kubectl exec -n sentinel-data minio-... -- mc --version` confirmed that the MinIO client binary `mc` is present in the container (`mc version DEVELOPMENT.GOGET, runtime go1.27.4`).
2. Unauthenticated scraping test: Calling `http://minio.sentinel-data.svc.cluster.local:9000/minio/v2/metrics/cluster` without credentials returned `HTTP Error 403: Forbidden`.
3. Authenticated test: Configuring an alias (`mc alias set local http://localhost:9000 minioadmin minioadmin_password`) and generating a scrape config via `mc admin prometheus generate local` produced a valid JWT bearer token. Scraping with this token returned `HTTP 200 OK` and 23,344 bytes of metrics.

**Decision:**
Prometheus will scrape `/minio/v2/metrics/cluster` using either:
- **Primary**: A bearer token stored in a Kubernetes Secret (`minio-prometheus-token`) referenced by Prometheus `bearer_token_file`.
- **Approved Fallback**: Setting `MINIO_PROMETHEUS_AUTH_TYPE=public` in MinIO environment variables, with access strictly restricted by a default-deny NetworkPolicy permitting ingress only from the `sentinel-monitoring` namespace on port 9000.

---

## Decision 9: alert-logger Authentication

**Decision:** Use a bearer token from a SOPS-encrypted Secret, referenced via
`http_config.authorization.credentials_file` in the Alertmanager webhook receiver config.

**Rejected:** HMAC-SHA256 request signing — Alertmanager does not support HMAC signing
on outbound webhook requests.

---

## Decision 10: Airflow Metrics

**Decision:** Airflow metrics are delivered via StatsD exporter only. There is no built-in
HTTP `/metrics` endpoint in Airflow 2.10.x. If the StatsD exporter is cut from scope,
Airflow Grafana panels will show "No data" — there is no fallback.

The cut order (from AGENTS.md §4) places Loki/log extras before Airflow metrics; if memory
forces a cut, StatsD exporter is retained and Loki is deferred first.

---

## Decision 11: Argo CD Sync Alert

**Decision:** Use a simple presence alert, not a time-series arithmetic expression.

```yaml
- alert: ArgoCDOutOfSync
  expr: argocd_app_info{sync_status!="Synced"} == 1
  for: 5m
  labels:
    severity: warning
```

**Rejected expression:** `time() - argocd_app_info{sync_status!="Synced"} * on(...) ...`
This is syntactically invalid in PromQL (mixing scalar arithmetic with label joining).

---

## Decision 12: Fault Injection Method

**Decision:** Use only GitOps-applied configuration changes for fault injection tests:
- Availability test: Lower `SENTINEL_REQUEST_TIMEOUT_SECONDS` via dev overlay → produces 504s
- Latency test: Reduce CPU limit (30–40m) under 30–50 RPS load → produces slow requests

**Rejected:** `FAULT_INJECT_ERROR_RATE` environment variable in the service code.
This conflates application configuration with test instrumentation and would require
removing the variable from production config files. GitOps overlay approach is cleaner,
auditable, and easily reverted by Argo sync.

**Calibration requirement:** The CPU-throttle test must be calibrated so that > 16.8% of
requests exceed 100 ms. At 50m CPU limit, latency may only increase to 20–30 ms. Use
30–40m CPU limit at 30–50 RPS. Record exact thresholds in the latency runbooks.

**Measured Phase 6 Footprint & Calibration Notes (2026-11-29):**
- **Prometheus TSDB Series & 10-Day Storage Estimate:** Measured `18,226` active series, `2,495` label pairs, and `65,295` head chunks at 15s scrape interval (`results/phase6/cluster_observability_and_security.txt`). At ~1.5–2.5 bytes/sample and ~1,200 samples/s across 18.2k series, 10-day retention requires ~`200–350 MiB` on disk, fitting comfortably within the `10 GiB` `sentinel-prometheus-pv`.
- **Alert Lifecycle & Calibration Status:** `InferenceAvailabilityBurnRateFast` fired during the 1 ms timeout fault (`11:38:31Z`) and resolved after reverting to `dev` (`results/phase6/cluster_memory_gate.txt`). `InferenceLatencyP95BurnRateFast` firing under a sustained multi-minute run remains **unproven** in Phase 6 (only indicative 5s bursts were executed at 30/40/50 RPS under 35m CPU, where 30 RPS overlapped the rollout). Additionally, `SENTINEL_RATE_LIMIT` (`1000/minute`) in `dev` must be lifted for Phase 9 sustained load tests.

---

## Consequences

**Positive:**
- Alert arithmetic is correct and verifiable against docs/SLOs.md
- SLI counter captures all HTTP failure modes (not just scoring failures)
- No `insecure_skip_verify` in any manifest
- Multi-window alerts do not flap on transient spikes

**Negative:**
- PR E (monitoring manifests) is blocked on middleware counter implementation (PR C/D prerequisite)
- Fault overlay must be maintained as a separate kustomization, adding overlay complexity
- Prometheus host-mount requires pre-provisioning the host directory and chowning to UID 65534

## Related

- [ADR-0004](0004-orchestrator-selection.md) — memory governance gate
- [ADR-0020](0020-observability-stack-scope.md) — scope (Loki/Tempo deferred)
- [docs/SLOs.md](../SLOs.md) — canonical SLO arithmetic and PromQL
- [docs/runbooks/](../runbooks/) — 7 runbooks referencing this ADR
