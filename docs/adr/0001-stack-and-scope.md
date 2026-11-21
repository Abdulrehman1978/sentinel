# ADR-0001: Technology Stack and Project Scope

## Status
Accepted

## Context
Sentinel is designed to demonstrate an enterprise-grade self-healing MLOps and progressive delivery platform on Kubernetes. The platform workload is real-time fraud detection on financial transactions. However, the system must run locally on developer workstations with constrained resources (~16 GB RAM) without incurring cloud infrastructure bills.

## Decision
We select an open-source, cloud-native stack running locally on `kind` (Kubernetes in Docker):
- **Serving**: FastAPI running with Uvicorn.
- **Progressive Delivery**: Argo Rollouts with AnalysisTemplates.
- **GitOps**: Argo CD.
- **Modeling**: LightGBM and XGBoost with MLflow tracking and registry.
- **Data Validation & Drift**: Great Expectations and Evidently.
- **Observability**: Prometheus, Alertmanager, and Grafana (provisioned as code).
- **Storage**: MinIO (S3-compatible) and PostgreSQL.

Heavy big-data systems (e.g., Apache Spark, Apache Kafka, complex service meshes) are excluded unless a verified functional requirement demands them.

## Alternatives Considered
- **Distributed Big Data Stack (Spark + Kafka)**: Rejected because running a full Kafka broker cluster, ZooKeeper/KRaft, and Spark workers exceeds local memory budgets (~16 GB RAM) and distracts from core MLOps closed-loop verification.
- **Proprietary Managed Cloud Services (AWS Sagemaker / GCP Vertex)**: Rejected to ensure the platform is 100% reproducible for any engineer without recurring subscription costs.

## Consequences
### Positive
- Fully reproducible locally via `make up` and `make test`.
- Zero cloud expense; entirely open-source.
- High architectural alignment with standard modern Kubernetes MLOps environments.

### Negative / Trade-offs
- Resource limits and requests must be strictly enforced across all pods to prevent workstation resource contention.

## Plain English Summary
We chose a lightweight, open-source Kubernetes stack that mimics real enterprise production systems while running entirely on a single developer laptop. Instead of consuming memory with heavy tools like Kafka and Spark, we focused our compute resources on the core self-healing loop: FastAPI, Argo Rollouts, Prometheus, MLflow, and Evidently. This gives us complete end-to-end testing and demonstration capabilities with zero cloud cost.
