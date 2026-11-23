"""pipelines/dags/retrain_on_drift.py

Airflow DAG providing a webhook-triggered retraining wrapper invoked by the
Retrain Orchestrator when data or prediction drift is detected.
Passes drift context (drift score, drifted features, drift report URL) to retraining.
"""

from datetime import datetime

from airflow import DAG
from airflow.operators.trigger_dagrun import TriggerDagRunOperator

default_args = {
    "owner": "sentinel",
    "depends_on_past": False,
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": 0,
}

with DAG(
    dag_id="retrain_on_drift",
    default_args=default_args,
    description="Webhook-triggered retraining wrapper invoked on sustained model drift",
    schedule=None,  # Webhook-driven via orchestrator
    start_date=datetime(2026, 1, 1),
    catchup=False,
    tags=["drift", "webhook", "orchestrator", "retraining", "sentinel"],
) as dag:
    trigger_retrain_from_drift = TriggerDagRunOperator(
        task_id="trigger_retrain_with_drift_context",
        trigger_dag_id="train_evaluate_register",
        conf={
            "mode": "passing",
            "trigger_source": "drift_monitor_webhook",
            "drift_score": "{{ dag_run.conf.get('drift_score', '0.0') }}",
            "drifted_features": "{{ dag_run.conf.get('drifted_features', '[]') }}",
            "drift_report_url": "{{ dag_run.conf.get('drift_report_url', '') }}",
            "data_path": "{{ dag_run.conf.get('data_path', 's3://sentinel-dvc/data/paysim.csv') }}",
        },
        wait_for_completion=False,
        poke_interval=30,
    )
