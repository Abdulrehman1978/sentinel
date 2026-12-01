# Phase 6 Learning Notes: Observability, SLOs & Incident Readiness

## 1. Core Concepts Used

### 1.1 Multi-Window, Multi-Burn-Rate (MWMBR) SLO Alerts
- **What it is:** Instead of alerting on a single static threshold (e.g. `error_rate > 1%`), MWMBR alerts measure how fast an error budget is being consumed across both a **long window** (for significance) and a **short window** (for fast detection and reset).
- **In Sentinel (`infra/k8s/base/monitoring/slo_rules.yml`):**
  - **Availability SLO:** 99.9% over 7 days (0.1% error budget = 100.8 minutes / ~6,048s equivalent).
    - *Fast Burn (3.36×):* consumes 2% of 7-day budget in 1h (`rate[1h] > 0.00336` **and** `rate[5m] > 0.00336`).
    - *Slow Burn (1.40×):* consumes 5% of 7-day budget in 6h (`rate[6h] > 0.00140` **and** `rate[30m] > 0.00140`).
  - **Latency SLO:** 95% of `/v1/predict` requests < 100 ms (`le="0.1"` histogram bucket ratio).
    - *Fast Burn (3.36×):* >16.8% requests exceeding 100 ms over `1h` **and** `5m`.
    - *Slow Burn (1.40×):* >7.0% requests exceeding 100 ms over `6h` **and** `30m`.
- **Why it matters:** A single-window alert either flaps on brief spikes or takes hours to clear after recovery. Pairing long + short windows with `AND` eliminates flapping and ensures rapid recovery.

### 1.2 Middleware-Level RED Instrumentation & W3C Trace Context
- **What it is:** Measuring **R**ate, **E**rrors, and **D**uration at the ASGI middleware boundary (`services/inference-api/src/middleware.py`) rather than inside the prediction handler.
- **Why it matters:** Handler-level metrics miss middleware rejections such as `504 Gateway Timeout` (`SENTINEL_REQUEST_TIMEOUT_SECONDS`), `429 Too Many Requests` (rate limiter), and unhandled `500` errors. Middleware-level `sentinel_http_requests_total` and `sentinel_request_duration_seconds` ensure SLO burn-rate alerts see every client-facing failure.
- **W3C `traceparent`:** Propagating `00-<trace_id>-<span_id>-<flags>` (and rejecting all-zero IDs) correlates structured JSON logs with OpenTelemetry spans and Prometheus exemplars/metrics.

### 1.3 Declarative Observability & ConfigMap Rollouts (`configMapGenerator`)
- **What it is:** Storing Grafana dashboards as standalone `.json` files and Prometheus configs/rules as `.yml` files, generating Kubernetes ConfigMaps with content-hashed names via Kustomize `configMapGenerator`.
- **Why it matters:** Inline YAML ConfigMaps hit the 1 MiB etcd object limit as dashboards grow and do not automatically restart pods on edits. Content-hashed ConfigMaps trigger deterministic Deployment rollouts whenever a rule, scrape target, or dashboard changes.

### 1.4 NetworkPolicy Micro-Segmentation for Observability
- **What it is:** Extending zero-trust `default-deny` Calico NetworkPolicies so Prometheus (`sentinel-monitoring`) can scrape targets across `sentinel-serving`, `sentinel-data`, `sentinel-mlops`, `argocd`, and the Kubernetes API server (`443` for cAdvisor/service discovery), while blocking unauthorized cross-namespace traffic.

### 1.5 Fail-Closed Secrets & Database Password Rotation
- **What it is:** Removing all default secret fallbacks (`minioadmin`, `sentinel_password`) so services and pipelines raise explicit validation errors when credentials are absent, and enforcing SOPS + `age` encryption in Git.
- **Operational gotcha:** Updating a database password in a Kubernetes Secret does **not** mutate the password persisted inside an existing PostgreSQL data volume; rotation requires running `ALTER USER <role> WITH PASSWORD '...';` against the running database.

---

## 2. Five Likely Interview Questions & Answers

1. **Q: Why use a bucket-ratio (`le="0.1"`) for the Latency SLO instead of `histogram_quantile(0.95, ...)`?**
   - **A:** `histogram_quantile` interpolates within a bucket and cannot be accurately aggregated across pods or summed over arbitrary burn windows. A bucket ratio (`1 - bucket{le="0.1"} / count`) directly measures the exact fraction of requests breaching the 100 ms threshold, making burn-rate arithmetic additive and exact across replicas.

2. **Q: Why did the initial handler-level counter miss the injected 504 timeout fault, and how did you fix it?**
   - **A:** `sentinel_predictions_total{status="error"}` only increments inside the `/v1/predict` route handler. A middleware timeout (`asyncio.wait_for` returning HTTP 504) aborts before or around the handler without incrementing prediction error counters. Adding ASGI middleware metrics (`sentinel_http_requests_total{status_code, route}` and `sentinel_request_duration_seconds`) captures 504s, 429s, and 500s uniformly.

3. **Q: Why require both a long window (1h / 6h) and a short window (5m / 30m) in your burn-rate alerts?**
   - **A:** Using only the long window causes an alert to stay firing for up to 1 hour (or 6 hours) after an incident is fixed because the old errors remain in the rolling window. Requiring the short window (`5m` / `30m`) to *also* breach the threshold ensures the alert clears within minutes once traffic recovers, while the long window prevents paging on transient 30-second blips.

4. **Q: How do you test fault overlays (`fault-availability`, `fault-latency`) in a cluster managed by Argo CD `selfHeal: true`?**
   - **A:** Applying a fault overlay directly with `kubectl apply -k` conflicts with Argo CD `selfHeal`, which reconciles the cluster back to `main` within seconds. We either pause `automated.selfHeal` during the controlled fault window (expecting `make verify-gitops` to report `OutOfSync` by design) and re-enable it to verify automated recovery, or merge the fault on a temporary Git branch.

5. **Q: What happens when you rotate a PostgreSQL password in a SOPS-encrypted Secret on a cluster with persistent storage?**
   - **A:** PostgreSQL only reads `POSTGRES_PASSWORD` during initial `initdb` on an empty data directory. On subsequent restarts against an existing PV/hostPath volume, Postgres ignores the updated environment variable, causing clients using the new secret to fail authentication (`CrashLoopBackOff`). Proper rotation requires connecting as a superuser and executing `ALTER USER <role> WITH PASSWORD '...';` before updating the Secret.
