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

## 3. Upstream Libraries & Known Quirks

1. **SHAP / XGBoost Serialization Incompatibility (`base_score` string notation)**:
   - **Pinned Versions:** `shap==0.49.1` and `xgboost==3.2.0` (with `numpy==1.26.4` on Python 3.11).
   - **Root Cause:** XGBoost 2.1+ serializes `base_score` in its UBJSON dump as a bracketed string (e.g. `"[5E-1]"`). SHAP 0.49's `TreeExplainer` attempts `float(param["base_score"])`, raising `ValueError: could not convert string to float: '[5E-1]'`. Newer SHAP versions (0.51+) require `numpy>=2.0.0`, which breaks scientific dependencies pinned to numpy 1.x.
   - **Mitigation:** In `pipelines/training/train.py`, a runtime UBJSON buffer decoding hook (`_safe_decode_ubjson_buffer`) intercepts and strips bracket notation during tree deserialization. Both packages are explicitly pinned. If this monkeypatch is ever removed, a future upgrade will require moving the entire platform to NumPy 2.x and Python 3.12+.
