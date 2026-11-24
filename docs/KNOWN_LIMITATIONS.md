# Known Limitations & Performance Targets

This document tracks intentional design boundaries, active stubs, unmeasured performance targets, and known resource limits in Sentinel.

## 1. Unmeasured Performance Targets (To Be Evaluated)

The following metrics are design targets and must not be presented as measured performance until formal benchmark results are captured and committed under `results/`:

| Target Metric | Target Value | Evaluation Phase | Status |
|---|---|---|---|
| **Canary Rollback Latency** | Target: rapid automated rollback upon SLO breach | Phase 8 (Progressive Delivery) | **UNMEASURED TARGET** |
| **Airflow Memory Footprint** | Target: tuned LocalExecutor footprint suitable for ~16 GB RAM developer host | Phase 5 (Orchestration) | **UNMEASURED TARGET** |
| **Inference API Latency** | Target: $< 15\text{ ms}$ single prediction, $p95 < 100\text{ ms}$, $p99 < 250\text{ ms}$ under load | Phase 9 (Reliability & Load) | **UNMEASURED TARGET** |
| **Prediction Log Durability** | Target: $< 0.1\%$ dropped predictions under saturation | Phase 9 (Reliability & Load) | **UNMEASURED TARGET** |
| **Inference Availability** | Target: $99.9\%$ non-5xx availability | Phase 9 (Reliability & Load) | **UNMEASURED TARGET** |

## 2. Platform & Resource Constraints

1. **Local Developer Scope (`kind`)**:
   - The platform is engineered to run locally inside a single-node or multi-node `kind` cluster on developer workstations (~16 GB RAM).
   - Multi-zone cloud topology and managed cloud Kubernetes (EKS/GKE) are treated as an optional Phase 12 cloud extension.

2. **Phase 0 Active Stubs**:
   - Microservices (`services/*`) and pipelines (`pipelines/*`) are currently scaffolded placeholders.
   - ML model artifacts, training code, and database integrations are deferred to Phase 1 and Phase 2.

## 4. GitOps Postmortem & Operational Adjustments

1. **Invalidated Argo CD Self-Heal Claims (Historical Branch Tracking Bug)**:
   - **Root Cause:** When PR #22 was merged and its feature branch `feat/phase-4-checkpoint-b-gitops-workloads` was deleted on GitHub, the live Argo CD application remained configured with `spec.source.targetRevision: feat/phase-4-checkpoint-b-gitops-workloads`. Consequently, Argo CD entered a `ComparisonError: revision not found` state and ceased live reconciliation against Git.
   - **Invalidated Evidence:** An earlier claim that Argo CD self-healed drift in "362 ms" was invalid: the script evaluated a false-positive condition before the API server registered replica changes, while Argo CD was not reconciling.
   - **Remediation & Guardrail:** `targetRevision` was permanently updated to `main` in [infra/argocd/sentinel-platform.yaml](file:///c:/sentinel/infra/argocd/sentinel-platform.yaml). To prevent regression, `make verify-gitops` ([scripts/verify_gitops.sh](file:///c:/sentinel/scripts/verify_gitops.sh)) was introduced to enforce that `targetRevision == main`, sync status is `Synced`, and application health is `Healthy`. Live self-heal reconciliation was re-measured with Kubernetes and Argo CD event timestamps at **1,120 ms to 1,870 ms**.

2. **Inference API Rate Limiting Threshold (1,000 requests/minute)**:
   - **Context:** Slowapi was initially defaulted to `200/minute` (~3.3 req/s) in Phase 2.
   - **Adjustment:** In Phase 4, the rolling update availability test required streaming 10 req/s (600 req/min) for 48 seconds across a `kubectl rollout restart`. The 200/min threshold resulted in synthetic HTTP 429 errors despite backend pods operating with sub-20ms latency.
   - **Policy:** `SENTINEL_RATE_LIMIT` is set to `1000/minute` in [infra/k8s/base/serving/inference-api.yaml](file:///c:/sentinel/infra/k8s/base/serving/inference-api.yaml) for dev/staging environments to accommodate automated test suites and high-throughput verification while safeguarding against unbounded request flooding.

3. **Inference Container Image Size & Dependency Footprint**:
   - **Measured Sizes:**
     - Local Docker Engine build context with cached buildkit metadata: ~5.24 GB on disk.
     - CI Clean Multi-Stage Container Image (GHCR): **1.61 GB** (1,615,360,360 bytes uncompressed).
   - **Layer Breakdown & Trade-Offs:**
     - The base runtime is `python:3.11-slim` with `build-essential`, `curl`, `pip`, and `wheel` stripped in the runtime stage (`chown -R 10001:10001`).
     - Heavy packages: `xgboost` (125 MB wheel), `scipy` (34 MB), `pyarrow` (53 MB), `pandas` (11 MB), `scikit-learn` (9 MB), and `lightgbm` (3 MB).
     - Full `mlflow` vs `mlflow-skinny`: The serving container utilizes `mlflow-skinny` for tracking and artifact downloading, but the native booster inference requires the core C++ scientific wheels. Stripping XGBoost/LightGBM would break model inference. The 1.61 GB size represents a lean, production-complete ML inference environment, and GHCR layer caching ensures that code-only updates transfer less than 1 MB across deployments.

## 5. Phase 6 Observability Limitations (Added 2026-11-24)

1. **Loki, Alloy, and Tempo deferred (ADR-0020):**
   - Log aggregation (Loki + Alloy/Promtail) and distributed trace storage (Tempo) are excluded from Phase 6 scope.
   - Root cause: adding these would push cluster `memory.stat anon` above the ADR-0004 gate of 4.5 GiB.
   - Mitigation: W3C `traceparent` header propagation is implemented, providing trace correlation IDs in structured JSON logs without a backend.
   - Revisit at Phase 7 start after measuring headroom with Phase 6 stack running at idle.

2. **cAdvisor TLS — development configuration:**
   - cAdvisor metrics are scraped via the Kubernetes API server proxy path using the pod's service account CA certificate (`/var/run/secrets/kubernetes.io/serviceaccount/ca.crt`).
   - This is a valid, non-insecure configuration for a single-node `kind` cluster.
   - `insecure_skip_verify` is never used.

3. **Fault overlay isolation:**
   - Availability and latency fault injection patches are stored in `infra/k8s/overlays/fault-*/`.
   - These overlays are NOT included in the default `infra/k8s/overlays/dev/` kustomization.
   - Reverting requires `kubectl apply -k infra/k8s/overlays/dev` and an Argo CD sync.

4. **Availability SLI counter (pending PR E):**
   - The Phase 6 availability alert requires `sentinel_http_requests_total{status_code="..."}` from the middleware layer.
   - `sentinel_predictions_total{status="error"}` exists but misses 504/429 responses.
   - Alert rules cannot go live until PR E adds this counter.

5. **Prometheus storage non-persistent across cluster rebuilds:**
   - `local-path` provisioner is not used (data lives inside Kind node container, deleted on rebuild).
   - Use a host-mounted directory pre-chowned to UID 65534.

6. **Training Image Tag Synchronization Procedure:**
   - Single Source of Truth: `infra/k8s/base/mlops/airflow-dags-configmap.yaml` is the sole source of truth for the training image tag in the cluster (mounted by the Airflow pod into `/opt/airflow/dags`).
   - Automated: CI workflow `gitops-tag-bump` updates `infra/k8s/overlays/dev/kustomization.yaml` (for inference-api) and simultaneously bumps `DEFAULT_TRAINING_IMAGE` in `infra/k8s/base/mlops/airflow-dags-configmap.yaml` upon PR merge to `main`. Python DAG files are never edited by CI.
   - Manual procedure (local dev / emergency):
     ```bash
     TAG="<commit-sha>"
     sed -i "s|DEFAULT_TRAINING_IMAGE = \"ghcr.io/abdulrehman1978/sentinel-training:.*\"|DEFAULT_TRAINING_IMAGE = \"ghcr.io/abdulrehman1978/sentinel-training:${TAG}\"|g" infra/k8s/base/mlops/airflow-dags-configmap.yaml
     kubectl apply -f infra/k8s/base/mlops/airflow-dags-configmap.yaml
     kubectl rollout restart deployment/airflow -n sentinel-mlops
     ```
