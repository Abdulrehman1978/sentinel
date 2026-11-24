"""pipelines/dags/retrain_and_gate.py

Airflow DAG orchestrating candidate retraining and automated evaluation gating
via KubernetesPodOperator in sentinel-mlops namespace.
Exposes both continuous_retraining_and_gating and train_evaluate_register.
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


def build_retraining_dag(dag_id: str, description: str, tags: list[str]) -> DAG:
    """Factory function generating idempotent retraining and gating DAGs."""
    dag_instance = DAG(
        dag_id=dag_id,
        default_args=default_args,
        description=description,
        schedule=None,
        start_date=datetime(2026, 1, 1),
        catchup=False,
        tags=tags,
    )

    # Enforce Pod Security Standards: restricted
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

    with dag_instance:
        KubernetesPodOperator(
            task_id="retrain_and_evaluate_candidate",
            name="retrain-candidate-pod",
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
            },
            env_vars=[
                k8s.V1EnvVar(
                    name="MLFLOW_TRACKING_URI",
                    value="http://mlflow.sentinel-mlops.svc.cluster.local:5000",
                ),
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
                k8s.V1EnvVar(
                    name="GIT_COMMIT_SHA",
                    value="{{ dag_run.conf.get('git_commit_sha', '') }}",
                ),
            ],
            cmds=["python3", "-m", "pipelines.training.retrain_and_gate"],
            arguments=[
                "--mode",
                "{{ dag_run.conf.get('mode', 'passing') }}",
                "--data-path",
                "{{ dag_run.conf.get('data_path', 's3://sentinel-dvc/data/paysim.csv') }}",
                "--output-dir",
                "/app/results",
                "--git-sha",
                "{{ dag_run.conf.get('git_commit_sha', '') }}",
                "--register-challenger",
            ],
            container_resources=k8s.V1ResourceRequirements(
                requests={
                    "memory": "{{ dag_run.conf.get('request_memory', '512Mi') }}",
                    "cpu": "250m",
                },
                limits={
                    "memory": "{{ dag_run.conf.get('limit_memory', '3072Mi') }}",
                    "cpu": "1000m",
                },
            ),
            get_logs=True,
            log_events_on_failure=True,
            is_delete_operator_pod=False,
            on_finish_action="keep_pod",
        )

    return dag_instance


dag = build_retraining_dag(
    "continuous_retraining_and_gating",
    "Automated retraining pipeline with isolated KubernetesPodOperator evaluation gates",
    ["mlops", "sentinel", "retraining", "gates"],
)

train_evaluate_register = build_retraining_dag(
    "train_evaluate_register",
    "Candidate model retraining, 8 pure evaluation gates, and registry promotion",
    ["mlops", "sentinel", "retraining", "promotion", "gates"],
)
