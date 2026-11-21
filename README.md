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

## Branch Protection & CI Governance

Per `AGENTS.md` Rule 6, all changes to `main` must pass automated CI checks (linting, type checking, unit tests, PostgreSQL integration tests, secret scanning, container vulnerability scanning, and SBOM generation) and cannot be pushed directly.

### GitHub Plan Enforcement Behavior
- **Public Repositories (Free Plan):** GitHub fully enforces branch protection rules and GitHub Rulesets on public repositories without requiring an upgraded paid plan.
- **Private Repositories (Free Plan):** On private repositories on GitHub Free, branch protection rules cannot be enforced or are bypassed for repository owners.
- **Sentinel Governance Protocol:**
  1. For development and local verification, pre-commit hooks (`make test`, `gitleaks`) strictly enforce gates on the workstation.
  2. To activate automated branch protection enforcement in GitHub, the repository is configured as **Public** in GitHub repository settings.
  3. GitHub Rulesets (`Settings -> Rules -> Rulesets -> New ruleset`) are enforced on branch `main`:
     - Require status checks to pass before merging:
       - `lint-and-types`
       - `unit-tests`
       - `integration-tests`
       - `security-scan`
       - `build-and-push`
     - Block force pushes (`Allow force pushes: disabled`).
     - Block branch deletions (`Allow deletions: disabled`).
     - Enforce on administrators (`Do not allow bypassing the above settings: enabled`).

## License

MIT License. See [LICENSE](LICENSE) for details.
