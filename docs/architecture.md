# Sentinel System Architecture

## Overview

Sentinel is a self-healing ML delivery platform running on Kubernetes, orchestrating real-time financial fraud detection models.

```
                           +------------------------------+
                           |         GitHub Repo          |
                           |  code + manifests + models   |
                           +--------------+---------------+
                                          | PR / merge
                                +---------v---------+
                                |  GitHub Actions   |  lint - test - scan - build - push
                                +---------+---------+
                                          | image + manifest bump
                                +---------v---------+
                                |      Argo CD      |  GitOps sync
                                +---------+---------+
                                          |
 +------------------------------ Kubernetes (kind) ------------------------------+
 |                                                                                |
 |  +-----------+   +------------+    +------------------+    +----------------+  |
 |  | Traffic   |-->| Argo       |--->| Inference API    |--->| Prediction Log |  |
 |  | Simulator |   | Rollouts   |    | (FastAPI, N pods)|    | (Postgres)     |  |
 |  +-----------+   | shadow/    |    +--------+---------+    +-------+--------+  |
 |                  | canary     |             | /metrics             |           |
 |                  +-----^------+             v                      v           |
 |                        | analysis    +------------+        +--------------+    |
 |                        +-------------| Prometheus |<-------| Drift/Quality|    |
 |                                      +-----+------+        | Monitor      |    |
 |                                            | alerts        | (Evidently)  |    |
 |                                      +-----v------+        +------+-------+    |
 |                                      |Alertmanager|               | drift      |
 |                                      +-----+------+               | event      |
 |                                            | webhook              |            |
 |                                      +-----v----------------------v---+        |
 |                                      |   Retrain Orchestrator         |        |
 |                                      |   (Airflow DAG trigger)        |        |
 |                                      +-----+--------------------------+        |
 |                                            v                                   |
 |   +---------+   +--------------+   +--------------+   +------------------+     |
 |   | MinIO   |<--| DVC datasets |<--| Training Job |--->| MLflow Tracking  |     |
 |   | (S3)    |   +--------------+   | + Eval Gates |   | + Model Registry |     |
 |   +---------+                      +--------------+   +------------------+     |
 |                                                                                |
 |  Grafana - Loki - OpenTelemetry Collector - Chaos Mesh - secret mgmt           |
 +--------------------------------------------------------------------------------+
```

## Architectural Pillars

1. **GitOps & Declarative Operations**: All infrastructure and application state is stored declaratively in Git and continuously synced by Argo CD.
2. **Progressive Delivery & Automated Rollbacks**: Argo Rollouts manages canary traffic progression (5% -> 25% -> 50% -> 100%) and triggers automated aborts and rollbacks when Prometheus analysis queries detect breaches.
3. **Reproducible Machine Learning**: Data versions are tracked via DVC on MinIO, experiments and models are registered in MLflow, and models must clear 8 quality gates on a fixed holdout dataset before promotion.
4. **Resilient Closed Loop**: Drift signals detected by Evidently trigger the Retrain Orchestrator via Alertmanager webhooks, which applies rate limits and deduplication before initiating Airflow DAG retraining.
