# ADR-0002: Monorepo Architecture for Services, Pipelines, and Infrastructure

## Status
Accepted

## Context
Sentinel contains machine learning pipelines, a shared feature engineering library, several independent microservices (Inference API, Drift Monitor, Retrain Orchestrator, Traffic Simulator), and Kubernetes deployment manifests. We must ensure atomic changes, maintain feature parity between training and serving, and avoid version drift.

## Decision
Adopt a single unified monorepo organized into clear top-level domains:
- `services/`: Deployable microservices.
- `pipelines/`: Data ingestion, training, evaluation gates, and shared features.
- `infra/`: Kubernetes manifests, Helm values, Argo CD applications, and Rollouts.
- `tests/`: Unit, integration, contract, and feature skew tests.
- `docs/`: ADRs, runbooks, SLO definitions, and learning modules.

Shared feature engineering logic resides exclusively in `pipelines/features/` and is imported directly by both model training scripts and the inference service.

## Alternatives Considered
- **Multi-Repo Architecture**: Rejected because splitting services, pipelines, and manifests into separate repositories creates dependency synchronization overhead and introduces high risk of train/serve feature skew.
- **Micro-Packages published to a private registry**: Rejected as excessive tooling overhead for local developer workstation development.

## Consequences
### Positive
- Train-serve feature skew is prevented by sharing the exact same feature engineering module.
- Atomic commits can update code, manifests, and documentation simultaneously.
- Unified CI and code quality checks across the entire platform.

### Negative / Trade-offs
- CI pipelines must use path filters to avoid rebuilding unaffected services.

## Plain English Summary
We organize the entire project into a single repository rather than multiple repos. This ensures that when we change how a fraud feature is calculated, both the model training code and the real-time inference API use the exact same code, completely eliminating train-serve skew. It also allows us to update application code, Kubernetes manifests, and architectural documentation together in a single atomic git commit.
