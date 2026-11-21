# ADR-0004: Workflow Orchestration Engine (Apache Airflow vs. Prefect)

## Status
Accepted

## Context
Sentinel requires an orchestrator to manage batch data ingestion, schema validation contracts, model training, evaluation gating, and automated retrains upon drift alerts. Developer laptops have limited memory (~16 GB RAM). Airflow is the enterprise industry standard with widespread interview recognition, but is traditionally considered resource-heavy. Modern alternatives like Prefect are lighter but have different production deployment patterns.

## Decision
We select **Apache Airflow** as the primary orchestrator, configured specifically for constrained resource efficiency:
- Configured using `LocalExecutor` (or single-process standalone deployment in local development).
- Example DAGs, telemetry, and unnecessary providers disabled.
- Kubernetes resource requests and limits strictly configured.

**Contingency & Benchmark Gate**: In Phase 5, the memory footprint and CPU utilization of the Airflow deployment will be benchmarked under load. If memory consumption exceeds workstation budget limits or causes resource contention with other services in `kind`, Prefect will be evaluated as a lighter alternative via an updated ADR.

## Alternatives Considered
- **Prefect**: Lighter memory footprint and pure Pythonic task authoring, but Airflow was prioritized first due to its overwhelming presence in enterprise platform engineering roles.
- **Argo Workflows**: Kubernetes-native CRD workflow engine. Rejected because writing complex data transformation logic and pipeline branches purely in YAML CRDs reduces developer testing ergonomics compared to Python DAGs.

## Consequences
### Positive
- Direct exposure to enterprise standard DAG design, SLAs, and task lifecycles.
- Rich ecosystem of connectors and extensive interview relevance.

### Negative / Trade-offs
- Requires careful memory tuning and benchmarking to avoid starving kind cluster resources.

## Plain English Summary
We chose Apache Airflow because it is the most widely used workflow orchestrator in enterprise data and MLOps platforms. Because Airflow can consume significant memory, we configure it in a lean LocalExecutor setup with all unnecessary examples and background services disabled. We treat our memory footprint as a target to be measured and verified during Phase 5, retaining Prefect as an approved fallback if Airflow proves too heavy for a 16 GB laptop.
