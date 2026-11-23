"""pipelines/dags/retrain_and_gate.py

Airflow DAG orchestrating candidate retraining and automated evaluation gating
via KubernetesPodOperator in sentinel-mlops namespace.
"""

from datetime import datetime

from airflow import DAG
from airflow.providers.cncf.kubernetes.operators.pod import KubernetesPodOperator
from kubernetes.client import models as k8s

default_args = {
    "owner": "sentinel",
    "depends_on_past": False,
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": 0,
}

with DAG(
    dag_id="continuous_retraining_and_gating",
    default_args=default_args,
    description=(
        "Automated retraining pipeline with isolated KubernetesPodOperator evaluation gates"
    ),
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    tags=["mlops", "sentinel", "retraining", "gates"],
) as dag:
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

    # Dynamic resource limits (e.g. 256Mi triggers Linux OOM killer for oom_test mode)
    training_pod_task = KubernetesPodOperator(
        task_id="retrain_and_evaluate_candidate",
        name="retrain-candidate-pod",
        namespace="sentinel-mlops",
        image="sentinel-training:latest",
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
            k8s.V1EnvVar(name="AWS_ACCESS_KEY_ID", value="minioadmin"),
            k8s.V1EnvVar(name="AWS_SECRET_ACCESS_KEY", value="minioadmin_password"),
            k8s.V1EnvVar(
                name="GIT_COMMIT_SHA",
                value=(
                    "{{ dag_run.conf.get('git_commit_sha', "
                    "'178de445d0c7f38b92dfcdbc1f1057f67da7623e') }}"
                ),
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
            "{{ dag_run.conf.get('git_commit_sha', '178de445d0c7f38b92dfcdbc1f1057f67da7623e') }}",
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
    )
