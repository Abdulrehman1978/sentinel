# Known Limitations & Performance Targets

This document tracks intentional design boundaries, active stubs, unmeasured performance targets, and known resource limits in Sentinel.

## 1. Unmeasured Performance Targets (To Be Evaluated)

The following metrics are design targets and must not be presented as measured performance until formal benchmark results are captured and committed under `results/`:

| Target Metric | Target Value | Evaluation Phase | Status |
|---|---|---|---|
| **Canary Rollback Latency** | Target: rapid automated rollback upon SLO breach | Phase 8 (Progressive Delivery) | **UNMEASURED TARGET** |
| **Airflow Memory Footprint** | Target: tuned LocalExecutor footprint suitable for ~16 GB RAM developer host | Phase 5 (Orchestration) | **UNMEASURED TARGET** |
| **Inference API Latency** | Target: $p95 < 100\text{ ms}$, $p99 < 250\text{ ms}$ under load | Phase 9 (Reliability & Load) | **UNMEASURED TARGET** |
| **Prediction Log Durability** | Target: $< 0.1\%$ dropped predictions under saturation | Phase 9 (Reliability & Load) | **UNMEASURED TARGET** |
| **Inference Availability** | Target: $99.9\%$ non-5xx availability | Phase 9 (Reliability & Load) | **UNMEASURED TARGET** |

## 2. Platform & Resource Constraints

1. **Local Developer Scope (`kind`)**:
   - The platform is engineered to run locally inside a single-node or multi-node `kind` cluster on developer workstations (~16 GB RAM).
   - Multi-zone cloud topology and managed cloud Kubernetes (EKS/GKE) are treated as an optional Phase 12 cloud extension.

2. **Phase 0 Active Stubs**:
   - Microservices (`services/*`) and pipelines (`pipelines/*`) are currently scaffolded placeholders.
   - ML model artifacts, training code, and database integrations are deferred to Phase 1 and Phase 2.
