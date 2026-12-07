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

## CI and Change Governance

**Current workflow (since 2026-12-07):** changes are committed directly to `main` after a full local review. GitHub
branch protection and rulesets are **not** enabled on `main` (checked 2026-12-07), so nothing on GitHub blocks a
direct push. The gates are:

1. **Before each commit (local, enforced by habit and pre-commit hooks):** `ruff check`, `ruff format --check`,
   `mypy .`, the CI test suite with the 80% coverage gate, `kubectl kustomize` on every overlay, and `gitleaks`.
2. **After each push (GitHub Actions `CI` on `main`):** linting, type checking, unit and skew tests, PostgreSQL
   integration tests, secret and IaC scanning, container vulnerability scanning (Trivy), SBOM generation, and the
   GitOps image-tag bump. A red run on `main` is fixed immediately.
3. **Automated model releases** are the exception: they still go through PRs merged by the guarded
   `model-release-automerge` workflow (ADR-0027), because no human reviews them.

Earlier phases (up to PR #52) used pull requests that were merged only after CI went green (by convention, not
enforced by GitHub); see `docs/evidence/ci/`. To enforce it, add a ruleset on `main` (Settings → Rules → Rulesets) requiring the CI
jobs and blocking force pushes and deletions.

## License

MIT License. See [LICENSE](LICENSE) for details.
