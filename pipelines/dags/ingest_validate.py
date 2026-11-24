"""pipelines/dags/ingest_validate.py

Airflow DAG orchestrating data ingestion and contract validation via Great Expectations.
Enforces fail-closed data quality gates before datasets are permitted into training.
"""

import os
from datetime import datetime

from airflow import DAG
from airflow.providers.cncf.kubernetes.operators.pod import KubernetesPodOperator
from kubernetes.client import models as k8s

DEFAULT_TRAINING_IMAGE = "ghcr.io/abdulrehman1978/sentinel-training:5af1132"
TRAINING_IMAGE = os.environ.get("SENTINEL_TRAINING_IMAGE", DEFAULT_TRAINING_IMAGE)

default_args = {
    "owner": "sentinel",
    "depends_on_past": False,
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": 0,
}

with DAG(
    dag_id="ingest_validate",
    default_args=default_args,
    description="Data ingestion and Great Expectations data quality contract verification",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    tags=["data-engineering", "validation", "contracts", "sentinel"],
) as dag:
    pod_security_context = k8s.V1PodSecurityContext(
        run_as_non_root=True,
        run_as_user=10001,
        run_as_group=10001,
        seccomp_profile=k8s.V1SeccompProfile(type="RuntimeDefault"),
    )

    container_security_context = k8s.V1SecurityContext(
        allow_privilege_escalation=False,
        capabilities=k8s.V1Capabilities(drop=["ALL"]),
        read_only_root_filesystem=False,
    )

    validate_data_contract_task = KubernetesPodOperator(
        task_id="validate_data_contract",
        name="validate-data-contract-pod",
        namespace="sentinel-mlops",
        image=TRAINING_IMAGE,
        image_pull_policy="IfNotPresent",
        in_cluster=True,
        startup_timeout_seconds=300,
        service_account_name="airflow",
        security_context=pod_security_context,
        container_security_context=container_security_context,
        labels={
            "app.kubernetes.io/name": "sentinel-training",
            "app.kubernetes.io/part-of": "sentinel",
            "app.kubernetes.io/component": "data-validation",
        },
        env_vars=[
            k8s.V1EnvVar(
                name="MLFLOW_S3_ENDPOINT_URL",
                value="http://minio.sentinel-data.svc.cluster.local:9000",
            ),
            k8s.V1EnvVar(
                name="AWS_ACCESS_KEY_ID",
                value_from=k8s.V1EnvVarSource(
                    secret_key_ref=k8s.V1SecretKeySelector(
                        name="s3-credentials",
                        key="AWS_ACCESS_KEY_ID",
                    )
                ),
            ),
            k8s.V1EnvVar(
                name="AWS_SECRET_ACCESS_KEY",
                value_from=k8s.V1EnvVarSource(
                    secret_key_ref=k8s.V1SecretKeySelector(
                        name="s3-credentials",
                        key="AWS_SECRET_ACCESS_KEY",
                    )
                ),
            ),
        ],
        cmds=["python3", "-m", "pipelines.validation.suite"],
        arguments=[
            "--data-path",
            "{{ dag_run.conf.get('data_path', 's3://sentinel-dvc/data/paysim.csv') }}",
            "--min-step",
            "{{ dag_run.conf.get('min_step', '1') }}",
            "--max-step",
            "{{ dag_run.conf.get('max_step', '743') }}",
            "--sample-rows",
            "{{ dag_run.conf.get('sample_rows', '10000') }}",
        ],
        container_resources=k8s.V1ResourceRequirements(
            requests={"memory": "256Mi", "cpu": "200m"},
            limits={"memory": "1024Mi", "cpu": "500m"},
        ),
        get_logs=True,
        log_events_on_failure=True,
        is_delete_operator_pod=False,
        on_finish_action="keep_pod",
    )
