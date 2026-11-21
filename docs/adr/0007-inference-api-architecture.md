# ADR 0007: Inference API Architecture & Decoupled Prediction Logging

## Status

Accepted

## Context

The Sentinel inference service (`services/inference-api`) is the high-throughput, low-latency transaction scoring engine in the Sentinel self-healing ML delivery platform. In real-time financial fraud detection, incoming payment and transfer transactions must be evaluated against strict latency budgets (design target $<15\text{ ms}$ for single transaction scoring, $p95 < 100\text{ ms}$ under load).

Simultaneously, the platform has several critical operational requirements:
1. **Model Freshness & Progressive Delivery**: Models must be loaded dynamically from the MLflow model registry using semantic aliases (`champion`, `challenger`) so that continuous retraining DAGs and Argo Rollouts can promote new models without requiring service code redeployment or container rebuilds.
2. **Resilience to Transient Outages**: During initial startup or container recreation, MLflow or MinIO might take seconds to become healthy. The service must not crash loop aggressively, but should retry with exponential backoff.
3. **Safe Hot-Reloading & Last-Known-Good (LKG) Invariant**: If a candidate model artifact is corrupt, unpicklable, or incompatible at reload time, the running pod must **never crash or degrade active traffic**. It must reject the reload, emit an alert metric, and retain the active Last-Known-Good model.
4. **Decoupled Prediction Logging**: Every raw request, model prediction score, threshold, decision, latency, and model run ID must be persisted to the PostgreSQL `prediction_logs` table to enable downstream drift detection (Phase 3) and delayed ground-truth labeling. However, database write latency, lock contention, or temporary database saturation must **never block or fail real-time fraud scoring**.
5. **Security & Least Privilege**: The container must run as an unprivileged, non-root user (UID 10001) with strict payload size limits and rate limiting to prevent denial-of-service.

## Options Considered

### Option 1: Synchronous Database Logging Inside the Request/Response Cycle
- **Description**: Each `/v1/predict` HTTP handler executes an `INSERT INTO prediction_logs` query before returning the JSON response to the client.
- **Pros**: Direct transactional consistency; if the HTTP response succeeds, the database log is guaranteed written.
- **Cons**: Latency amplification. PostgreSQL round-trip latency (1–15 ms) is directly added to every single transaction check. A database failover, connection exhaustion, or high load will immediately cascade and fail client payment requests. In real-time authorization systems, blocking on secondary analytics logging violates core reliability principles.

### Option 2: Kafka / RabbitMQ Streaming Ingestion
- **Description**: The API writes prediction logs to a message broker (Kafka topic), and a separate consumer worker writes them to PostgreSQL.
- **Pros**: Highly scalable and durable decoupling.
- **Cons**: High operational overhead and memory consumption for a local developer environment. Running a multi-broker Kafka cluster, Zookeeper/KRaft, and consumer pods on a developer laptop (~16 GB RAM) would consume 2–3 GB RAM alone, conflicting with the Sentinel resource budget.

### Option 3: In-Memory Bounded Queue with Non-Blocking Drop-and-Count Policy and Batch Async Writer (Selected)
- **Description**: The API uses an in-memory bounded `asyncio.Queue` (default capacity 5,000 items) and a persistent `asyncpg` connection pool. The HTTP handler enqueues the prediction log using `queue.put_nowait()`. A background asynchronous task drains records in batches (e.g. 100 records or every 500 ms) and performs bulk parameterized inserts into PostgreSQL.
- **Backpressure Policy**: If the queue fills up (due to database stalling or prolonged query lock contention), `queue.put_nowait()` raises `QueueFull`. Instead of failing the transaction, the API increments `sentinel_predictions_logging_dropped_total` in Prometheus, logs a warning, and returns the authorization decision cleanly. On graceful SIGTERM shutdown, the queue flushes remaining records to the database.
- **Pros**: Zero latency impact on client transactions ($<0.1\text{ ms}$ enqueue time); lightweight memory footprint ($<10\text{ MB}$ queue buffer); full batch insert efficiency ($10\times$ fewer round-trips to Postgres); clear observability into dropped records under stress.
- **Cons**: Risk of log loss under sudden catastrophic container termination (e.g. `kill -9` or OOM kill). Acceptable tradeoff for an inference analytics log as long as it is tracked in Prometheus and documented in SLOs.

## Decision

We chose **Option 3: FastAPI with an In-Memory Bounded Queue and AsyncPG Batch Worker**, paired with:
1. **Dynamic Model Management via `src.model_manager.ModelManager`**:
   - Queries MLflow tracking server using MLflow Client by model alias (`champion`).
   - Retrieves model run tags (`holdout_hash`, `git_sha`) and validation parameters (`val_optimal_threshold`).
   - Implements multi-flavor artifact deserialization (XGBoost, LightGBM, Scikit-Learn, PyFunc).
   - Executes warm-up inference pass before exposing `readyz=True`.
   - Supports atomic `/v1/model/reload` with strict Last-Known-Good (LKG) fallback: if the new artifact fails warmup or validation, the previous model is retained and status remains healthy.
2. **Strict Request Validation**:
   - Pydantic v2 `TransactionInput` with `extra="forbid"` and explicit bounds checking (`step >= 1`, `amount > 0.0`, `oldbalanceOrg >= 0.0`).
   - RFC 7807 Problem Details for all validation and HTTP error responses.
3. **Container Security & Resource Bounds**:
   - Multi-stage Dockerfile based on `python:3.11-slim`.
   - Dedicated non-root user `sentinel:sentinel` (UID/GID 10001).
   - Healthcheck probe on `/healthz`.
   - Explicit memory limit pinned at 512 MB in `docker-compose.yml` and Kubernetes manifests.

## Plain-English Explanation (Interview Summary)

In a high-throughput payment system, customer transactions must never fail or stall because an audit logging database is slow. We architected the Sentinel Inference API using FastAPI with an asynchronous, bounded in-memory buffer. Prediction requests score fraud instantly and hand off logging data to a background queue without waiting for the database. If Postgres slows down or the queue hits its limit, the service intentionally drops and counts the log in Prometheus metrics while keeping customer checkout latency lightning-fast. Furthermore, models are loaded dynamically from MLflow by alias with a last-known-good fallback: if an automated retraining pipeline produces a corrupted model artifact, the running service detects the failure during warmup, maintains the healthy active model, and avoids taking down payment authorization traffic.

## Consequences

### Positive
- **Guaranteed Fast Response**: Scoring latency is completely insulated from database lock contention and network hiccups.
- **Resilience**: Zero-downtime hot reloads and startup retry backoff prevent crash-looping when dependent services restart.
- **Auditable Quality**: The exact model version, MLflow run ID, git commit SHA, decision threshold, and holdout data hash are attached to every prediction log and served via `/v1/model`.

### Negative & Mitigations
- **Potential Log Loss Under OOM Kill**: If the container is forcefully killed, up to 5,000 enqueued records could be lost before flush.
  - *Mitigation*: Graceful shutdown drains the queue on SIGTERM; `SENTINEL_QUEUE_FLUSH_INTERVAL_SECONDS` is set to 0.5s, minimizing unwritten records to at most 500 ms worth of traffic; queue depth is monitored via `sentinel_prediction_queue_depth`.
