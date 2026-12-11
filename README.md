<div align="center">

<img src="./assets/hero.svg" alt="Sentinel: Self-Healing GitOps MLOps Platform" width="100%"/>

<br/><br/>

<a href="https://git.io/typing-svg">
  <img src="https://readme-typing-svg.herokuapp.com?font=JetBrains+Mono&weight=600&size=19&duration=3000&pause=1000&color=38BDF8&center=true&vCenter=true&width=800&lines=GitOps-Driven%2C+Self-Healing+ML+Delivery+on+Kubernetes;Evidently+Drift+Detection+%E2%86%92+Airflow+Retrain+%E2%86%92+Argo+Rollouts;80%25%2B+Coverage+%C2%B7+Trivy+%26+Gitleaks+%C2%B7+22%2B+ADRs+%C2%B7+Formal+SLOs" alt="Sentinel Typing Banner"/>
</a>

<br/><br/>

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Kubernetes](https://img.shields.io/badge/Kubernetes-kind%20%2B%20Helm-326CE5?style=for-the-badge&logo=kubernetes&logoColor=white)
![ArgoCD](https://img.shields.io/badge/Argo%20CD-GitOps%20%2B%20Rollouts-EF7B4D?style=for-the-badge&logo=argo&logoColor=white)
![MLflow](https://img.shields.io/badge/MLflow%20%2B%20DVC-Model%20Registry-0194E2?style=for-the-badge&logo=mlflow&logoColor=white)
![Security](https://img.shields.io/badge/Supply%20Chain-Trivy%20%2B%20SBOM%20%2B%20Gitleaks-10B981?style=for-the-badge&logo=securityscorecard&logoColor=white)

</div>

---

## Overview

**Sentinel** is a GitOps-driven, self-healing MLOps platform on Kubernetes designed for **real-time fraud detection**. Instead of treating model training, serving, and drift monitoring as disconnected scripts, Sentinel wires them into a closed-loop control plane where production data drift automatically triggers validated retraining, immutable container builds, GitOps pull requests, and canary rollouts with automated rollback protection.

### Core Engineering Pillars

- **Training-Serving Skew Prevention:** Both offline Airflow training pipelines and the online Inference API import the exact same feature transformation module (`pipelines/` shared features).
- **Closed-Loop Self-Healing:** `Evidently` monitors live feature and prediction drift → `Retrain Orchestrator` enforces cooldowns and dispatches `Airflow` → `MLflow` + `DVC` register promoted models → GitOps workflow opens a Kustomize tag-bump PR → `Argo Rollouts` shifts canary traffic with metric-gated auto-rollback.
- **Production Operations Governance:** Backed by **22+ Architecture Decision Records**, incident runbooks, explicit `docs/SLOs.md`, `docs/KNOWN_LIMITATIONS.md`, and `docs/SECURITY_EXCEPTIONS.md`.

---

## Closed-Loop Self-Healing Architecture

<div align="center">
  <img src="./assets/self-healing-loop.svg" alt="Sentinel Closed-Loop Self-Healing ML Lifecycle" width="100%"/>
</div>

---

## Supply-Chain Security &amp; CI Governance

<div align="center">
  <img src="./assets/gitops-security-pipeline.svg" alt="Sentinel CI/CD and Security Gates" width="100%"/>
</div>

### Automated Workflows (`.github/workflows/`) &amp; Local Parity

| Gate / Workflow | Checks Enforced | Purpose |
| :--- | :--- | :--- |
| **`ci.yml`** | `ruff check`, `ruff format --check`, `mypy .`, unit + skew tests, **80% coverage gate** | Prevents type errors, lint drift, and training-serving skew |
| **`security.yml`** | `gitleaks` secret scanning, `Trivy` container &amp; IaC CVE scanning | Blocks leaked credentials and vulnerable manifests/images |
| **`release.yml`** | PostgreSQL integration tests, container build, **SBOM generation** | Produces verifiable, immutable release artifacts |
| **`model-release-automerge.yml`** | `kubectl kustomize` validation + automated GitOps image-tag bump | Promotes validated model releases cleanly to Argo CD |

---

## Repository Layout

```text
sentinel/
├── services/                 # Runtime Kubernetes microservices
│   ├── inference/            # Real-time fraud scoring API (shared feature parity)
│   ├── drift-monitor/        # Evidently-based feature & prediction drift watcher
│   ├── orchestrator/         # Retrain Orchestrator (cooldowns & DAG dispatch)
│   └── simulator/            # Traffic Simulator for baseline & synthetic drift load
├── pipelines/                # ML & data engineering
│   ├── features/             # Shared online/offline feature definitions
│   ├── validation/           # Data validation contracts
│   ├── training/             # Model training, evaluation & MLflow registration
│   └── dags/                 # Airflow orchestration DAGs
├── infra/                    # GitOps & Kubernetes infrastructure
│   ├── kustomize/            # Base & overlay Kubernetes manifests
│   ├── helm/                 # Helm chart values (Argo, Airflow, MLflow, Monitoring)
│   └── argo/                 # Argo CD Applications & Argo Rollouts canary specs
├── docs/                     # Operational documentation
│   ├── adr/                  # 22+ Architecture Decision Records
│   ├── runbooks/             # On-call & incident response procedures
│   ├── SLOs.md               # Service Level Objectives & error budgets
│   ├── KNOWN_LIMITATIONS.md  # Explicit scope & engineering trade-offs
│   └── SECURITY_EXCEPTIONS.md# Audited security exception register
└── results/                  # Verification outputs & benchmark artifacts
```

---

## Prerequisites &amp; Quick Start

### Toolchain

`kind` · `kubectl` · `helm` · `uv` · `Docker` · `make` · `Python 3.11+`

### Common Commands

```bash
# Bootstrap local kind cluster, Argo CD, Argo Rollouts, MLflow, and Airflow
make bootstrap

# Run local pre-commit parity checks (ruff, mypy, pytest >= 80% coverage, kustomize, gitleaks)
make check

# Launch services and traffic simulator against the cluster
make up
```

<details>
<summary><strong>Observability &amp; Governance Highlights</strong></summary>

- **Canary Safety:** Argo Rollouts evaluates live inference metrics during progressive traffic shifts and automatically aborts/rolls back on SLO degradation.
- **Full Lineage:** Every deployed inference container maps deterministically to a Git SHA, DVC data hash, MLflow Run ID, and Trivy SBOM.
- **Composable Streaming:** Sentinel's Inference API serves as the optional external model backend (`TRIBUTARY_MODEL_URL`) for **[Tributary](https://github.com/Abdulrehman1978/tributary)**.

</details>

---

<div align="center">

Built by **[Abdulrehman Satkut](https://github.com/Abdulrehman1978)** · Kubernetes · GitOps · Self-Healing ML Systems

</div>
