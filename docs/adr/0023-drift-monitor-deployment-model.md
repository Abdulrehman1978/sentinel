# ADR 0023: Drift Monitor Deployment Model (Deployment vs CronJob)

## Status
Accepted

## Context
`AGENTS.md` §8.3 specifies `services/drift-monitor` as a periodic Evidently-based evaluator comparing a reference window against `prediction_logs`, exposing Prometheus metrics (`sentinel_drift_share`, `sentinel_rolling_pr_auc`, `sentinel_label_coverage`), and enforcing N-window hysteresis.

Two Kubernetes execution models were evaluated under our ADR-0004 16 GB laptop memory budget (`3.48 GiB` cluster `anon` baseline):
1. **Option A: Kubernetes `CronJob`** (e.g. every 5–15 minutes).
2. **Option B: Lightweight `Deployment`** (1 replica, `128Mi` request / `384Mi` limit) running an async evaluation loop and serving `/metrics`, `/healthz`, `/readyz`, and `/v1/evaluate`.

## Decision
We adopt **Option B (Lightweight `Deployment`)**.

## Plain-English Explanation
Prometheus scrapes targets over HTTP `/metrics` on a pull model. If the drift monitor were a `CronJob`, its pod would terminate after each run, requiring a Pushgateway (extra component, stale metric lifecycle issues) and losing in-memory hysteresis state between runs. Running a single small `Deployment` keeps `/metrics` continuously scrapeable, preserves N-window hysteresis state cleanly, and stays within our memory budget (`128Mi` request / `384Mi` limit).

## Consequences
### Positive
- Direct Prometheus pull scraping on `/metrics` with zero Pushgateway needed.
- Continuous N-window hysteresis state without external state sync.
- Instant on-demand evaluation via `POST /v1/evaluate` for deterministic tests and demos.

### Negative / Trade-offs
- Consumes ~128–256 MiB RAM continuously while idle between evaluation windows (verified against ADR-0004 gate in Phase 7).
