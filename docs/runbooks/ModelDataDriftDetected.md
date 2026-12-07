# Runbook: ModelDataDriftDetected

## Alert Definition
- **Alert**: `ModelDataDriftDetected`
- **Expression**: `sentinel_drift_alert_active == 1`
- **Severity**: `warning`
- **Meaning**: Evidently feature drift share exceeded `SENTINEL_DRIFT_DRIFT_SHARE_THRESHOLD` (`0.40`) across `SENTINEL_DRIFT_HYSTERESIS_WINDOWS` (`2`) consecutive evaluation windows.

## Triage Steps
1. Check `drift-monitor` status and recent MinIO HTML/JSON report link:
   ```bash
   kubectl -n sentinel-monitoring port-forward svc/drift-monitor 8086:8086
   curl -s http://localhost:8086/v1/status | jq .
   ```
2. Inspect `retrain-orchestrator` audit log to confirm whether automated retraining was accepted or suppressed:
   ```bash
   kubectl -n sentinel-mlops port-forward svc/retrain-orchestrator 8085:8085
   curl -s http://localhost:8085/v1/retrains | jq .
   ```
3. Inspect `traffic-simulator` drift injection history (`/v1/injections`) if running in dev/staging.

## Remediation
- If legitimate distribution shift: allow the triggered `retrain_on_drift` Airflow DAG to complete and evaluate the candidate model against the promotion gates.
- If upstream data pipeline corruption: pause `retrain_on_drift` in Airflow, inspect Great Expectations quarantine logs, and fix upstream schema/feature extraction.
