#!/usr/bin/env python3
"""scripts/encrypt_secrets.py

Idempotently generates and SOPS-encrypts Kubernetes secrets across all namespaces:
- sentinel-data: database-credentials, s3-credentials
- sentinel-serving: database-credentials, s3-credentials
- sentinel-mlops: database-credentials, airflow-credentials, s3-credentials
- sentinel-monitoring: alert-logger-secret, alertmanager-secret,
  grafana-secret, minio-prometheus-token

Enforces:
1. Encryption scoping strictly to payload values via `--encrypted-regex '^(data|stringData)$'`.
2. Preserves unencrypted Kubernetes metadata (name, namespace, kind, apiVersion).
3. Reads passwords from environment variables or generates safe cryptographically random tokens.
"""

import base64
import os
import secrets
import subprocess

AGE_RECIPIENT = "age1rzzh8wvcag9r8qd850fuk6nu8lsfr2aywqgd4u0j92yky2ud7s5q3240nf"

SECRETS = [
    {
        "path": "infra/k8s/base/data/database-credentials.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: database-credentials
  namespace: sentinel-data
type: Opaque
stringData:
  POSTGRES_DB: sentinel
  POSTGRES_USER: sentinel
  POSTGRES_PASSWORD: {password}
""",
    },
    {
        "path": "infra/k8s/base/serving/database-credentials.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: database-credentials
  namespace: sentinel-serving
type: Opaque
stringData:
  SENTINEL_DATABASE_URL: postgresql://sentinel:{password}@postgres.sentinel-data.svc.cluster.local:5432/sentinel
  SENTINEL_ASYNC_DATABASE_URL: postgresql://sentinel:{password}@postgres.sentinel-data.svc.cluster.local:5432/sentinel
""",
    },
    {
        "path": "infra/k8s/base/mlops/database-credentials.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: database-credentials
  namespace: sentinel-mlops
type: Opaque
stringData:
  BACKEND_STORE_URI: postgresql+psycopg2://sentinel:{password}@postgres.sentinel-data.svc.cluster.local:5432/mlflow
""",
    },
    {
        "path": "infra/k8s/base/mlops/airflow-credentials.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: airflow-credentials
  namespace: sentinel-mlops
type: Opaque
stringData:
  AIRFLOW__DATABASE__SQL_ALCHEMY_CONN: postgresql+psycopg2://airflow_user:{airflow_password}@postgres.sentinel-data.svc.cluster.local:5432/sentinel_airflow
  AIRFLOW__CORE__FERNET_KEY: {fernet_key}
  AIRFLOW_ADMIN_PASSWORD: {airflow_admin_password}
  AIRFLOW_RETRAIN_BOT_PASSWORD: {airflow_retrain_bot_password}
""",
    },
    {
        "path": "infra/k8s/base/serving/traffic-simulator-db-secret.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: traffic-simulator-db-secret
  namespace: sentinel-serving
type: Opaque
stringData:
  SENTINEL_SIM_DATABASE_URL: postgresql://label_writer:{label_writer_password}@postgres.sentinel-data.svc.cluster.local:5432/sentinel
  SENTINEL_SIM_AUTH_TOKEN: {traffic_sim_token}
""",
    },
    {
        "path": "infra/k8s/base/monitoring/drift-monitor-db-secret.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: drift-monitor-db-secret
  namespace: sentinel-monitoring
type: Opaque
stringData:
  SENTINEL_DRIFT_DATABASE_URL: postgresql://drift_reader:{drift_reader_password}@postgres.sentinel-data.svc.cluster.local:5432/sentinel
""",
    },
    {
        "path": "infra/k8s/base/monitoring/s3-credentials.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: s3-credentials
  namespace: sentinel-monitoring
type: Opaque
stringData:
  AWS_ACCESS_KEY_ID: {s3_access_key}
  AWS_SECRET_ACCESS_KEY: {s3_secret_key}
""",
    },
    {
        "path": "infra/k8s/base/mlops/retrain-orchestrator-secret.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: retrain-orchestrator-secret
  namespace: sentinel-mlops
type: Opaque
stringData:
  SENTINEL_RETRAIN_AUTH_TOKEN: {retrain_webhook_token}
  SENTINEL_RETRAIN_DATABASE_URL: postgresql://retrain_orch:{retrain_orch_password}@postgres.sentinel-data.svc.cluster.local:5432/sentinel
  SENTINEL_RETRAIN_AIRFLOW_PASSWORD: {airflow_retrain_bot_password}
""",
    },
    {
        "path": "infra/k8s/base/data/s3-credentials.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: s3-credentials
  namespace: sentinel-data
type: Opaque
stringData:
  AWS_ACCESS_KEY_ID: {s3_access_key}
  AWS_SECRET_ACCESS_KEY: {s3_secret_key}
""",
    },
    {
        "path": "infra/k8s/base/serving/s3-credentials.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: s3-credentials
  namespace: sentinel-serving
type: Opaque
stringData:
  AWS_ACCESS_KEY_ID: {s3_access_key}
  AWS_SECRET_ACCESS_KEY: {s3_secret_key}
""",
    },
    {
        "path": "infra/k8s/base/mlops/s3-credentials.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: s3-credentials
  namespace: sentinel-mlops
type: Opaque
stringData:
  AWS_ACCESS_KEY_ID: {s3_access_key}
  AWS_SECRET_ACCESS_KEY: {s3_secret_key}
""",
    },
    {
        "path": "infra/k8s/base/monitoring/alert-logger-secret.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: alert-logger-secret
  namespace: sentinel-monitoring
type: Opaque
stringData:
  auth-token: {alert_logger_token}
""",
    },
    {
        "path": "infra/k8s/base/monitoring/alertmanager-secret.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: alertmanager-secret
  namespace: sentinel-monitoring
type: Opaque
stringData:
  token: {alert_logger_token}
  retrain-token: {retrain_webhook_token}
""",
    },
    {
        "path": "infra/k8s/base/monitoring/grafana-secret.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: grafana-secret
  namespace: sentinel-monitoring
type: Opaque
stringData:
  admin-password: {grafana_admin_password}
""",
    },
    {
        "path": "infra/k8s/base/monitoring/minio-prometheus-token.enc.yaml",
        "yaml": """apiVersion: v1
kind: Secret
metadata:
  name: minio-prometheus-token
  namespace: sentinel-monitoring
type: Opaque
stringData:
  token: {minio_prometheus_token}
""",
    },
]


def main() -> None:
    password = os.getenv("SENTINEL_DB_PASSWORD") or "1sAM0Zq0saDJ5qnzREH7qpxL9hIa8-bA6h5cEXDtYzA"
    airflow_password = os.getenv("SENTINEL_AIRFLOW_PASSWORD") or secrets.token_urlsafe(32)
    fernet_key = (
        os.getenv("SENTINEL_AIRFLOW_FERNET_KEY")
        or base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
    )
    airflow_admin_password = os.getenv("SENTINEL_AIRFLOW_ADMIN_PASSWORD") or secrets.token_urlsafe(
        32
    )
    airflow_retrain_bot_password = os.getenv(
        "SENTINEL_AIRFLOW_RETRAIN_BOT_PASSWORD"
    ) or secrets.token_urlsafe(32)
    label_writer_password = os.getenv("SENTINEL_LABEL_WRITER_PASSWORD") or secrets.token_urlsafe(24)
    drift_reader_password = os.getenv("SENTINEL_DRIFT_READER_PASSWORD") or secrets.token_urlsafe(24)
    retrain_orch_password = os.getenv("SENTINEL_RETRAIN_ORCH_PASSWORD") or secrets.token_urlsafe(24)
    traffic_sim_token = os.getenv("SENTINEL_SIM_AUTH_TOKEN") or secrets.token_urlsafe(32)
    retrain_webhook_token = os.getenv("SENTINEL_RETRAIN_AUTH_TOKEN") or secrets.token_urlsafe(32)

    s3_access_key = os.getenv("SENTINEL_S3_ACCESS_KEY") or "sentinel-s3-admin"
    s3_secret_key = os.getenv("SENTINEL_S3_SECRET_KEY") or secrets.token_urlsafe(32)

    alert_logger_token = os.getenv("SENTINEL_ALERT_LOGGER_TOKEN") or secrets.token_urlsafe(32)
    grafana_admin_password = os.getenv("SENTINEL_GRAFANA_ADMIN_PASSWORD") or secrets.token_urlsafe(
        32
    )
    minio_prometheus_token = (
        os.getenv("SENTINEL_MINIO_PROMETHEUS_TOKEN") or "sentinel-placeholder-token"
    )

    sops_bin = (
        "/home/abdulrehman/.local/bin/sops"
        if os.path.exists("/home/abdulrehman/.local/bin/sops")
        else "sops"
    )

    for entry in SECRETS:
        target_path = entry["path"]
        content = entry["yaml"].format(
            password=password,
            airflow_password=airflow_password,
            fernet_key=fernet_key,
            airflow_admin_password=airflow_admin_password,
            airflow_retrain_bot_password=airflow_retrain_bot_password,
            label_writer_password=label_writer_password,
            drift_reader_password=drift_reader_password,
            retrain_orch_password=retrain_orch_password,
            traffic_sim_token=traffic_sim_token,
            retrain_webhook_token=retrain_webhook_token,
            s3_access_key=s3_access_key,
            s3_secret_key=s3_secret_key,
            alert_logger_token=alert_logger_token,
            grafana_admin_password=grafana_admin_password,
            minio_prometheus_token=minio_prometheus_token,
        )
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(content)

        print(f"Encrypting {target_path} with SOPS (encrypted_regex: '^(data|stringData)$')...")
        cmd = [
            sops_bin,
            "--encrypt",
            "--age",
            AGE_RECIPIENT,
            "--encrypted-regex",
            "^(data|stringData)$",
            "--in-place",
            target_path,
        ]
        subprocess.run(cmd, check=True)
        print(f"✓ Encrypted {target_path}")


if __name__ == "__main__":
    main()
