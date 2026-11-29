# ADR 0022: Grafana Dashboard Alignment with AGENTS.md §11.1 & Telemetry Boundaries

## Status
Accepted

## Context
`AGENTS.md` §11.1 defines five core observability dashboards for Sentinel:
1. **Platform Health**
2. **Inference Service RED**
3. **ML / Data Quality**
4. **Delivery & GitOps**
5. **SLO & Error Budget**

In PR #33, five initial dashboards were provisioned inline inside `infra/k8s/base/monitoring/grafana.yaml` (`Inference API & SLIs`, `System & Cluster Resources`, `SLO burn rates`, `MLOps Pipelines`, `Data & Storage`). Three gaps were identified during Phase 6 review:
1. Dashboard titles and scopes did not match the §11.1 taxonomy.
2. The `Data & Storage` dashboard contained a PostgreSQL panel without an active `postgres_exporter` backing it.
3. Embedding all five JSON payloads inline in `grafana.yaml` risked hitting Kubernetes' 1 MiB `ConfigMap`/manifest limits and did not trigger automatic Grafana rollouts on dashboard edits.

## Decision
1. **Align to the exact §11.1 five-dashboard suite** under `infra/k8s/base/monitoring/dashboards/`:
   - `platform-health.json` (*Sentinel - Platform Health*): container CPU/memory (`kubernetes-cadvisor`), pod restarts (`kube-state-metrics`), and MinIO S3 storage/traffic (`minio`).
   - `inference-service-red.json` (*Sentinel - Inference Service RED*): request rate, 5xx error ratio, P50/P95/P99 latency histograms (`sentinel_http_requests_total`, `sentinel_request_duration_seconds_bucket`), and async prediction log queue depth.
   - `ml-data-quality.json` (*Sentinel - ML & Data Quality*): prediction decision/version rates, feature anomaly counters, Airflow DAG task durations (`statsd-exporter`), and explicitly labeled `[Phase 7 - Planned]` panels for Evidently drift share and rolling PR-AUC.
   - `delivery-gitops.json` (*Sentinel - Delivery & GitOps*): Argo CD application sync/health status, sync operations, and reconciliation P95 latency (`argocd-application-controller`, `argocd-server`, `argocd-repo-server`), plus explicitly labeled `[Phase 8 - Planned]` panels for Argo Rollouts and automated retrains.
   - `slo-error-budget.json` (*Sentinel - SLO & Error Budget*): 1h/5m availability and latency burn rates vs `3.36×` / `1.40×` thresholds, 7-day availability error budget remaining, and `alert-logger` alert receipt counters.
2. **Generate the ConfigMap from `.json` files via Kustomize `configMapGenerator`** in `infra/k8s/base/monitoring/kustomization.yaml`, keeping source JSON modular and triggering automatic Grafana rollouts on dashboard changes.
3. **Remove the unbacked PostgreSQL panel** until a dedicated `postgres_exporter` using a least-privilege `pg_monitor` role is added (tracked as a Phase 6/9 observability backlog item).

## Plain-English Explanation
We reorganized Grafana into the exact five dashboards required by the project spec, moved each dashboard into its own `.json` file loaded by Kustomize `configMapGenerator`, removed the PostgreSQL panel that had no metrics behind it yet, and clearly marked future Phase 7 (drift) and Phase 8 (canary/retrain) panels so no dashboard claims unimplemented telemetry.

## Consequences
### Positive
- 100% of active panels are backed by real, scraped Prometheus series.
- Future Phase 7/8 panels are transparently labeled on-panel.
- Dashboard `.json` files stay maintainable and under ConfigMap size limits.

### Negative / Backlog
- PostgreSQL connection/query metrics are not yet graphed; adding `postgres_exporter` with a least-privilege `pg_monitor` user remains in the observability backlog.
