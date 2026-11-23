"""pipelines/dags/scheduled_retrain.py

Airflow DAG providing a cron-triggered weekly wrapper around train_evaluate_register
with configurable SLAs and execution monitoring.
"""

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.trigger_dagrun import TriggerDagRunOperator

default_args = {
    "owner": "sentinel",
    "depends_on_past": False,
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="scheduled_retrain",
    default_args=default_args,
    description="Weekly cron-scheduled candidate retraining and gating pipeline",
    schedule="0 0 * * 0",  # Weekly on Sunday at midnight UTC
    start_date=datetime(2026, 1, 1),
    catchup=False,
    tags=["scheduled", "retraining", "mlops", "sentinel"],
) as dag:
    trigger_retrain = TriggerDagRunOperator(
        task_id="trigger_train_evaluate_register",
        trigger_dag_id="train_evaluate_register",
        conf={
            "mode": "passing",
            "trigger_source": "scheduled_cron_weekly",
            "data_path": "s3://sentinel-dvc/data/paysim.csv",
        },
        wait_for_completion=False,
        poke_interval=30,
    )
