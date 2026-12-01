# Phase 6 Closeout Audit Report — Observability, SLOs & Incident Readiness

**Date:** 2026-11-29 (Updated 2026-12-01)  
**Git SHA (Cluster):** `ed2cae4` (PRs #37, #38, #39, #40, #41 merged to `main`)  
**Environment:** Kind `v1.36.1` (`sentinel`) on WSL2 `Ubuntu-24.04` (`HOME=/home/abdulrehman`)

---

## 1. Phase 6 Acceptance Checklist

| Requirement | Status | Raw Evidence File |
|---|---|---|
| Argo CD `verify-gitops` (`Synced` & `Healthy`) | **PASS** | [cluster_observability_and_security.txt](../../results/phase6/cluster_observability_and_security.txt) |
| Old `minioadmin` credentials rejected | **PASS** | [cluster_observability_and_security.txt](../../results/phase6/cluster_observability_and_security.txt) |
| `inference-api` cgroups (`memory.current` & `anon`) | **PARTIAL** (`228,995,072` B / `215,027,712` B; full-cluster `anon` gate w/ Phase 7 workloads pending) | [cluster_observability_and_security.txt](../../results/phase6/cluster_observability_and_security.txt) |
| Prometheus TSDB series count | **PASS** (`18,226` series, `2,495` label pairs) | [cluster_observability_and_security.txt](../../results/phase6/cluster_observability_and_security.txt) |
| Prometheus targets (10/10 up incl. 3 Argo CD + MinIO) | **PASS** | [cluster_observability_and_security.txt](../../results/phase6/cluster_observability_and_security.txt) |
| Loaded alert rules (8/8 rules, 8/8 runbooks w/ `runbook_url`) | **PASS** | [cluster_observability_and_security.txt](../../results/phase6/cluster_observability_and_security.txt) |
| Traffic generator + Prometheus RED & Argo CD queries | **PASS** | [traffic_and_dashboards.txt](../../results/phase6/traffic_and_dashboards.txt) |
| Alertmanager → `alert-logger` test alert (`Phase6SmokeTestAlert`) | **PASS** (`HTTP 200`, JSON log, counter `1.0`) | [alertmanager_to_logger.txt](../../results/phase6/alertmanager_to_logger.txt) |
| Timeout fault (`fault-availability`, 1 ms) w/ timestamps | **PASS** (`{200: 7, 504: 143}`, `InferenceAvailabilityBurnRateFast` fired) | [fault_availability_timestamps.txt](../../results/phase6/fault_availability_timestamps.txt) |
| CPU-throttle calibration (`fault-latency`, 35m CPU @ 30/40/50 RPS) | **PARTIAL** (invalidated: unthrottled p50 197ms > throttled 132ms; redone in Phase 7 via in-cluster loadgen + Prometheus histograms) | [cpu_throttle_calibration.txt](../../results/phase6/cpu_throttle_calibration.txt) |
| Airflow KPO training pod w/ fail-closed `s3-credentials` | **PARTIAL** (6/8 gates passed; Gates 7–8 failed on `git_unknown_sha`; 8/8 run redone in Phase 7) | [kpo_retraining_evidence.txt](../../results/phase6/kpo_retraining_evidence.txt) |

---

## 2. Key Measured Results

### 2.1 Resource & TSDB Footprint
- **`inference-api` cgroup v2 memory:** `memory.current = 228,995,072` bytes (~218.4 MiB), `anon = 215,027,712` bytes (~205.1 MiB), within the 256 MiB request / 512 MiB limit.
- **Prometheus TSDB head stats:** `numSeries = 18,226`, `numLabelPairs = 2,495`, `chunkCount = 65,295`.

### 2.2 Fault & Calibration Measurements
- **Availability Timeout Fault (`SENTINEL_REQUEST_TIMEOUT_SECONDS=0.001`):**
  - Paused `selfHeal` at `11:37:46Z`; `make verify-gitops` failed by design (`OutOfSync`) at `11:38:11Z`.
  - 10 RPS for 15s produced `{200: 7, 504: 143}` (95.3% HTTP 504).
  - `InferenceAvailabilityBurnRateFast` and `InferenceAvailabilityBurnRateSlow` transitioned to `firing` at `2026-11-29T11:38:31Z`.
- **CPU-Throttle Calibration (`requests.cpu=20m`, `limits.cpu=35m`):**
  - **Baseline (100m/500m CPU):** 40 RPS → `p50=196.95ms, p95=274.39ms`; 50 RPS → `p50=199.94ms, p95=517.92ms` (all 200 OK).
  - **Throttled (20m/35m CPU):**
    - 30 RPS (`n=150`): `codes={200: 150}`, `p50=129.50ms`, `p95=485.03ms`, `p99=491.79ms`
    - 40 RPS (`n=200`): `codes={200: 200}`, `p50=131.77ms`, `p95=206.30ms`, `p99=212.70ms`
    - 50 RPS (`n=250`): `codes={200: 250}`, `p50=175.99ms`, `p95=213.81ms`, `p99=279.77ms`
  - Re-enabled `selfHeal` at `11:45:32Z`; Argo CD reconciled back to `Synced` & `Healthy`.

---

## 3. Open PRs & Known Follow-ups
- **PR #37** (`fix/cluster-down-persistence`): `make cluster-down` preserves Postgres/MinIO/Prometheus data; `make cluster-reset` requires non-empty `SENTINEL_DATA_DIR` and confirmation.
- **PR #38** (`fix/airflow-init-container-and-prom-hash`): Airflow `airflow-db-init` `initContainer` (`airflow db migrate` alone), Kustomize `configMapGenerator` for Prometheus, and `ALTER USER` rotation note in `PodCrashLooping.md`.
- **PR #39** (`feat/dashboards-and-adr`): 5 dashboards aligned with `AGENTS.md` §11.1 via `configMapGenerator`, `ADR-0022`, and `kind load` dev shortcut recorded in `ADR-0008`.
- **PR #40** (`ci/buildx-cache-and-manifest-path`): Scoped Buildx GHA layer cache, always-on lint + Gitleaks/Checkov, and manifest-only validation path.
- **Note on `make test-netpol`:** Test 2a hit a transient `serviceaccount "default" not found` race immediately after `kubectl create namespace sentinel-control`; Test 1 (`allow-dns-egress`) passed.
