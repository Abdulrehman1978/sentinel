# Phase 0 Learning Guide: Platform Foundations & MLOps Governance

## 1. Key Concepts Used

### Reproducible Python Environments via `uv`
Traditional Python dependency management tools often struggle with slow resolution times, environment drift between developer machines and CI, and platform-specific wheel discrepancies. `uv` is a high-performance Python package resolver and environment manager written in Rust. It utilizes a unified `pyproject.toml` and generates a cryptographically deterministic `uv.lock`. In CI, running `uv sync --locked` guarantees that the environment built in GitHub Actions matches the developer's workstation byte-for-byte, failing immediately if the lockfile has not been committed.

**Important distinction for interviews:** `uv` provides *environment and dependency reproducibility*. It does *not* eliminate train-serve skew. Train-serve skew is eliminated by the monorepo's shared `pipelines/features/` package.

### Monorepo Architecture for ML Platforms & Train-Serve Skew Prevention
Separating ML training code and real-time serving code into distinct git repositories often results in "train-serve skew" — a critical failure mode where feature calculation logic diverges between offline feature pipelines and online APIs. Sentinel uses a monorepo structure where shared feature engineering logic resides in `pipelines/features/` and is imported directly by both offline training jobs and the FastAPI inference service. This architectural pattern guarantees identical feature calculation in both environments.

### Shift-Left Governance & Architecture Decision Records (ADRs)
Technical debt accumulates rapidly when architectural decisions are undocumented. ADRs capture the context, trade-offs, and consequences of choices (like choosing Apache Airflow with LocalExecutor over Prefect) at the moment they are made. Combined with pre-commit hooks (Ruff, Mypy, Gitleaks) and a standardized doctor script, quality gates catch configuration drift before code reaches production branches.

---

## 2. Why These Concepts Matter

In production ML engineering, the model is only a small fraction of the total system. The supporting infrastructure — data validation, continuous integration, dependency locking, and automated delivery — determines whether a model operates safely. Establishing deterministic tooling in Phase 0 prevents subtle, hard-to-diagnose bugs during multi-service integration in later phases.

---

## 3. Five Likely Interview Questions & Model Answers

### Q1: Why pin Python dependencies with `uv.lock` instead of using a loose `requirements.txt`?
**Answer:** A loose `requirements.txt` with unpinned transitive dependencies allows breaking upstream releases to enter the build unpredictably. `uv.lock` records the exact version and checksum of every direct and transitive dependency across platforms. Enforcing `uv sync --locked` in CI ensures that builds are completely reproducible, preventing the classic "works on my machine" failure mode.

### Q2: What is train-serve feature skew, and what mechanism eliminates it?
**Answer:** Train-serve feature skew occurs when features are computed differently during offline batch model training compared to online real-time inference. For example, if training computes balance ratios with one formula and serving re-implements it slightly differently in Python or SQL, the model receives out-of-distribution inputs. The shared `pipelines/features/` package in our monorepo eliminates this skew by ensuring both training and serving execute the exact same Python transformation code. `uv` complements this by providing deterministic environments, but the shared package architecture is what guarantees algorithmic feature parity.

### Q3: Why did you choose Apache Airflow for orchestration while working under workstation memory constraints?
**Answer:** Apache Airflow is the standard orchestrator in enterprise data and MLOps platforms, offering mature scheduling, failure callbacks, and task dependency management. While Airflow can be resource-intensive, we configure it with `LocalExecutor`, disabling example DAGs and background telemetry to maintain a lean profile suitable for local kind testing. Furthermore, in ADR-0004 we established an explicit evaluation gate in Phase 5: we will benchmark its memory consumption under load, retaining Prefect as an approved lightweight fallback.

### Q4: Why run automated checks like `make doctor` before running tests or provisioning clusters?
**Answer:** Environment pre-flight checks save developer time and prevent confusing downstream errors. `scripts/doctor.sh` verifies tool existence (GNU Make, Git, uv, Docker), inspects host memory availability against cluster minimums, and checks Docker daemon connectivity. Catching missing prerequisites upfront provides clear remediation hints rather than cryptic build failures later.

### Q5: What is the purpose of committing Architecture Decision Records (ADRs) into the codebase?
**Answer:** ADRs provide an immutable, version-controlled audit trail of architectural choices. They document why specific tools were selected, which alternatives were considered and rejected, and what trade-offs were accepted. For new team members and technical interviewers, ADRs explain the engineering intent behind the code.
