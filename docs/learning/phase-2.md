# Sentinel Learning Guide — Phase 2: Production Inference Service & Resilience

## Core Concepts & Architectural Principles

### 1. Decoupled Prediction Logging & The Drop-and-Count Pattern
- **The Core Problem in Real-Time Inference**: In production payment authorization, an API must return a fraud decision within tight latency budgets (e.g. $< 15\text{ ms}$). However, MLOps monitoring requires logging raw request features, model versions, scores, thresholds, and latencies for drift detection, compliance, and delayed label joining.
- **Why Synchronous Database Writes Are Dangerous**: If the API awaits an `INSERT` into PostgreSQL on every request, database latency spikes, table lock contention, or connection pool exhaustion will directly inflate payment latency and fail checkout transactions.
- **The Sentinel Solution**:
  1. Requests enqueue log payloads into an in-memory bounded queue (`asyncio.Queue`, capacity 5,000) using non-blocking `put_nowait()`.
  2. If the queue is saturated, `QueueFull` is caught, `sentinel_predictions_logging_dropped_total` is incremented, and the transaction returns successfully to the client without stalling.
  3. A background task continuously gathers batches of records (up to 100 records or 500 ms) and executes bulk parameterized inserts using `asyncpg.executemany()`.
  4. On graceful SIGTERM shutdown, buffered records are flushed before termination.

### 2. Dynamic Model Loading by Semantic Alias & Last-Known-Good Fallback
- **Semantic Aliases (`champion`, `challenger`)**: Instead of hardcoding model run IDs or filesystem paths in service config or container images, Sentinel connects to the MLflow Model Registry and resolves the current `champion` alias.
- **Dynamic Parameter Retrieval**: Metadata tags (`git_sha`, `holdout_hash`) and validation-derived parameters (`val_optimal_threshold`) are read directly from the MLflow run entity at startup or reload. The API never relies on hardcoded decision thresholds.
- **Safe Hot-Reloading (`/v1/model/reload`)**: When an automated retraining DAG promotes a new candidate, it triggers the API's reload endpoint. The service loads the new candidate, executes an end-to-end warm-up inference pass, and only swaps the active pointer if warmup succeeds. If deserialization or warmup fails, the reload is rejected, Prometheus error metrics are incremented, and the **Last-Known-Good (LKG)** model remains in service without a single dropped transaction.

### 3. Startup Resilience & Exponential Retry Backoff
- In container orchestrators like Kubernetes, dependent services (MLflow tracking server, PostgreSQL, MinIO) may start concurrently or recover at differing rates.
- Rather than entering a crash loop (`CrashLoopBackOff`), the `ModelManager` implements configurable exponential backoff (`mlflow_max_retries=5`, `mlflow_retry_backoff_base=1.0s`):
  $$\text{backoff}(k) = \text{base} \times 2^{k-1}$$
- The service reports `healthz=200` (process alive) while waiting for dependencies, but keeps `readyz=503` (not ready) until the champion model is fully loaded and warmed up, preventing the ingress controller from routing traffic to an unready pod.

### 4. Input Validation & RFC 7807 Problem Details
- All API inputs are validated using Pydantic v2 with `extra="forbid"`, preventing silent acceptance of unrecognized or injected attributes.
- Numerical bounds are strictly enforced (`step >= 1`, `amount > 0.0`, `oldbalanceOrg >= 0.0`).
- Error responses strictly follow the RFC 7807 Problem Details specification (`{"type": "...", "title": "Request Validation Error", "status": 422, "invalid_params": [...]}`), providing standard machine-readable diagnostics for client integrators.

### 5. Shadow Evaluation Mode (Canary & Drift Precursor)
- **Zero Impact on Client SLA**: When a candidate or challenger model is staged in the registry under the `challenger` alias, the inference service automatically loads it into memory alongside the champion.
- **Dual Inference Execution**: The request is scored by both the active `champion` and the passive `challenger`. The champion score dictates the transaction authorization decision returned to the client, while both champion and challenger predictions are synchronously attached to the log payload (`shadow_score`, `shadow_decision`) and persisted to PostgreSQL.
- **Why Shadow Mode Matters**: It allows data science and platform teams to evaluate challenger performance and latency on real live production transaction distributions without exposing users to potential false positives or model degradation.

### 6. Model Provenance & Supply Chain Attack Surface Reduction
- **Dirty-Tree Registration Guard**: To guarantee complete reproducibility, the training pipeline runs `git status --porcelain`. If any uncommitted changes exist in the working directory, the script refuses champion registration (`RuntimeError`). Every registered model in MLflow is immutably tagged with `git_sha` and `git_dirty=false`.
- **Zero Application CVEs**: Build and packaging tooling (`wheel`, `pip`, `setuptools`) and default system site-packages are purged from the runtime container image in the multi-stage Docker build, reducing the Trivy scanner attack surface to 0 Python CVEs.

---

## 7 Likely Technical Interview Questions & Defensible Answers

### Q1: "Why did you choose an asynchronous in-memory queue over writing prediction logs directly to the database or using Kafka?"
**Answer:**
> *"In a real-time fraud scoring API, customer authorization latency is critical ($<15\text{ ms}$). Synchronous database writes couple transaction latency directly to PostgreSQL connection pool contention and disk I/O, meaning a database slowdown could stall checkouts. We chose an asynchronous bounded queue with an explicit drop-and-count backpressure policy. Prediction scoring takes under 1 ms, and log records are flushed in batches via `asyncpg`. While Kafka is the gold standard in massive enterprise deployments, running Kafka brokers and Zookeeper/KRaft on a developer laptop (~16 GB RAM) would consume 2–3 GB RAM just for messaging. Our bounded queue achieves high batch throughput with $<10\text{ MB}$ memory footprint, while tracking any dropped logs via `sentinel_predictions_logging_dropped_total` in Prometheus."*

### Q2: "How does the Inference API handle zero-downtime model promotion and protect against corrupted candidate models?"
**Answer:**
> *"We decouple model deployment from container deployment using MLflow's semantic model aliases (`champion`). The API queries MLflow at runtime to resolve the active champion version and its validation-tuned threshold. When a new model is promoted, we hit `/v1/model/reload`. The API loads the candidate model into a temporary reference and runs a synthetic warm-up inference pass. Only if deserialization and warmup succeed do we atomically swap the active model pointer. If the candidate artifact is corrupted or incompatible, the service catches the exception, increments an error counter, and preserves the active Last-Known-Good model. The pod never crashes and client traffic is completely uninterrupted."*

### Q3: "What happens if MLflow is temporarily down when the inference API pod boots up?"
**Answer:**
> *"The API implements startup resilience using exponential retry backoff. When initializing the `ModelManager`, it attempts to contact MLflow up to 5 times with backoff ($1\text{s}, 2\text{s}, 4\text{s}, \dots$). Crucially, we separate Kubernetes liveness (`/healthz`) and readiness (`/readyz`) probes. During retries, `/healthz` returns HTTP 200 so Kubernetes does not prematurely kill the container, while `/readyz` returns HTTP 503 so the service mesh or ingress controller does not route customer traffic until the model is loaded and warmed up."*

### Q4: "Why do you enforce `extra='forbid'` and RFC 7807 Problem Details on your prediction request schemas?"
**Answer:**
> *"In financial APIs, allowing extra or unrecognized fields can mask upstream serialization bugs (such as misspelled column names) or inadvertently process unvalidated payloads. `extra='forbid'` ensures that any payload deviating from our data contract is rejected immediately at the gateway layer before reaching feature computation. We use RFC 7807 Problem Details because it is the modern HTTP standard for API error reporting, returning structured fields (`title`, `status`, `detail`, `invalid_params`) that client SDKs can parse deterministically rather than scraping arbitrary error strings."*

### Q5: "How does the API prevent training-serving skew when scoring individual transactions in real-time?"
**Answer:**
> *"We maintain a single canonical feature engineering package in `pipelines/features/engineering.py` that is imported directly by both our offline training pipeline and our online FastAPI service. The inference API calls `compute_features_single(dict)`, which executes the identical mathematical transformations, ratio calculations, and error-flag heuristics as the batch `compute_features_df(df)` function used during training. We enforce this contract with automated regression skew tests (`tests/skew/test_skew.py`) that pass transactions through both paths and assert that feature vectors match within a numerical tolerance of $10^{-5}$."*

### Q6: "How does your shadow evaluation mode work in production and what are its trade-offs?"
**Answer:**
> *"When a candidate or challenger model is registered in MLflow under the `challenger` alias, the inference service automatically loads it into memory alongside the champion. Every incoming transaction is scored by both models in the same request context. Crucially, the transaction authorization decision and HTTP response returned to the customer are governed strictly by the champion model, preserving user experience and latency SLAs. Simultaneously, the challenger prediction (`shadow_score`, `shadow_decision`, `shadow_version`) is asynchronously persisted alongside the champion record in PostgreSQL. The trade-off is double the CPU inference cost per pod, but it provides continuous, risk-free validation on real-world traffic before canary routing or traffic shifting in Argo Rollouts."*

### Q7: "Why did you purge system site-packages from the container image and how do you handle CVE exceptions?"
**Answer:**
> *"Standard base images like `python:3.11-slim` bundle system packaging tooling (`pip`, `wheel`, `setuptools`) under `/usr/local/lib/python3.11/site-packages/`, which frequently introduce known vulnerabilities (such as CVE-2026-24049 in `wheel`). Because our production container runs within an isolated, self-contained virtualenv (`/app/.venv`) created by `uv`, those system build utilities are completely redundant at runtime. Purging them during the multi-stage Docker build brings application-level Python vulnerabilities in Trivy to zero. For remaining unpatched Debian operating system packages with no upstream fix available, we document each one in `docs/SECURITY_EXCEPTIONS.md` with compensating controls (unprivileged UID 10001, no shell ingress, dropped capabilities) and a mandatory 90-day review schedule."*
