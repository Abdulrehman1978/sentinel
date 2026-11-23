# Sentinel Platform — Learning Notes: Phase 5 (Airflow Orchestration, KubernetesPodOperator Isolation, Pure Evaluation Gates & Model Registry)

## 1. Concepts Used & Why They Matter

### KubernetesPodOperator vs. In-Process DAG Execution
- **What it is:** In Apache Airflow, tasks can run in-process using standard operators (e.g. `PythonOperator`, `BashOperator`) or out-of-process via `KubernetesPodOperator` (KPO). KPO provisions an ephemeral pod on the Kubernetes cluster to execute the workload, monitors it, streams its logs back to Airflow, and terminates or preserves the pod upon completion.
- **Why it matters:** Model training on financial datasets like PaySim (6.36 million rows, 470 MiB raw CSV) consumes significant RAM (peaking at ~2.6–3.0 GiB during feature engineering and gradient boosting). Running training inside Airflow's own container process (which is memory-constrained to 768–1024 MiB to keep the developer platform lightweight) guarantees a Linux cgroup Out-Of-Memory (OOM) termination. Because Airflow runs the scheduler and worker in the same pod in single-node configurations, an OOM kill terminates the platform scheduler, corrupts active task heartbeats, and halts all cluster automation. By delegating training to KPO, training pods run with isolated burstable limits (`3072Mi`), ensuring that any OOM condition (`exitCode: 137`) terminates only the disposable candidate pod while the Airflow control plane maintains 100% uptime with zero restarts.

### Pure Evaluation Gates Architecture
- **What it is:** Implementing model validation as a suite of deterministic, pure mathematical functions (`pipelines/evaluation/gates.py`) with zero external network side-effects or mutations.
- **Why it matters:** Production gating logic must be reproducible, unit-testable, and isolated from mutable state. The evaluation gates receive the candidate predictions, champion predictions, ground truth labels, model artifacts, and metadata as inputs, returning an immutable evaluation report with explicit pass/fail outcomes, observed metrics, and diagnostic details. Side-effects (such as setting the `challenger` alias in MLflow or quarantining bad artifacts) are strictly decoupled and executed only when `all_passed == True`.

### Decoupled Model Integrity & Reference Checksums (Gate 8)
- **What it is:** Storing the candidate model's cryptographic hash (`SHA-256`) as an external, immutable tag on the MLflow run object at serialization time, rather than computing and verifying the hash within the same execution path.
- **Why it matters:** A common antipattern in ML validation pipelines is circular self-verification, where a gate hashes the in-memory object and asserts `hash == hash`, which passes vacuously even if the model was corrupted during serialization or disk write. By writing `sentinel.booster_sha256` to MLflow tags during primary training, Gate 8 retrieves the external reference value and compares it against the re-read binary/text booster bytes, proving end-to-end serialization integrity.

### Dual-Slice Fairness & Equity Criteria (Gate 6)
- **What it is:** Slicing the evaluation holdout dataset across both categorical features (transaction `type`: `CASH_OUT`, `TRANSFER`, etc.) and continuous features (binned `amount` bands: `low`, `mid`, `high`), enforcing both an absolute PR-AUC floor (`>= 0.70`) and a maximum degradation threshold (`<= 0.05` relative to overall candidate performance).
- **Why it matters:** Aggregate metrics frequently mask localized performance decay. A candidate model can achieve an outstanding overall PR-AUC while failing completely on high-value transfer transactions or specific transaction types. Furthermore, to avoid false alarms on slices with insufficient fraud instances, Gate 6 enforces a sample-size guard ($N_{pos} \ge 30$), skipping unrepresentative slices (`DEBIT`, `PAYMENT`) while strictly enforcing gates on high-volume fraud channels.

### Airflow Database & Network Isolation
- **What it is:** Creating an isolated PostgreSQL database (`sentinel_airflow`) and user (`airflow_user`) with restricted grants, paired with Kubernetes `NetworkPolicy` rules restricting Airflow and training pods.
- **Why it matters:** Multi-tier architectural boundaries must be enforced at both the network and database layers. The Airflow database user is denied access to the `sentinel` inference store and `mlflow` metadata database. Similarly, training pods running under KPO are restricted via Calico network policies to egress only to MinIO (S3 object store) and MLflow tracking server, preventing unauthorized access to external internet or internal cluster control planes.

---

## 2. 5 Likely Interview Questions & Defensible Answers

### Q1: Why did you decide to use KubernetesPodOperator instead of running training tasks inside Airflow's native worker process?
> **Answer:**
> We chose `KubernetesPodOperator` for compute isolation and resource governance. Training our LightGBM model on 5.78 million financial transactions requires roughly 2.6 to 3.0 GiB of resident memory during feature extraction and tree building.
> Our Airflow control plane is resource-constrained to a 768 MiB limit to keep the platform lean. If training ran in-process (e.g. via `PythonOperator`), the Linux cgroup memory subsystem would trigger the OOM killer (`kill -9`, exit code 137), killing the Airflow process and halting the platform scheduler.
> With KPO, Airflow acts purely as a declarative orchestrator. It dispatches an isolated Kubernetes pod with a 3072 MiB limit, monitors the pod's lifecycle via kube-apiserver watch events, and captures stdout logs. We empirically verified this failure mode in our OOM test (`results/phase5_oom_describe.txt`): when a training pod was constrained to 256 MiB, it terminated with exit code 137, while the Airflow scheduler recorded 0 restarts and continued managing cluster tasks without interruption.

### Q2: Why is accuracy strictly forbidden as an evaluation metric in this pipeline, and how does Gate 1 prove statistical non-inferiority?
> **Answer:**
> PaySim, like virtually all real-world financial fraud datasets, exhibits extreme class imbalance: fraud represents only ~0.13% of transactions (roughly 1 in 800). A trivial model that predicts "non-fraud" for every transaction achieves 99.87% accuracy while missing 100% of financial losses. Therefore, we ban accuracy and use Precision-Recall AUC (PR-AUC) as our primary metric.
> Gate 1 evaluates statistical non-inferiority against the registered `champion` model using a 1,000-iteration paired bootstrap. Rather than simply comparing point estimates (which can fluctuate due to sample variance), we compute the 95% bootstrap confidence interval of the metric delta:
> $$\Delta = \text{PR-AUC}_{\text{candidate}} - \text{PR-AUC}_{\text{champion}}$$
> The gate asserts that the lower bound of the 95% confidence interval satisfies:
> $$\Delta_{\text{lower}} \ge -0.010$$
> This guarantees with 95% statistical confidence that the candidate model does not degrade production fraud detection by more than 1.0% PR-AUC before promotion.

### Q3: What is the purpose of the retrain-twice check in Gate 5, and what is its measured operational cost?
> **Answer:**
> Non-deterministic machine learning training creates silent configuration drift, non-reproducible bugs, and non-compliant audit trails. Gate 5 enforces algorithmic determinism by retraining the candidate model a second time from scratch using the identical random seed (`42`), identical hyperparameters, and identical data split, asserting that the maximum absolute prediction difference across all holdout rows satisfies:
> $$\max |\hat{y}_{A} - \hat{y}_{B}| \le 1.0 \times 10^{-5}$$
> In our live cluster benchmark (`results/phase5_passing.json`), primary training took 41.40 seconds and secondary verification took 36.28 seconds on 5.78 million rows. This represents an 87.6% wall-clock compute overhead during model promotion. In high-frequency retraining environments, running this check on every candidate is cost-prohibitive; however, for weekly scheduled retrains or high-stakes financial models, spending an extra ~36 seconds of single-core CPU time provides complete mathematical certainty that model weights and predictions are 100% reproducible.

### Q4: How does your pipeline ensure that feature computation in the training pipeline exactly matches feature computation in the serving API?
> **Answer:**
> We eliminate train/serve skew by maintaining a single, shared Python package (`pipelines/features/engineering.py`) that is imported identically by both the training pipeline (`pipelines.training.train`) and the serving API (`services.inference-api.src.model_manager`).
> To mathematically prove zero feature skew, we maintain an automated skew test suite (`tests/skew/test_feature_skew.py`). The test feeds raw PaySim transaction dictionaries into both the training DataFrame preprocessing pipeline and the FastAPI single-row Pydantic validator, extracting the final numerical feature arrays. It asserts that every feature column, ordering, type casting, balance delta, and numerical value matches within floating-point tolerance ($10^{-6}$). Any divergence in feature engineering immediately breaks CI and prevents merging.

### Q5: How do the MLflow Model Registry aliases `champion` and `challenger` decouple model deployment from model promotion?
> **Answer:**
> Traditional ML systems often deploy models by pinning explicit run IDs or static version numbers in Kubernetes manifests, requiring code changes or Git commits every time a model is retrained. Sentinel decouples training and serving using dynamic aliases in the MLflow Model Registry.
> The serving API loads its production model by resolving the `@champion` alias at startup and during hot-reloads. When a candidate model passes all 8 evaluation gates in Airflow, the pipeline registers the model and sets the `@challenger` alias in MLflow. The existing `@champion` alias (Version 1) is strictly preserved and untouched. This enables progressive delivery: the serving infrastructure can route shadow traffic or run canary rollouts against the `@challenger` without modifying serving code or Kubernetes deployment manifests, and if an anomaly occurs, rollback requires zero cluster reconfiguration.
