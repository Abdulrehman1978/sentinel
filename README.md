# Sentinel

A GitOps-driven, self-healing Machine Learning delivery platform on Kubernetes.

Sentinel automates the full operational lifecycle of real-time fraud detection models: continuous ingestion, schema validation, reproducible training, automated quality gating, shadow/canary deployments with Argo Rollouts, data drift detection via Evidently, and automated closed-loop retraining and rollbacks.

## Prerequisites

- Linux or WSL2 (Ubuntu 24.04 recommended)
- Python 3.11+
- `uv` package manager (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
- Docker Desktop or Docker Engine
- `kind`, `kubectl`, `helm`
- GNU `make`

## Quick Start

```bash
# Verify environment health and dependencies
make doctor

# Run static quality analysis and unit test suite
make lint test
```

## Repository Structure

- `services/`: Production services (Inference API, Drift Monitor, Retrain Orchestrator, Traffic Simulator).
- `pipelines/`: Model training, data validation contracts, shared features, and Airflow DAGs.
- `infra/`: Kubernetes manifests, Helm values, Argo CD applications, and Rollouts.
- `docs/`: Architecture Decision Records (ADRs), runbooks, and SLO definitions.
- `results/`: Committed benchmark and experimental evidence.

## License

MIT License. See [LICENSE](LICENSE) for details.
