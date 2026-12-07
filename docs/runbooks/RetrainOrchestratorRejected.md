# Runbook: RetrainOrchestratorRejected

## Alert Definition
- **Alert**: `RetrainOrchestratorRejected`
- **Expression**: `increase(sentinel_retrain_triggers_total{outcome="rejected"}[15m]) > 0`
- **Severity**: `warning`
- **Meaning**: `retrain-orchestrator` rejected one or more retrain webhook/manual requests due to cooldown, daily retrain cap (`MAX_RETRAINS_PER_DAY`), duplicate alert fingerprint, or Airflow API failure.

## Triage Steps
1. Inspect the audit trail in `retrain-orchestrator`:
   ```bash
   kubectl -n sentinel-mlops port-forward svc/retrain-orchestrator 8085:8085
   curl -s http://localhost:8085/v1/retrains | jq .
   ```
2. Check the `decision` and `reason` fields:
   - `cooldown_active` / `daily_cap_reached` / `duplicate_fingerprint`: expected safety guardrails preventing retrain storms.
   - `airflow_error`: check `airflow` pod health and `retrain_bot` credentials.

## Remediation
- If `cooldown_active` or `daily_cap_reached` during an emergency incident, wait for cooldown or adjust `SENTINEL_RETRAIN_COOLDOWN_SECONDS` / `SENTINEL_RETRAIN_MAX_RETRAINS_PER_DAY` via GitOps PR.
- If `airflow_error`, inspect `kubectl -n sentinel-mlops logs deploy/airflow` and `kubectl -n sentinel-mlops logs deploy/retrain-orchestrator`.
