# Runbook: ModelDataDriftDetected

## Alert Definition
- **Alert**: `ModelDataDriftDetected`
- **Expression**: `sentinel_drift_alert_active == 1`
- **Severity**: `warning`
- **Meaning**: for `SENTINEL_DRIFT_HYSTERESIS_WINDOWS` (`2` in the dev overlay) consecutive evaluation windows,
  at least one of these held (ADR-0024):
  - **Feature drift:** the share of features with PSI ≥ `SENTINEL_DRIFT_PSI_THRESHOLD` (`0.2`) reached
    `SENTINEL_DRIFT_DRIFT_SHARE_THRESHOLD` (`0.4`, i.e. at least 2 of the 4 monitored features).
  - **Score drift:** the two-sample KS test on `fraud_probability` gave p < `SENTINEL_DRIFT_KS_P_VALUE_THRESHOLD`
    (`0.01`) **and** a KS statistic ≥ `SENTINEL_DRIFT_KS_STATISTIC_THRESHOLD` (`0.1`).
- **Which one fired:** `/v1/status` → `last_result.feature_drifted` / `last_result.prediction_drifted`, plus
  `feature_scores` (PSI per feature) and `prediction_drift_score` / `prediction_ks_p_value`.

## Triage Steps
1. Check `drift-monitor` status and recent MinIO HTML/JSON report link:
   ```bash
   kubectl -n sentinel-monitoring port-forward svc/drift-monitor 8086:8086
   curl -s http://localhost:8086/v1/status | jq .
   ```
2. Inspect `retrain-orchestrator` audit log to confirm whether automated retraining was accepted or suppressed:
   ```bash
   kubectl -n sentinel-mlops port-forward svc/retrain-orchestrator 8085:8085
   TOKEN=$(kubectl -n sentinel-mlops get secret retrain-orchestrator-secret \
     -o jsonpath='{.data.SENTINEL_RETRAIN_AUTH_TOKEN}' | base64 -d)
   curl -s -H "Authorization: Bearer ${TOKEN}" http://localhost:8085/v1/retrains | jq .
   ```
3. Inspect `traffic-simulator` drift injection history (`/v1/injections`) if running in dev/staging.

4. Score drift with stable features (`prediction_drifted` true, `feature_drifted` false) points to concept
   drift or a model change: check `/v1/model` on the inference API for a recent promotion before retraining.

## Remediation
- If legitimate distribution shift: allow the triggered `retrain_on_drift` Airflow DAG to complete and evaluate the candidate model against the promotion gates.
- If upstream data pipeline corruption: pause `retrain_on_drift` in Airflow, inspect Great Expectations quarantine logs, and fix upstream schema/feature extraction.
