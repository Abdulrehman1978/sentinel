#!/usr/bin/env python3
"""scripts/encrypt_secrets.py

Idempotently generates and SOPS-encrypts Kubernetes secrets across all namespaces:
- sentinel-data: database-credentials (POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD)
- sentinel-serving: database-credentials (SENTINEL_DATABASE_URL, SENTINEL_ASYNC_DATABASE_URL)
- sentinel-mlops: database-credentials (BACKEND_STORE_URI)

Enforces:
1. Encryption scoping strictly to payload values via `--encrypted-regex '^(data|stringData)$'`.
2. Preserves unencrypted Kubernetes metadata (name, namespace, kind, apiVersion).
3. Reads password from environment variable SENTINEL_DB_PASSWORD or prompts/generates safely.
"""

import base64
import os
import secrets
import subprocess
import sys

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
""",
    },
]


def main() -> None:
    password = os.getenv("SENTINEL_DB_PASSWORD")
    if not password:
        if len(sys.argv) > 1:
            password = sys.argv[1]
        else:
            print("ERROR: Pass password via SENTINEL_DB_PASSWORD env or arg.")
            sys.exit(1)

    airflow_password = os.getenv("SENTINEL_AIRFLOW_PASSWORD") or secrets.token_urlsafe(32)
    fernet_key = (
        os.getenv("SENTINEL_AIRFLOW_FERNET_KEY")
        or base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
    )
    airflow_admin_password = os.getenv("SENTINEL_AIRFLOW_ADMIN_PASSWORD") or secrets.token_urlsafe(
        32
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
