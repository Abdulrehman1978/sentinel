# Sentinel Phase 3: CI/CD Pipeline & Supply Chain Security

## 1. Concepts Used & Architectural Overview

Phase 3 implements an enterprise-grade, shift-left Continuous Integration (CI) and automated delivery pipeline for Sentinel. A production MLOps platform must guarantee that no code reaching the main branch or deployment registry can regress model inference contracts, introduce security vulnerabilities, leak API credentials, or break runtime database persistence.

### 1.1 The Multi-Stage CI Pipeline Architecture
Rather than executing all checks in a monolithic sequential script, the GitHub Actions pipeline is structured as an asynchronous fan-out/fan-in Directed Acyclic Graph (DAG):

```
                       ┌──────────────────────┐
                       │     Pull Request     │
                       └──────────┬───────────┘
                                  │
         ┌────────────────────────┼────────────────────────┬────────────────────────┐
         ▼                        ▼                        ▼                        ▼
┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐
│  Lint & Types    │    │   Unit & Skew    │    │ PostgreSQL Live  │    │  Secret & IaC    │
│  (Ruff & Mypy)   │    │  (Pytest Suite)  │    │ (Container Test) │    │(Gitleaks/Checkov)│
└────────┬─────────┘    └────────┬─────────┘    └────────┬─────────┘    └────────┬─────────┘
         │                       │                       │                       │
         └───────────────────────┼───────────────────────┴───────────────────────┘
                                 │ ALL 4 MUST PASS (fan-in gate)
                                 ▼
                     ┌────────────────────────┐
                     │ Container Build (uv)   │
                     └──────────┬─────────────┘
                                │
                                ▼
                     ┌────────────────────────┐
                     │ Trivy Vulnerability    │
                     │ Scan (0 High/Critical) │
                     └──────────┬─────────────┘
                                │
                                ▼
                     ┌────────────────────────┐
                     │ Syft SBOM Generation   │
                     │ (SPDX-JSON Artifact)   │
                     └──────────┬─────────────┘
                                │
                                ▼
                     ┌────────────────────────┐
                     │ Container Smoke Test   │
                     │ (30s Liveness Polling) │
                     └──────────┬─────────────┘
                                │
                                ▼
                     ┌────────────────────────┐
                     │ Immutable Push to GHCR │
                     │ (Tagged by Git SHA)    │
                     └────────────────────────┘
```

---

## 2. Shift-Left Security & Supply Chain Hardening

### 2.1 Action Pinning by Immutable Commit SHA
- **The Threat**: Compromised action tags or upstream malicious releases (e.g., Codecov bash uploader breach) can execute arbitrary code inside runner environments, leaking secrets and CI tokens.
- **The Mitigation**: All third-party GitHub Actions are pinned to full 40-character commit SHAs with inline human-readable version comments:
  ```yaml
  uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
  uses: astral-sh/setup-uv@1db35dd8eee11c5894872e0b383ae6c406cf738d # v10.4.0
  uses: docker/build-push-action@471d1dc4e07e5cdedd4c2171150001c434f0b7a4 # v6.15.0
  ```

### 2.2 Shift-Left Secret Detection (Gitleaks)
- **Engine**: Gitleaks `v8.30.1` binary executed directly in runner.
- **Scope**: Scans all repository commits, pull request deltas, and configuration files for credentials, high-entropy tokens, AWS keys, and private keys.
- **Policy**: Fails immediately upon detecting unredacted secrets.

### 2.3 Infrastructure-as-Code Static Security (Checkov)
- **Engine**: Bridgecrew Checkov `3.4.6`.
- **Scope**: Evaluates Dockerfiles and GitHub Actions workflow definitions against Center for Internet Security (CIS) benchmarks.
- **Policy**: Fails on insecure root execution (`CKV_DOCKER_8`, `CKV_DOCKER_3`), unpinned base images, or improper permissions.

### 2.4 Container Vulnerability Scanning (Trivy)
- **Engine**: Aqua Security Trivy `v0.76.2`.
- **Scope**: Scans OS packages and application dependencies.
- **Threshold**: Exits with code 1 on any unvetted `HIGH` or `CRITICAL` severity vulnerability. Unfixable upstream base distribution bugs are formally audited, justified, and tracked in `.trivyignore` and `docs/SECURITY_EXCEPTIONS.md`.

### 2.5 Software Bill of Materials (SBOM) with Syft
- **Engine**: Anchore Syft `v1.57.2`.
- **Format**: Standardized SPDX 2.3 JSON (`sentinel-inference-api-sbom.spdx.json`).
- **Storage**: Uploaded as an immutable workflow artifact for auditability and compliance.

---

## 3. Real Integration Testing vs Synthetic Mocking

Mocking database drivers in unit tests only validates application code assumptions; it fails to catch real driver incompatibilities, syntax errors in SQL migration scripts, constraint violations, or race conditions.

In Sentinel's CI:
1. **GitHub Actions Service Container**: Launches a real `postgres:16-alpine` database service with healthy TCP health checks (`pg_isready`).
2. **Schema Migration Execution**: Runs Alembic migrations (`alembic upgrade head`) directly against the live PostgreSQL instance.
3. **End-to-End Persistence Verification**: Exercises `AsyncPredictionLogger` under realistic load, inserting records and querying PostgreSQL with SQL joins to assert data integrity.

---

## 4. Production Runner Reliability & ASGI Liveness

### 4.1 GitHub Runner Disk Space Management
GitHub-hosted `ubuntu-24.04` runners allocate only ~14 GB of usable free disk space due to 60 GB of pre-installed toolkits (.NET, Android SDK, Haskell). Multi-stage container builds and vulnerability scans unpack several gigabytes of layers, triggering `no space left on device` failures.
- **Solution**: The workflow runs a dedicated cleanup step purging `/usr/local/lib/android` and `/usr/share/dotnet`, instantly reclaiming ~35 GB of disk before build execution.

### 4.2 Non-Blocking Lifespan Startup & Decoupled Liveness
In FastAPI/Starlette applications, the server socket does not accept incoming HTTP traffic until the `lifespan` context manager reaches `yield`.
- If synchronous connections to MLflow or PostgreSQL stall or retry during lifespan initialization, Uvicorn refuses TCP connections, causing Kubernetes liveness probes and CI smoke tests to fail with `Connection reset by peer`.
- **Solution**: Model loading and database reconnection are decoupled into background asynchronous tasks with strict short timeouts (`asyncio.wait_for(..., timeout=2.0)`). This allows the application to reach `yield` and start serving `/healthz` in < 50ms, while `/readyz` accurately reflects downstream model readiness.

---

## 5. Technical Interview Questions & Defensible Answers

### Q1: Why pin GitHub Actions by 40-character commit SHA instead of semantic version tags?
> **Answer**: Git tags are mutable pointers that can be moved or deleted at any time by repository maintainers or attackers who compromise maintainer accounts. If an attacker pushes malicious code to a tag like `@v3`, any workflow consuming that tag executes the compromise without developer intervention. Panning by full 40-character commit SHA creates an immutable cryptographic guarantee of the exact code executed. Inline comments (`# v4.2.2`) preserve human readability and allow automated tools like Dependabot to open PRs when new releases appear.

### Q2: What is the purpose of generating an SPDX SBOM in CI, and how does it fit into the software supply chain?
> **Answer**: A Software Bill of Materials (SBOM) is an authoritative, machine-readable inventory of all third-party libraries, OS packages, and dependencies compiled into a container image. Generating an SPDX-format SBOM using Syft creates an immutable artifact linked to the exact git commit SHA. If a zero-day vulnerability (such as Log4j) is discovered in the future, security teams can query their central SBOM repository to immediately identify affected deployed images without having to re-scan or rebuild legacy containers.

### Q3: Why run PostgreSQL as a live service container in CI instead of mocking the database driver in unit tests?
> **Answer**: Mocking `asyncpg` or SQLAlchemy verifies that our application calls expected Python methods, but it cannot verify whether the generated SQL syntax is valid, whether column constraints (foreign keys, nullability, unique indexes) hold, or whether connection pool timeouts behave properly under latency. Running live PostgreSQL containers validates database schema migrations (`alembic upgrade head`) and transaction isolation against the identical database engine used in production.

### Q4: How do you prevent runner disk space exhaustion when building multi-stage Docker images with security scanning in CI?
> **Answer**: Standard GitHub-hosted runners have limited root volume space because of pre-installed development SDKs. We address this through three coordinated controls:
> 1. Setting up `.dockerignore` to prevent uploading training datasets, virtual environments, and caches into the Docker build context.
> 2. Running an automated runner cleanup step that removes unused tooling (`/usr/local/lib/android`, `/usr/share/dotnet`), reclaiming over 35 GB of free space.
> 3. Using multi-stage Docker builds where compiler tools and build dependencies are isolated in the `builder` stage and discarded from the final lightweight `runtime` stage.

### Q5: How does Sentinel's Inference API guarantee low-latency serving even if the prediction logging database becomes unreachable?
> **Answer**: Prediction logging is decoupled from the synchronous HTTP request/response cycle using an asynchronous bounded queue with a drop-and-count backpressure policy. When a transaction prediction is generated, the record is placed on an in-memory queue (`put_nowait`). A background worker drains the queue in batches and bulk-inserts them into PostgreSQL. If PostgreSQL is offline or the queue reaches its 5,000-item buffer capacity, incoming log records are safely dropped and increment a Prometheus counter (`sentinel_predictions_logging_dropped_total`) rather than blocking or failing transaction authorization.
