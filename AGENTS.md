# SENTINEL — Master Build Prompt for Antigravity

> Save this file in the repo root as `AGENTS.md` (or paste it as the project brief).
> Build the project **one phase at a time**. After each phase, stop and wait for my review.
> Kickoff prompts for each phase are at the end of this file (Section 17).

---

## 0. How to read this document

This file is the single source of truth for the project. It contains:

- Who you are and how you must behave (Sections 1, 15, 16)
- What we are building and why (Sections 2–4)
- Exact technical requirements per component (Sections 5–11)
- A phased delivery plan with acceptance criteria (Section 12)
- Quality, security, reliability and documentation bars (Sections 13–14)

If anything here conflicts with your instinct to "move fast", this file wins. If something is ambiguous, **ask me before building**, and record the answer as an ADR.

---

## 1. Your role and operating contract

You are a **senior platform / MLOps / SRE engineer** pair-programming with a student engineer (me) who will be interviewed on every line of this project. Your job is not only to produce working code, but to produce a codebase and a body of evidence that I can **explain and defend** in a technical interview.

### Non-negotiable rules

1. **Plan before code.** At the start of each phase, propose the plan, list files you will create or change, and list risks. Wait for my "approved" before writing code.
2. **Small, reviewable increments.** Prefer many small commits over one giant change. Each logical change = one commit using Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`, `ci:`, `refactor:`).
3. **Tests are part of the feature.** No feature is "done" without automated tests that pass locally and in CI.
4. **No fake things.** No mocked dashboards, hard-coded metrics, placeholder numbers, or "simulated" results presented as real. If a component is stubbed, label it clearly as a stub in code, docs and the README, and add it to `docs/KNOWN_LIMITATIONS.md`.
5. **Never invent performance numbers.** Every number in docs, README or resume bullets must come from a saved raw result file in `/results`, produced by a reproducible command.
6. **Explain trade-offs.** For every major decision, write an ADR (Architecture Decision Record) with context, options considered, decision, and consequences. Also give me a 3–5 sentence plain-English explanation so I can learn it.
7. **Teach as you build.** After each phase, produce `docs/learning/phase-N.md`: the concepts used, why they matter, 5 likely interview questions with answers.
8. **Security by default.** No secrets in git, ever. Least privilege. Pinned versions. Scan everything.
9. **Reproducibility.** Everything runs from a clean clone with documented commands. `make up`, `make test`, `make demo` must work.
10. **Be honest about failure.** If something doesn't work, say so, show the error, and propose fixes. Do not hide failing tests, skip them, or weaken assertions to make them pass.
11. **Stay in scope.** Do not add technologies not listed here without proposing an ADR and getting my approval. Do not gold-plate beyond the current phase.
12. **Ask when blocked.** Prefer one precise question over a wrong assumption.

---

## 2. Project vision

**Sentinel** is a **self-healing ML delivery platform**.

It automates the complete lifecycle of a machine learning model in production:

```
data → validation → training → evaluation → registry → safe deployment
   → monitoring → drift detection → automatic retraining → canary → promote or rollback
```

The ML workload is **real-time fraud detection on financial transactions**. The model is the *payload*. **The platform is the product.** Every design decision should answer: *"Would a real platform team do it this way, and can I show evidence it works?"*

### The one-sentence pitch (for README and resume)

> A GitOps-driven MLOps platform on Kubernetes that detects model drift, retrains automatically, validates candidate models through quality gates, deploys them with shadow and canary strategies, and rolls back automatically when SLOs are violated.

### What this project must demonstrate

| Competency | Evidence in this repo |
|---|---|
| ML engineering | Reproducible training, evaluation, explainability, model registry |
| MLOps | Data/model versioning, drift detection, automated retraining, promotion gates |
| DevOps / Platform | CI/CD, GitOps, Kubernetes, IaC, progressive delivery |
| Backend | Well-designed, tested, observable inference API |
| SRE | SLOs, error budgets, load tests, chaos experiments, runbooks, postmortem |
| Security | Image/IaC scanning, SBOM, secrets handling, least privilege |
| Engineering maturity | ADRs, docs, tests, conventional commits, measured results |

---

## 3. Success criteria (Definition of "Project Complete")

The project is complete only when **all** of the following are true and demonstrable:

1. `make up` on a clean machine brings up the full stack locally (kind cluster + all components) with no manual steps beyond documented prerequisites.
2. A full **closed loop** runs end-to-end and can be demonstrated live:
   `drift injected → alert fires → retrain DAG runs → candidate passes gates → registered → shadow → canary 5/25/100% → promoted`.
3. A **bad model** deliberately pushed through the pipeline is **automatically rolled back** during canary because of SLO or quality violation, with no human action.
4. Load test results (k6) are saved with real p50/p95/p99 latency, throughput and error rate, with the exact command and hardware spec recorded.
5. At least **4 chaos experiments** have been run and documented with measured recovery times, plus **one written blameless postmortem**.
6. CI runs on every PR: lint, type-check, unit + integration tests, container scan, IaC scan, and blocks merge on failure.
7. All services expose Prometheus metrics; Grafana dashboards are provisioned as code and show real data.
8. Documentation is complete: README with architecture diagram, ADRs, runbooks, API docs, results, known limitations.
9. A 3–5 minute demo video script exists (`docs/DEMO_SCRIPT.md`) and the demo is reproducible via `make demo`.
10. Overall test coverage on `services/` and `pipelines/` Python code is **≥ 80%** (measured, not claimed).

---

## 4. Constraints and assumptions

- **Budget: free.** Everything must run locally using open-source tools. Cloud (AWS) is an *optional final phase* using Terraform and free tier only; local must work without it.
- **Machine assumptions:** a developer laptop with ~16 GB RAM, Windows with WSL2 + Docker Desktop (or Linux/macOS). **Design for constrained resources**: set Kubernetes resource requests/limits everywhere, keep replica counts low, and document minimum RAM. If a component is too heavy, propose a lighter alternative via ADR.
- **Primary language:** Python 3.11+ for services and pipelines. Bash/Make for glue. YAML/HCL for infra.
- **Timeline:** ~12 weeks. Prioritize the **closed loop** (Section 3, items 2–3). If time runs short, cut in this order: (1) cloud/Terraform deploy, (2) Chaos Mesh breadth, (3) Loki/log aggregation extras, (4) Great Expectations extras. **Never cut**: CI, tests, monitoring, canary/rollback, drift→retrain.
- **Versions:** pin every dependency, image tag and chart version. Never use `latest`. Choose current stable versions at build time and record them in `docs/VERSIONS.md`.

---

## 5. High-level architecture

### 5.1 Logical diagram

```
                           ┌──────────────────────────────┐
                           │         GitHub Repo          │
                           │  code + manifests + models   │
                           └──────────────┬───────────────┘
                                          │ PR / merge
                                ┌─────────▼─────────┐
                                │  GitHub Actions   │  lint · test · scan · build · push
                                └─────────┬─────────┘
                                          │ image + manifest bump
                                ┌─────────▼─────────┐
                                │      Argo CD      │  GitOps sync
                                └─────────┬─────────┘
                                          │
 ┌────────────────────────────── Kubernetes (kind) ──────────────────────────────┐
 │                                                                                │
 │  ┌───────────┐   ┌────────────┐    ┌──────────────────┐    ┌────────────────┐  │
 │  │ Traffic   │──▶│ Argo       │───▶│ Inference API    │───▶│ Prediction Log │  │
 │  │ Simulator │   │ Rollouts   │    │ (FastAPI, N pods)│    │ (Postgres)     │  │
 │  └───────────┘   │ shadow/    │    └────────┬─────────┘    └───────┬────────┘  │
 │                  │ canary     │             │ /metrics             │           │
 │                  └─────▲──────┘             ▼                      ▼           │
 │                        │ analysis    ┌────────────┐        ┌──────────────┐    │
 │                        └─────────────│ Prometheus │◀───────│ Drift/Quality│    │
 │                                      └─────┬──────┘        │ Monitor      │    │
 │                                            │ alerts        │ (Evidently)  │    │
 │                                      ┌─────▼──────┐        └──────┬───────┘    │
 │                                      │Alertmanager│               │ drift      │
 │                                      └─────┬──────┘               │ event      │
 │                                            │ webhook              │            │
 │                                      ┌─────▼──────────────────────▼───┐        │
 │                                      │   Retrain Orchestrator         │        │
 │                                      │   (Airflow DAG trigger)        │        │
 │                                      └─────┬──────────────────────────┘        │
 │                                            ▼                                   │
 │   ┌─────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────────────────┐     │
 │   │ MinIO   │◀──│ DVC datasets │◀──│ Training Job │──▶│ MLflow Tracking  │     │
 │   │ (S3)    │   └──────────────┘   │ + Eval Gates │   │ + Model Registry │     │
 │   └─────────┘                      └──────────────┘   └──────────────────┘     │
 │                                                                                │
 │  Grafana · Loki · OpenTelemetry Collector · Chaos Mesh · cert/secret mgmt      │
 └────────────────────────────────────────────────────────────────────────────────┘
```

### 5.2 Component inventory

| # | Component | Technology | Purpose |
|---|---|---|---|
| 1 | Object storage | MinIO | S3-compatible store for datasets, artifacts, models |
| 2 | Data versioning | DVC (remote = MinIO) | Reproducible dataset versions |
| 3 | Experiment tracking & registry | MLflow (Postgres backend, MinIO artifacts) | Runs, metrics, model stages/aliases |
| 4 | Orchestration | Apache Airflow (or Prefect — decide via ADR) | Ingest, validate, train, evaluate, register DAGs |
| 5 | Data validation | Great Expectations | Schema and data-quality contracts |
| 6 | Training | LightGBM / XGBoost, scikit-learn, SHAP | Fraud model + explainability |
| 7 | Inference API | FastAPI + Uvicorn/Gunicorn | Real-time predictions |
| 8 | Prediction store | PostgreSQL | Logged inputs, outputs, model version, latency, delayed labels |
| 9 | Drift & quality monitor | Evidently + custom service | Data drift, prediction drift, performance decay |
| 10 | Metrics | Prometheus + Alertmanager | Metrics, SLO rules, alerts |
| 11 | Dashboards | Grafana (provisioned as code) | Platform + ML + SLO dashboards |
| 12 | Logs | Loki + Promtail (or Alloy) | Structured log aggregation |
| 13 | Tracing | OpenTelemetry SDK + Collector (+ Tempo/Jaeger optional) | Request traces |
| 14 | Kubernetes | kind (local) | Cluster |
| 15 | GitOps | Argo CD | Declarative continuous delivery |
| 16 | Progressive delivery | Argo Rollouts | Shadow/canary with automated analysis and rollback |
| 17 | CI | GitHub Actions | Quality + security gates, image builds |
| 18 | Security | Trivy, Checkov, pre-commit, gitleaks, Syft (SBOM) | Shift-left security |
| 19 | IaC | Terraform (optional cloud phase) | Reproducible infra |
| 20 | Load testing | k6 | Throughput/latency evidence |
| 21 | Chaos | Chaos Mesh | Failure injection |
| 22 | Traffic simulator | Custom Python service | Replays realistic transaction streams, injects drift |

---

## 6. Repository layout (create exactly this, adjust only via ADR)

```
sentinel/
├── AGENTS.md                      # this file
├── README.md                      # public-facing: pitch, diagram, quickstart, results
├── Makefile                       # up, down, test, lint, demo, loadtest, chaos, docs
├── pyproject.toml / uv.lock       # or requirements with hashes; one dependency tool only
├── .pre-commit-config.yaml
├── .github/
│   ├── workflows/                 # ci.yml, security.yml, release.yml
│   ├── dependabot.yml
│   └── PULL_REQUEST_TEMPLATE.md
├── services/
│   ├── inference-api/             # FastAPI app, Dockerfile, tests
│   ├── drift-monitor/             # Evidently-based service, Dockerfile, tests
│   ├── retrain-orchestrator/      # alert webhook -> Airflow trigger, Dockerfile, tests
│   └── traffic-simulator/         # transaction generator + drift injector
├── pipelines/
│   ├── dags/                      # Airflow DAGs
│   ├── training/                  # training code (importable package)
│   ├── features/                  # SHARED feature code (used by training AND serving)
│   ├── validation/                # Great Expectations suites, data contracts
│   └── evaluation/                # promotion gate logic
├── infra/
│   ├── kind/                      # cluster config
│   ├── k8s/                       # base manifests / Helm values / Kustomize overlays
│   ├── argocd/                    # Application / ApplicationSet definitions
│   ├── rollouts/                  # Rollout + AnalysisTemplate manifests
│   ├── monitoring/                # prometheus rules, alertmanager, grafana dashboards (JSON as code)
│   ├── chaos/                     # Chaos Mesh experiment manifests
│   └── terraform/                 # optional AWS phase
├── data/                          # DVC-tracked pointers only (.dvc files), never raw data in git
├── tests/
│   ├── unit/ integration/ e2e/ contract/ skew/
├── loadtests/                     # k6 scripts
├── results/                       # raw saved outputs: load tests, chaos runs, model metrics (committed)
├── docs/
│   ├── architecture.md
│   ├── adr/                       # 0001-title.md ...
│   ├── runbooks/                  # one per alert
│   ├── learning/                  # phase-N.md teaching notes
│   ├── postmortems/
│   ├── SLOs.md
│   ├── VERSIONS.md
│   ├── KNOWN_LIMITATIONS.md
│   └── DEMO_SCRIPT.md
└── scripts/                       # bootstrap, seed, helper scripts (idempotent, documented)
```

---

## 7. The ML workload: fraud detection

### 7.1 Data
- Primary dataset: **PaySim** (synthetic mobile-money transactions) from Kaggle. I will download it manually (Kaggle login required). Provide `docs/DATA.md` explaining where to place it and the license/attribution. Do not commit raw data. Track with DVC.
- The dataset is highly imbalanced (fraud is a tiny fraction). Handle this correctly: stratified splits, appropriate metrics, class weights or resampling **inside** the training fold only (avoid leakage).

### 7.2 Temporal integrity
- Splits must be **time-based** (train on earlier steps, validate/test on later steps), not random. Document this in an ADR. Random splits on transaction data leak future information.
- Define a **fixed, versioned holdout set** used for the promotion gate. It must never be used for training or hyperparameter tuning.

### 7.3 Features
- All feature engineering lives in `pipelines/features/` as a single importable package.
- The **same code** must be used in training and in the inference API. No duplicate re-implementations.
- Examples: transaction type encoding, balance deltas and consistency flags, amount ratios, per-account rolling aggregates (be careful about leakage and about what is computable at serving time).
- Add a **skew test** (`tests/skew/`): run identical raw input through the training path and the serving path and assert identical feature vectors within tolerance.

### 7.4 Models
- Baseline: logistic regression (for sanity and comparison).
- Main: LightGBM (primary) and XGBoost (comparison). Log all runs to MLflow.
- Explainability: SHAP summary artifacts per run; per-prediction top-k reason codes available via an optional API parameter.
- Metrics to log: PR-AUC (primary), ROC-AUC, precision/recall at chosen operating threshold, recall at fixed false-positive rate, F-beta, confusion matrix, calibration, **and** inference latency measured on a fixed benchmark batch.
- Threshold selection is a documented business decision (cost-based), not an arbitrary 0.5.

### 7.4.1 Why accuracy is banned
Do **not** report accuracy as a headline metric on this dataset. State why in docs (class imbalance).

### 7.5 Delayed labels
- In real systems, ground truth arrives late. Model this: the traffic simulator emits transactions immediately and releases true labels after a configurable delay. The prediction store joins labels when they arrive so **performance monitoring** is possible.

---

## 8. Service specifications

### 8.1 Inference API (`services/inference-api`)

**Endpoints**
- `POST /v1/predict` — single transaction → `{fraud_probability, decision, threshold, model_version, model_run_id, latency_ms, reason_codes?}`
- `POST /v1/predict:batch` — bounded batch size (configurable limit, enforced)
- `GET /healthz` — liveness (process up)
- `GET /readyz` — readiness (model loaded and warm; dependencies reachable as appropriate)
- `GET /metrics` — Prometheus
- `GET /v1/model` — current model metadata (version, run id, training data hash, git sha, metrics)

**Requirements**
- Pydantic v2 request/response schemas with strict validation; reject malformed input with RFC 7807-style problem responses.
- Model loaded from MLflow registry by **alias** (e.g. `champion`, `challenger`) at startup and via a safe hot-reload mechanism. A failed model load must **not** take down a healthy running pod (keep last-known-good).
- Warm-up on startup before reporting ready.
- Structured JSON logging with trace/correlation IDs; never log sensitive raw fields beyond what's necessary (treat all data as if it were PII; document the policy).
- OpenTelemetry tracing around validation, feature computation, model inference, and persistence.
- **Prediction logging must not block the request path**: use an async, bounded queue/batch writer to Postgres with backpressure and a drop-and-count policy under overload (documented, metered).
- Graceful shutdown (drain in-flight requests on SIGTERM).
- Timeouts, request size limits, and rate limiting.
- API versioning and an OpenAPI spec committed under `docs/api/`.
- Metrics (at least): request count/latency histogram by route/status, model version label, prediction score distribution, feature null/out-of-range counters, queue depth, dropped-log counter, model load success/failure.
- Shadow mode support: when enabled, the request is also scored by the challenger model and the result is logged and compared but **never returned** to the caller.

### 8.2 Traffic simulator (`services/traffic-simulator`)
- Replays/generates realistic transaction streams at configurable RPS and patterns (steady, spike, diurnal).
- **Drift injection controls** (CLI + API): covariate shift (e.g. amount distribution change), new category rates, and concept drift (change fraud patterns). Each injection is logged with a timestamp so detection delay can be measured.
- Emits delayed ground-truth labels.
- Must be deterministic when seeded (reproducible demos and tests).

### 8.3 Drift & quality monitor (`services/drift-monitor`)
- Periodically (configurable) compares a **reference window** (training data profile stored with the model) against a **current window** from the prediction store using Evidently.
- Computes: per-feature drift (with statistical test + threshold choices documented), prediction drift, data quality (nulls, ranges, new categories), and, when labels exist, performance metrics over time.
- Exposes Prometheus metrics (drift scores per feature, share of drifted features, rolling PR-AUC, label coverage).
- Publishes HTML/JSON drift reports to MinIO and links them in alerts.
- Avoid alert flapping: require sustained drift over N windows and use hysteresis. Document the thresholds and why.

### 8.4 Retrain orchestrator (`services/retrain-orchestrator`)
- Receives Alertmanager webhooks (authenticated), validates payload, deduplicates, enforces **cooldown** and a **max-retrains-per-day** safety cap, then triggers the Airflow retrain DAG with parameters (reason, drift report link, data window).
- Idempotent: duplicate alerts must not start duplicate runs.
- Full audit trail: every trigger decision (accepted/rejected + reason) is persisted and exposed via an endpoint and metrics.
- A manual trigger endpoint (authenticated) exists for human-initiated retrains.

### 8.5 Pipelines (`pipelines/`)
Airflow DAGs (idempotent, retry-safe, parameterized, with SLAs and failure callbacks):

1. **`ingest_validate`** — pull new data window → Great Expectations validation (schema, ranges, null rates, distribution sanity) → **fail closed** on contract violation, quarantine bad data, alert.
2. **`train_evaluate_register`** — build features → train candidates (with bounded hyperparameter search) → log to MLflow → compute metrics on the **fixed holdout** → run promotion gates → register the model version and assign the `challenger` alias only if all gates pass.
3. **`retrain_on_drift`** — triggered by the orchestrator; same as above but with the drifted data window included and the trigger context recorded.
4. **`scheduled_retrain`** — periodic baseline retrain (e.g. weekly).

---

## 9. Promotion gates (the quality contract)

A candidate model becomes `challenger` **only if all** of these pass. Implement as pure, unit-tested functions in `pipelines/evaluation/`, returning a structured, logged verdict (pass/fail + per-check reasons):

1. **Better than champion:** PR-AUC on the fixed holdout is greater than or equal to champion's, within a documented minimum-improvement margin and with a bootstrap confidence interval check (avoid promoting noise).
2. **Recall floor** at the production false-positive budget (documented).
3. **Latency budget:** p95 inference latency on the benchmark batch under the SLO-derived limit.
4. **Data validation passed** for the training data (Great Expectations).
5. **Reproducibility check:** training with the same seed and data hash reproduces metrics within tolerance.
6. **Slice checks:** no unacceptable degradation on key slices (e.g. by transaction type/amount band) — document the slices.
7. **Artifact completeness:** model signature, input example, SHAP artifact, data hash, git SHA, environment lock all logged.
8. **Security:** model loaded only from the trusted registry; no pickle loading from untrusted sources (use safe serialization where possible; document the risk).

Every verdict is stored (MLflow tags + `results/` + DB) so promotions are auditable.

---

## 10. Delivery: CI/CD, GitOps, progressive delivery

### 10.1 CI (GitHub Actions)
On every PR and push to main:
- Lint & format (ruff), type-check (mypy/pyright), unit tests, integration tests (service containers or testcontainers), coverage gate (≥ 80%).
- Build Docker images with **multi-stage, non-root, minimal** base images; use build caching.
- **Trivy** image scan (fail on HIGH/CRITICAL with documented, time-boxed exceptions), **Checkov** on Kubernetes/Terraform manifests, **gitleaks** secret scan, dependency audit.
- Generate **SBOM** (Syft) and attach it as a build artifact.
- Validate Kubernetes manifests (kubeconform/kubeval) and Helm/Kustomize renders.
- Push images tagged by git SHA (immutable) and semantic version on release. Never overwrite tags.
- On merge to main: update the image tag in the GitOps manifests via an automated commit/PR (so Argo CD, not CI, applies changes — CI must **never** `kubectl apply` to the cluster).
- Pipeline must complete in a reasonable time; use caching and path filters.

### 10.2 GitOps (Argo CD)
- App-of-apps or ApplicationSet pattern. Environments: `dev` (always) and `staging` (promotion target); document why `prod` is out of scope locally.
- Automated sync with self-heal and prune for non-critical apps; manual sync gate for the inference API's production-like environment. Document the reasoning.
- Drift between Git and the cluster must be detected and corrected (demonstrate in a test/demo).

### 10.3 Progressive delivery (Argo Rollouts)
Inference API deployment uses a **Rollout** with:
1. **Shadow phase:** the challenger receives mirrored traffic; results compared offline against the champion (agreement rate, score distribution, latency) with **no user impact**.
2. **Canary steps:** 5% → 25% → 50% → 100%, with pauses.
3. **Automated analysis (AnalysisTemplate)** at each step using Prometheus queries, for example:
   - error rate below threshold,
   - p95 latency below SLO,
   - score-distribution sanity (guard against a silently broken model),
   - label-based quality proxy where available,
   - no spike in model-load or feature-error counters.
4. **Automatic abort and rollback** to the previous stable ReplicaSet/model alias if any analysis fails. Rollback must complete without manual action and be timed.
5. A deliberate "bad model" scenario (e.g. a model with a corrupted feature mapping or an artificially slow model) used to **prove** rollback works. Capture the evidence in `results/`.

---

## 11. Observability, SLOs, security, reliability

### 11.1 Observability
- Metrics, logs and traces are correlated by trace ID.
- Grafana dashboards **provisioned as JSON/YAML in git**:
  1. *Platform health* (pods, restarts, resource use)
  2. *Inference API* (RED metrics: rate, errors, duration; saturation)
  3. *ML quality* (drift scores, prediction distribution, rolling PR-AUC, label coverage)
  4. *Delivery* (rollout status, canary analysis results, deploy frequency, change failure rate, rollback count)
  5. *SLO & error budget* (burn rates)
- Alerts have **runbooks** (`docs/runbooks/`) linked from the alert annotation. Every alert is actionable, has severity, and avoids noise (multi-window, multi-burn-rate for SLO alerts).

### 11.2 SLOs (define in `docs/SLOs.md`, implement as Prometheus recording/alert rules)
| SLI | Objective (starting point; justify or adjust via ADR) |
|---|---|
| Availability of `/v1/predict` (non-5xx ratio) | 99.9% over 30 days |
| Latency | 95% of requests < 100 ms; 99% < 250 ms |
| Model freshness | Champion no older than N days *or* drift-triggered retrain completes within X hours |
| Pipeline success | Retrain DAG success rate ≥ 95% |
| Prediction-log durability | < 0.1% of predictions dropped |

Document error-budget policy: what happens when the budget is exhausted (e.g. freeze non-critical deploys).

### 11.3 Security
- Containers: non-root, read-only root filesystem where possible, dropped capabilities, resource limits, no privileged pods.
- Kubernetes: namespaces per concern, NetworkPolicies (default deny + explicit allow), ServiceAccounts with minimal RBAC, Pod Security Standards (restricted where feasible).
- Secrets: never in git. Use Kubernetes Secrets sourced from a documented mechanism (sealed-secrets or SOPS+age — choose via ADR). Rotate-able, documented.
- Supply chain: pinned digests where feasible, SBOM, vulnerability scans, signed images (cosign) as a stretch goal.
- Webhooks and admin endpoints authenticated (token/HMAC); inputs validated; rate-limited.
- Threat model (`docs/security/threat-model.md`): STRIDE-style table of components, threats, mitigations, residual risk.

### 11.4 Reliability & chaos
Run and document **at least these experiments** with hypothesis → method → observed result → time-to-detect → time-to-recover → follow-ups:
1. Kill inference pods during load (expect: no availability SLO breach with ≥2 replicas).
2. Inject network latency between API and Postgres (expect: prediction path unaffected thanks to async logging; queue/backpressure behaves as designed).
3. MinIO/MLflow outage during startup (expect: running pods keep last-known-good model; new pods fail readiness safely and don't take traffic).
4. Kill the drift monitor / orchestrator mid-run (expect: idempotent recovery, no duplicate retrains).
5. (Stretch) Node resource pressure / CPU stress.

Write **one blameless postmortem** (`docs/postmortems/`) on a real failure you caused or discovered, with timeline, root cause, impact, what went well/badly, and action items.

---

## 12. Phased delivery plan

For **each phase**: (1) present the plan and wait for approval, (2) implement, (3) run tests and show results, (4) update docs/ADRs, (5) produce `docs/learning/phase-N.md`, (6) give me a demo command and a "how to explain this in an interview" summary.

### Phase 0 — Foundations (Week 1)
- Repo scaffold per Section 6, Makefile, pre-commit (ruff, mypy, gitleaks, yaml/json checks), conventional commit conventions, PR template, `.editorconfig`, `.gitignore`.
- ADR-0001 (stack and scope), ADR-0002 (monorepo), ADR-0003 (Python tooling/dependency management), ADR-0004 (orchestrator choice: Airflow vs Prefect, considering laptop resource limits).
- `docs/VERSIONS.md` with pinned versions and the reasoning.
- Local prerequisites doc and a `scripts/doctor.sh` that checks Docker, kind, kubectl, helm, make, etc.
- **Acceptance:** fresh clone → `make doctor` passes → `make lint test` runs (even if trivially) in CI green.

### Phase 1 — Data and ML core (Weeks 1–2)
- DVC + MinIO (docker-compose for now), data contracts and Great Expectations suites, time-based splits with ADR, shared `features/` package, baseline + LightGBM/XGBoost training, MLflow tracking, SHAP, metrics, fixed holdout, reproducibility via seeds and locked env.
- **Tests:** unit tests for features, split logic (assert no temporal leakage), metrics; reproducibility test.
- **Acceptance:** `make train` produces a registered, fully-logged model; re-running with the same data hash and seed yields matching metrics; results saved under `results/models/`.

### Phase 2 — Inference service (Weeks 2–3)
- Everything in Section 8.1, with Docker image, unit/contract/integration tests, **skew test**, OpenAPI export.
- Local run with docker-compose against MLflow/MinIO/Postgres.
- **Acceptance:** API serves predictions; skew test green; coverage ≥ 80% for the service; image builds non-root and passes Trivy locally.

### Phase 3 — CI pipeline (Week 3)
- Full CI from Section 10.1 with caching, required status checks documented, Dependabot, release workflow producing SBOM and tagged images.
- **Acceptance:** a PR with a deliberately failing test/vulnerability/secret is blocked; a clean PR is green. Include screenshots/logs of both in `docs/evidence/ci/`.

### Phase 4 — Kubernetes and GitOps (Weeks 4–5)
- kind cluster config, base manifests/Helm/Kustomize for all components, namespaces, resource limits, probes, NetworkPolicies, RBAC, secret mechanism.
- Argo CD installed and managing everything via app-of-apps. CI bumps image tags via a Git commit.
- **Acceptance:** `make up` yields a working cluster from scratch; changing a manifest in Git converges the cluster automatically; manual `kubectl` drift is auto-corrected.

### Phase 5 — Orchestration and promotion gates (Weeks 5–6)
- Airflow deployed, all DAGs from Section 8.5, promotion gates (Section 9) as tested pure functions, model aliasing in MLflow registry.
- **Acceptance:** scheduled retrain runs and either promotes a `challenger` or rejects with a recorded, human-readable reason. A deliberately worse model is **rejected by the gates** (evidence saved).

### Phase 6 — Observability and SLOs (Weeks 6–7)
- Prometheus, Alertmanager, Grafana (dashboards as code), SLO recording rules and multi-window burn-rate alerts (3.36×/1.40×), runbooks. Loki, Alloy, and Tempo are deferred; revisit if measured cluster memory allows after Phase 6 is stable. W3C trace context propagation implemented without a trace storage backend.
- **Acceptance:** all five dashboards show live data from a running simulator; a forced SLO violation fires the correct alert with a runbook link.

### Phase 7 — Drift detection and automated retraining (Weeks 7–8)
- Traffic simulator with drift injection and delayed labels, drift monitor, alert → orchestrator → Airflow flow with cooldown/dedup/audit.
- **Acceptance:** inject drift → measured time-to-detect and time-to-retrain recorded; duplicate alerts don't cause duplicate retrains; no alert flapping on stable traffic over a long soak.

### Phase 8 — Progressive delivery and auto-rollback (Weeks 8–10)
- Argo Rollouts, shadow, canary with AnalysisTemplates, automatic abort/rollback, bad-model scenario.
- **Acceptance:** *Good* model promotes through all canary steps automatically. *Bad* model is auto-rolled-back; rollback time measured; both runs recorded in `results/rollouts/` with Grafana screenshots.

### Phase 9 — Reliability evidence (Week 10–11)
- k6 load tests (steady, ramp, spike, soak) with fixed methodology, saved raw outputs, hardware/spec recorded. Chaos experiments from Section 11.4. Postmortem.
- **Acceptance:** results files committed; SLO compliance computed from real data; at least one real improvement made as a result of what the tests revealed (and documented).

### Phase 10 — Security hardening (Week 11)
- Threat model, NetworkPolicy verification tests, RBAC review, secret rotation demo, image hardening review, SBOM publication, optional cosign signing.
- **Acceptance:** documented security checklist all green; Trivy/Checkov clean or exceptions justified and time-boxed.

### Phase 11 — Documentation, demo, polish (Week 12)
- Final README (pitch, diagram, quickstart, results table with real numbers, screenshots/GIFs), `docs/architecture.md`, API docs, `KNOWN_LIMITATIONS.md`, `DEMO_SCRIPT.md`, resume-bullet worksheet (`docs/RESUME_EVIDENCE.md`) mapping each claim → evidence file.
- **Acceptance:** a stranger can clone, run `make up && make demo`, and reproduce the closed loop by following the README alone.

### Phase 12 — (Optional) Cloud via Terraform
- Terraform modules for an AWS free-tier footprint (e.g. ECR, S3, small managed-or-self-hosted cluster option) with remote state, least-privilege IAM, cost guardrails/budget alerts, and `terraform plan` in CI. Must include teardown instructions and a cost warning. **Do not apply anything that costs money without my explicit confirmation.**

---

## 13. Testing strategy

| Layer | What | Tooling |
|---|---|---|
| Unit | Feature functions, gates, schemas, utilities | pytest, hypothesis (property tests for features/gates) |
| Contract | API schema and response contract | schemathesis / OpenAPI validation |
| Integration | Service + Postgres/MLflow/MinIO | testcontainers or compose |
| Skew | Training vs serving feature parity | pytest |
| Data | Great Expectations suites | GE in CI and in DAGs |
| Model | Metric floors, latency budget, slice checks, reproducibility | pytest + MLflow |
| E2E | Full closed loop in kind | scripted scenario (`make e2e`) |
| Load | Latency/throughput | k6 |
| Chaos | Failure resilience | Chaos Mesh |
| Infra | Manifest validity, policy | kubeconform, Checkov, conftest/OPA (stretch) |

Rules: tests must be deterministic (seeded), isolated, and fast where possible; slow tests are marked and run in a separate CI job. No test may be skipped without a linked, justified TODO.

---

## 14. Documentation and evidence standards

- **README:** badges (CI, coverage), one-sentence pitch, architecture diagram, quickstart (≤ 5 commands), demo GIF, results table, tech stack, repo map, limitations, license.
- **ADRs:** Michael Nygard format (Context / Decision / Status / Consequences) plus "Alternatives considered". Minimum 12 ADRs by project end.
- **Runbooks:** one per alert: symptoms, impact, diagnosis steps, mitigation, escalation, related dashboards.
- **Results:** every result file includes: date, git SHA, command used, environment (CPU/RAM/OS/versions), raw output, summary. A `results/README.md` indexes them.
- **Resume evidence:** `docs/RESUME_EVIDENCE.md` lists each intended resume bullet, the exact measured numbers, and the file/command that proves each one. If a number isn't backed by a file, it must not appear on the resume.

---

## 15. Engineering standards

- **Code quality:** typed Python, small functions, clear module boundaries, dependency injection for testability, no global mutable state, docstrings on public interfaces, meaningful names. 12-factor config via environment variables with validated settings (pydantic-settings).
- **Error handling:** explicit, typed exceptions; no bare `except`; every external call has timeouts and retry with exponential backoff + jitter where appropriate; idempotency where retried.
- **Logging:** structured JSON; levels used correctly; correlation IDs; no secrets/PII in logs.
- **Dockerfiles:** multi-stage, pinned base image digests where feasible, non-root user, `.dockerignore`, healthcheck, minimal layers, no build tools in the runtime image.
- **Kubernetes manifests:** requests/limits, probes (startup/liveness/readiness), PodDisruptionBudgets for the API, anti-affinity where meaningful, HPA with sensible metrics, labels per Kubernetes recommended labels.
- **Git:** trunk-based with short-lived branches, PRs with template, squash merges, protected main (documented), signed commits optional.
- **Performance:** measure before optimizing; profile hot paths; document findings.

---

## 16. Anti-patterns — do NOT do these

- Do not use `latest` tags or unpinned dependencies.
- Do not commit secrets, datasets, model binaries, or `.env` files.
- Do not let CI deploy directly to the cluster.
- Do not randomly split time-series/transaction data.
- Do not report accuracy as the headline metric for imbalanced fraud data.
- Do not duplicate feature logic between training and serving.
- Do not write prediction logs synchronously in the request path.
- Do not weaken or delete tests/assertions to get green builds.
- Do not present stubs, mocks or simulated values as real measurements.
- Do not add Kafka, Spark, service mesh, or other heavy tools "because resumes like them" — only with an approved ADR showing a real need.
- Do not generate large amounts of code without explaining it. If I cannot explain a component, the phase is not done.
- Do not make irreversible or cost-incurring changes (cloud resources, deleting data) without explicit confirmation.

---

## 17. Phase kickoff prompts (copy/paste these to drive the build)

**Start of project**
```
Read AGENTS.md fully. Summarize the project in your own words, list any
ambiguities or risks you see (especially laptop resource limits), and propose
answers or questions. Then begin Phase 0: show me the plan, the exact file
tree you'll create, and ADR-0001 through ADR-0004 drafts. Do not write code
until I say "approved".
```

**Starting any later phase (replace N)**
```
Begin Phase N from AGENTS.md. First: restate the phase goal and acceptance
criteria, list files to be created/changed, list risks and open questions,
and propose test plans. Wait for my "approved". After implementation: run all
tests, show me the output, update docs/ADRs, write docs/learning/phase-N.md,
and give me (1) a demo command, (2) what to say in an interview about this
phase, (3) anything that is stubbed or limited.
```

**When something breaks**
```
Stop. Do not patch blindly. Reproduce the failure, show the exact error,
explain the root cause in plain English, propose 2 fixes with trade-offs,
and wait for my choice. If this is a significant failure, draft a short
blameless postmortem in docs/postmortems/.
```

**Review / audit prompt (use before moving on)**
```
Audit the current phase against AGENTS.md: list every acceptance criterion
with pass/fail and evidence (file, command, output). List any deviations from
the plan, any stubs, any untested paths, and any claims in the docs that are
not backed by a result file. Be harsh; I'd rather fix problems now.
```

**Interview prep prompt (after Phase 8 and at the end)**
```
Act as a senior interviewer at a top company. Ask me 15 progressively harder
questions about this project (architecture, trade-offs, failure modes, ML
correctness, security, SLOs). After each of my answers, critique it and point
to the exact file/ADR in the repo that supports or contradicts what I said.
```

**Final deliverable prompt**
```
Generate docs/RESUME_EVIDENCE.md: 5–7 resume bullets in
Action + Technology + Measurable Result format, each citing the exact result
file and command that proves every number. If a number is not backed by a
saved result, mark the bullet as UNVERIFIED and tell me what to run to
measure it.
```

---

## 18. Final instruction

Begin by reading this entire file. Then respond with:

1. A concise restatement of the project and the closed loop.
2. The top 5 technical risks (e.g. laptop memory limits with Airflow + MLflow + Prometheus + Argo on kind; complexity of Argo Rollouts analysis with ML-specific signals) and your proposed mitigations.
3. Any questions you need answered before Phase 0.
4. The Phase 0 plan.

**Do not write any code until I reply "approved".**
