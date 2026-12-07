# Runbook: ModelQualityDegraded

## Alert Definition
- **Alert**: `ModelQualityDegraded`
- **Expression**: `sentinel_drift_rolling_pr_auc < 0.70 and sentinel_drift_label_coverage > 0.2` (`for: 2m`)
- **Severity**: `critical`
- **Meaning**: Delayed ground-truth labels joined in `prediction_logs` show the production `champion` model's rolling PR-AUC has dropped below `0.70`.

## Triage Steps
1. Check `drift-monitor` metrics and status:
   ```bash
   kubectl -n sentinel-monitoring port-forward svc/drift-monitor 8086:8086
   curl -s http://localhost:8086/v1/status | jq .
   ```
2. Verify label arrival pipeline (`traffic-simulator` or production label ingestion) and confirm `label_coverage` is representative.
3. Verify `retrain-orchestrator` triggered `retrain_on_drift` in Airflow (`/v1/retrains`).

## Remediation
- If a recent model promotion caused the regression, initiate rollback via Argo Rollouts (`kubectl argo rollouts undo inference-api -n sentinel-serving`) or MLflow `champion` alias revert.
- Otherwise monitor the automated `retrain_on_drift` DAG run and verify candidate PR-AUC on the fixed holdout set before promotion.
