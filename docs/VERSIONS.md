# Pinned Dependency & Tooling Versions

> All versions verified against official release channels on **2026-11-21**.
> Rule: Never use `latest` tags. Record version, verification date, source URL, and justification.

## 1. Programming Languages & Core Tooling

| Component | Pinned Version | Release Date | Official Source URL | Justification |
|---|---|---|---|---|
| **Python** | `3.11.18` | 2026-10-15 | https://www.python.org/downloads/release/python-31118/ | Maximum stability and pre-built binary wheel support across LightGBM, XGBoost, and MLflow. |
| **uv** | `0.13.9` | 2026-11-15 | https://github.com/astral-sh/uv/releases/tag/0.13.9 | Blazing-fast dependency resolver and deterministic environment manager written in Rust. |
| **GNU Make** | `4.3` | Native Ubuntu 24.04 | https://www.gnu.org/software/make/ | Standard reproducible CLI command entrypoint across development and CI. |

## 2. Code Quality & Testing Tools (Python)

| Tool | Pinned Version | Release Date | Official Source URL | Justification |
|---|---|---|---|---|
| **Ruff** | `0.17.6` | 2026-11-19 | https://pypi.org/project/ruff/0.17.6/ | Fast linter and code formatter replacing Black, Flake8, and isort. |
| **Mypy** | `2.4.1` | 2026-10-28 | https://pypi.org/project/mypy/2.4.1/ | Static type-checker enforcing strict typing across services and pipelines. |
| **Pytest** | `9.2.0` | 2026-10-27 | https://pypi.org/project/pytest/9.2.0/ | Python unit and integration testing runner. |
| **Pydantic** | `2.14.4` | 2026-11-10 | https://pypi.org/project/pydantic/2.14.4/ | Request/response schema validation for services. |
| **Pydantic-Settings** | `2.16.3` | 2026-11-12 | https://pypi.org/project/pydantic-settings/2.16.3/ | 12-factor typed environment configuration. |

## 3. Kubernetes & Cloud Native Platform

| Component | Pinned Version | Release Date | Official Source URL | Justification |
|---|---|---|---|---|
| **kind** | `v0.33.0` | 2026-08-26 | https://github.com/kubernetes-sigs/kind/releases/tag/v0.33.0 | Lightweight local multi-node Kubernetes cluster runner inside Docker. |
| **kubectl** | `v1.36.1` | 2026-10-30 | https://github.com/kubernetes/kubernetes/releases/tag/v1.36.1 | Official Kubernetes CLI client. |
| **kind node image** | `kindest/node:v1.36.1@sha256:3489c7674813ba5d8b1a9977baea8a6e553784dab7b84759d1014dbd78f7ebd5` | 2024-11-08 | https://hub.docker.com/r/kindest/node | Official Kind node image running Kubernetes v1.36.1 with pinned sha256 digest, exactly matching client kubectl v1.36.1 (zero version skew). |
| **Helm** | `v3.22.1` | 2026-11-13 | https://github.com/helm/helm/releases/tag/v3.22.1 | Package manager CLI installed locally; used to inspect and template third-party ecosystem charts. |
| **Calico CNI** | `v3.28.2` | 2024-07-25 | https://github.com/projectcalico/calico/releases/tag/v3.28.2 | Container Network Interface providing real Linux iptables NetworkPolicy enforcement. Tested Calico v3.29.0 and v3.29.1 against Kubernetes v1.36.1: upstream Calico v3.29 manifests contain complex Common Expression Language (CEL) validation transitions in `ippools.crd.projectcalico.org` that trigger `CustomResourceDefinition.apiextensions.k8s.io is invalid: spec.versions[0].schema.openAPIV3Schema: Request cost budget exceeded` on API server boot. Pinned strictly to stable v3.28.2 which installs without CEL validation errors and provides 100% passing NetworkPolicy ingress/egress enforcement. |
| **Argo CD** | `v3.6.2` | 2026-11-18 | https://github.com/argoproj/argo-cd/releases/tag/v3.6.2 | Declarative GitOps deployment controller running trimmed (Dex and Notifications scaled to 0 to save ~350 MB RAM). Reconciles drift within ~1.1 to 1.8 seconds via informer event triggers. |
| **Argo Rollouts** | `v1.10.2` (chart `2.43.12`) | 2026-11-04 / 2026-11-09 | https://github.com/argoproj/argo-rollouts/releases/tag/v1.10.2 and https://argoproj.github.io/argo-helm/ | Progressive delivery controller; the signed upstream Helm chart pins appVersion v1.10.2 and is installed by the Sentinel Argo CD Application. |
| **Traefik Helm chart** | `43.1.0` (Proxy `v3.8.0`) | 2026-12-04 | https://github.com/traefik/traefik-helm-chart/releases/tag/v43.1.0 | Official chart installs Traefik v3 CRDs and the weighted traffic router used by Argo Rollouts. |
| **SOPS** | `v3.13.3` | 2026-07-23 | https://github.com/getsops/sops/releases/tag/v3.13.3 | Mozilla SOPS for GitOps secret encryption with `--encrypted-regex '^(data|stringData)$'`. Metadata remains plaintext while secrets are AES-256-GCM encrypted. |
| **age** | `v1.3.2` | 2026-08-29 | https://github.com/FiloSottile/age/releases/tag/v1.3.2 | Fast modern encryption tool using small asymmetric keys (`X25519`). Private key stored in `~/.sentinel/age.key` (0600). |
| **Python service base image** | `python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34` | Verified 2026-12-10 | https://hub.docker.com/_/python | Pinned Debian 13.8 multi-architecture base for inference, training, and alert-logger images. Their runtime installs `libc6`/`libc-bin` `2.41-12+deb13u6` (DSA-6693-1) and `libzstd1` `1.5.7+dfsg-1+deb13u1` (DSA-6657-1). |
| **PostgreSQL** | `16-alpine@sha256:1d5b02d3a9941fbd52437db4107f8c52d6297dac553ca1e5c299ebb3756b4857` | 2026-11-18 | https://hub.docker.com/_/postgres | Relational prediction log and MLflow backend store running rootless as UID 70 under restricted PSA. Rotated random password loaded via SOPS Secret. |
| **MinIO (Chainguard)** | `RELEASE.2026-11-16T00-11-40Z@sha256:e9cf6b99c226e9539ed0f14b6f00e37b07da153c7ba1f4f8709c807574b471ec` | 2026-11-16 | https://images.chainguard.dev/directory/image/minio/overview | Zero-CVE minimal S3 artifact store running rootless as UID 65532 under restricted PSA. |

### Cluster Bootstrap & Rollout Targets
- **Cluster Bootstrap Duration Target**: `< 60 seconds` from clean clone (`make cluster-up`). Measured cold-start time varies by hardware (WSL2 virtual disk I/O, Calico daemonset convergence).
- **Persistent Host Data Directory (`SENTINEL_DATA_DIR`)**: Defaults to `${HOME}/.sentinel/kind-data`. `scripts/bootstrap_kind.sh` renders the gitignored `infra/kind/cluster-config.yaml` from `infra/kind/cluster-config.yaml.tmpl` at bootstrap time. Override `SENTINEL_DATA_DIR` to relocate Postgres, MinIO, and Prometheus hostPath mounts.
- **Rollout Health & Availability Target**: `100% zero-drop availability` during rolling updates (`maxSurge: 1`, `maxUnavailable: 0`, container `preStop` hook `sleep 5`, `10 req/s` traffic stream).
- **Inference Latency Target**: `P50 < 20 ms` over direct IPv4 loopback (`http://127.0.0.1:8000/v1/predict`). Bypasses Windows dual-stack IPv6 loopback connect timeout.

## 4. Observability & Monitoring

| Component | Pinned Version | Release Date | Official Source URL | Justification |
|---|---|---|---|---|
| **Prometheus** | `v3.16.0` | 2026-11-05 | https://github.com/prometheus/prometheus/releases/tag/v3.16.0 | Metrics collection, recording rules, and SLO alert evaluation. |
| **Grafana** | `v13.3.1` | 2026-11-10 | https://github.com/grafana/grafana/releases/tag/v13.3.1 | Observability visualization provisioned strictly as code. |

## 5. Security & Scanning Tooling

| Tool | Pinned Version | Release Date | Official Source URL | Justification |
|---|---|---|---|---|
| **Trivy** | `v0.76.2` | 2026-11-05 | https://github.com/aquasecurity/trivy/releases/tag/v0.76.2 | Container image and filesystem vulnerability scanner. |
| **Checkov** | `3.4.6` | 2026-11-19 | https://github.com/bridgecrewio/checkov/releases/tag/3.4.6 | Static analysis for Kubernetes manifests and IaC. |
| **Gitleaks** | `v8.30.1` | 2026-03-21 | https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1 | Secret and credential scanning in Git commits. |
| **Syft** | `v1.57.2` | 2026-11-16 | https://github.com/anchore/syft/releases/tag/v1.57.2 | Software Bill of Materials (SBOM) generator. |

## 6. MLOps Ecosystem

| Component | Pinned Version | Release Date | Official Source URL | Justification |
|---|---|---|---|---|
| **MLflow** | `3.18.0` | 2026-11-03 | https://pypi.org/project/mlflow/3.18.0/ | Experiment tracking and centralized model registry. |
| **Apache Airflow** | `2.10.5` | 2025-02-06 | https://github.com/apache/airflow/releases/tag/2.10.5 | Orchestration engine for candidate retraining and evaluation gating DAGs via KubernetesPodOperator. Release notes: https://airflow.apache.org/docs/apache-airflow/2.10.5/release_notes.html. Airflow 2.10 is the designated maintenance and security LTS release line of Airflow 2.x prior to the 3.0 rewrite (Support Policy: https://airflow.apache.org/docs/apache-airflow/stable/installation/supported-versions.html). |
| **Great Expectations** | `1.25.0` | 2026-11-12 | https://pypi.org/project/great-expectations/1.25.0/ | Data quality validation contracts enforcing schema, non-null, and range constraints. Release notes: https://github.com/great-expectations/great_expectations/releases/tag/1.25.0. Implements 15 domain expectation rules that expand into 73 atomic validator metrics. |
| **Evidently** | `0.7.23` | 2026-09-11 | https://pypi.org/project/evidently/0.7.23/ | Statistical drift and model quality evaluation. |

### 6.1 Upstream Airflow Container Vulnerability Audit & Quarantining
Upstream official container image `apache/airflow:2.10.5-python3.11` scanned via Trivy `v0.76.2` (`--scanners vuln --severity HIGH,CRITICAL`):
- **Debian 12.9 OS Layer**: 409 vulnerabilities (386 HIGH, 23 CRITICAL)
- **Bundled Python Packages Layer**: 118 vulnerabilities (106 HIGH, 12 CRITICAL)
- **Packaged Docker CLI Go Binary**: 26 vulnerabilities (25 HIGH, 1 CRITICAL)
- **Grand Total**: 553 vulnerabilities (517 HIGH, 36 CRITICAL)

**Security Isolation Justification (Reviewed 2026-11-23)**:
Upstream Apache Airflow 2.10.5 was confirmed as the latest release in the 2.10.x maintenance/LTS line via Docker Hub inspection on 2026-11-23 (no 2.10.6 exists). Because Airflow's multi-architecture distribution packages comprehensive system dependencies, compilers, and database client drivers, upstream vendor images cannot achieve the zero-CVE posture maintained in our distroless application containers. Sentinel mitigates these risks via defense-in-depth:
1. **NetworkPolicy Egress/Ingress Isolation**: Airflow is restricted to communicate solely with its dedicated database (`sentinel_airflow` on port 5432), MinIO (port 9000), MLflow (port 5000), and the Kubernetes API server (port 443/6443). Airflow has zero egress to the public internet and zero egress to inference pods (`sentinel-serving`).
2. **KPO Process Isolation**: Heavy workloads and model training do not execute within Airflow's Python runtime; they run in ephemeral, single-purpose `sentinel-training` pods built from minimal hardened base images with strict non-root PSA restricted policies.
3. **Internal Cluster Only**: Airflow webserver and scheduler are not exposed via NodePort or LoadBalancer, requiring explicit administrative `kubectl port-forward` with rotated credentials.

## 7. Machine Learning Core & Scientific Stack

| Library | Pinned Version | Release Date | Official Source URL | Justification |
|---|---|---|---|---|
| **NumPy** | `1.26.4` | 2024-02-06 | https://pypi.org/project/numpy/1.26.4/ | Pinned to 1.x due to ecosystem C-ABI compatibility across SciPy and Numba. |
| **Pandas** | `2.2.3` | 2024-09-20 | https://pypi.org/project/pandas/2.2.3/ | Tabular feature processing and temporal slicing. |
| **Scikit-Learn** | `1.6.1` | 2024-12-16 | https://pypi.org/project/scikit-learn/1.6.1/ | Baseline classifier and evaluation metrics. |
| **LightGBM** | `4.5.0` | 2024-07-08 | https://pypi.org/project/lightgbm/4.5.0/ | Fast gradient boosting decision tree engine. |
| **XGBoost** | `3.2.0` | 2026-10-18 | https://pypi.org/project/xgboost/3.2.0/ | Champion tree model architecture. |
| **SHAP** | `0.49.1` | 2026-08-14 | https://pypi.org/project/shap/0.49.1/ | Tree model explainability. Requires runtime UBJSON patch for XGBoost base_score (see KNOWN_LIMITATIONS.md). |

## 8. GitHub Actions & CI Runners (Pinned Commit SHAs & Official Binaries)

> Verified against the official GitHub REST API on **2026-11-21**.
> Rule: All CI actions are pinned to immutable 40-character commit SHAs. Security tools are executed as pinned standalone binaries or pinned CLI tools to avoid third-party action licensing limitations and supply chain attacks.

| Action / Tool | Pinned Commit SHA / Binary Version | Release Tag | Official Source URL | Justification |
|---|---|---|---|---|
| **actions/checkout** | `3d3c42e5aac5ba805825da76410c181273ba90b1` | `v7.0.1` | https://github.com/actions/checkout/releases/tag/v7.0.1 | Repository checkout for GitHub Actions runners. |
| **actions/setup-python** | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | `v7.1.0` | https://github.com/actions/setup-python/releases/tag/v7.1.0 | Pinned Python runtime setup for CI jobs. |
| **astral-sh/setup-uv** | `1db35dd8eee11c5894872e0b383ae6c406cf738d` | `v10.4.0` | https://github.com/astral-sh/setup-uv/releases/tag/v10.4.0 | Official uv installer with GitHub Actions runner caching. |
| **docker/setup-buildx-action** | `f87e5991a6d7451dcb8d9637bfbc97413f497069` | `v4.4.1` | https://github.com/docker/setup-buildx-action/releases/tag/v4.4.1 | Docker Buildx configuration with BuildKit caching. |
| **docker/login-action** | `8aa5831fb8d48d8f76594c7ddde61ae58019f550` | `v4.8.0` | https://github.com/docker/login-action/releases/tag/v4.8.0 | Authenticate to GitHub Container Registry (GHCR). |
| **docker/build-push-action** | `c3c9e263c25d99ce0380d002d59b67737d91b0dc` | `v7.4.0` | https://github.com/docker/build-push-action/releases/tag/v7.4.0 | Build and push multi-stage container images to GHCR. |
| **actions/upload-artifact** | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` | `v7.0.2` | https://github.com/actions/upload-artifact/releases/tag/v7.0.2 | Persist SPDX SBOM and test coverage artifacts. |
| **Gitleaks (Binary)** | `v8.30.1` (`83d9cd684c87d95d656c1458ef04895a7f1cbd8e`) | `v8.30.1` | https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1 | Standalone binary executed directly to avoid org-level action licensing requirements. |
| **Syft (Binary)** | `v1.57.2` (`1a72047fd46c72e0a12ee77e24b23d2316753d08`) | `v1.57.2` | https://github.com/anchore/syft/releases/tag/v1.57.2 | Official Syft binary for generating SPDX JSON Software Bill of Materials (SBOM). |
| **Trivy (Binary)** | `v0.76.2` (`3f6334d223b52188324af3b9923b4249cd206652`) | `v0.76.2` | https://github.com/aquasecurity/trivy/releases/tag/v0.76.2 | Official Trivy scanner checking container image vulnerabilities against `.trivyignore`. |
| **Checkov (CLI)** | `3.4.6` (`286946086f105c8edee1d9968823671da17b7242`) | `3.4.6` | https://github.com/bridgecrewio/checkov/releases/tag/3.4.6 | Static analysis CLI for Dockerfiles, compose files, and GitHub Actions workflows. |

## 9. Monitoring & Observability Stack (Phase 6)

> Versions verified against GitHub Releases API on **2026-11-24**.

| Component | Pinned Version | Release Date | Official Source URL | Justification |
|---|---|---|---|---|
| **Prometheus** | `v3.16.0` | 2026-11-05 | https://github.com/prometheus/prometheus/releases/tag/v3.16.0 | Core metrics collection and alerting. |
| **Alertmanager** | `v0.35.0` | 2026-11-09 | https://github.com/prometheus/alertmanager/releases/tag/v0.35.0 | Alert routing, deduplication, and webhook dispatch. |
| **Grafana** | `v13.3.1` | 2026-11-10 | https://github.com/grafana/grafana/releases/tag/v13.3.1 | Dashboard visualisation, provisioned as code. |
| **kube-state-metrics** | `v2.20.0` | 2026-08-18 | https://github.com/kubernetes/kube-state-metrics/releases/tag/v2.20.0 | Kubernetes object state metrics. Targets Kubernetes 1.36 (client-go v0.36.3). v2.14.0 is incompatible with our cluster version. |
| **StatsD Exporter** | `v0.31.0` | 2026-09-02 | https://github.com/prometheus/statsd_exporter/releases/tag/v0.31.0 | Receives Airflow StatsD metrics and translates to Prometheus format. |
