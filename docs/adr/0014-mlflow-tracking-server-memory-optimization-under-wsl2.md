# ADR 0014: MLflow 3.x Tracking Server Memory Optimization under Resource Constraints

## Context
During the deployment of MLflow Tracking Server (`v3.18.0`) in Kubernetes (`sentinel-mlops`), the pod was repeatedly killed by the Linux cgroup OOM killer with exit code 137 (`OOMKilled`), even after memory limits were raised from 384 MiB to 1536 MiB.

Kernel diagnostic analysis (`dmesg` / cgroup memory introspection) revealed two distinct root causes:
1. **Default Gunicorn/Uvicorn Worker Scaling**:
   By default, `mlflow server` scales worker processes proportionally to host vCPU count (`(2 * CPU) + 1`). On a host with 4-8 logical CPUs, MLflow spawns 9 worker processes at startup, each consuming 150-180 MB RSS, immediately exceeding 1.2 GB RAM before receiving a single request.
2. **Background Huey Task Execution Engine**:
   In MLflow 3.x, an asynchronous job runner (`mlflow.server.jobs._job_runner`) is enabled by default (`MLFLOW_SERVER_ENABLE_JOB_EXECUTION: "true"`). This runner spawns multiple Huey consumer processes (`huey.bin.huey_consumer`) with worker flags `-w 10`, `-w 5`, and `-w 2` to handle asynchronous evaluation tasks and periodic database rollups. Each spawned consumer process forks its own Python interpreter and loads internal libraries, creating 10+ concurrent processes that consume an additional 1.4 GB of resident memory.

Because Sentinel uses MLflow strictly as an artifact and metadata tracking server (with model training and offline validation executed outside the server process via Airflow/pipelines), running background Huey job runners inside the tracking pod is completely redundant and causes fatal OOM restarts.

## Decision
1. **Disable Background Job Execution**:
   Set `MLFLOW_SERVER_ENABLE_JOB_EXECUTION: "false"` in the MLflow deployment environment variables. This prevents MLflow from launching `mlflow.server.jobs._job_runner` and Huey consumers.
2. **Pin Single Worker Concurrency**:
   Pass `--workers 1` to the `mlflow server` command line to ensure only a single Uvicorn/FastAPI process serves HTTP requests.
3. **Stream Artifacts Directly to Object Storage**:
   Omit `--artifacts-destination` from the server arguments, configuring `--default-artifact-root s3://sentinel-mlflow/`. Clients (training pipeline and inference API) upload and download artifacts directly from MinIO using S3 credentials rather than buffering multi-megabyte model files in the tracking server's RAM.
4. **Enforce Right-Sized Resource Limits**:
   - `requests.memory: 256Mi`, `requests.cpu: 100m`
   - `limits.memory: 1024Mi`, `limits.cpu: 500m`

Under this configuration, MLflow resident memory drops from >1.5 GB (OOM failure) to a stable ~250 MB RSS with zero restarts.

## Plain-English Explanation
In MLflow 3, the server tries to act like a background job queue by default, spawning 10 extra background worker processes that hog over 1.5 GB of RAM and get killed by the Linux memory manager. In our platform, MLflow is only used to record metrics, tags, and model versions—we don't need it executing background tasks. By setting `MLFLOW_SERVER_ENABLE_JOB_EXECUTION=false` and restricting the server to a single worker, we slashed its memory consumption from 1,500 MB to 250 MB while keeping 100% of its tracking and registry capabilities intact.

## Consequences
### Positive
- Stability: Completely eliminates `OOMKilled` (exit code 137) container terminations.
- Memory efficiency: Reduces resident memory footprint by over 80% (~250 MB vs >1.5 GB).
- Fast cold starts: The server starts up and becomes ready in <10 seconds.

### Negative / Trade-offs
- In-server job execution disabled: Background asynchronous evaluations cannot be queued through the MLflow REST API directly; all pipeline workloads must be orchestrated externally (which Sentinel already does via pipelines/Airflow).
