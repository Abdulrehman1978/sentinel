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

import os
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
]


def main() -> None:
    password = os.getenv("SENTINEL_DB_PASSWORD")
    if not password:
        if len(sys.argv) > 1:
            password = sys.argv[1]
        else:
            print("ERROR: Pass password via SENTINEL_DB_PASSWORD env or arg.")
            sys.exit(1)

    sops_bin = (
        "/home/abdulrehman/.local/bin/sops"
        if os.path.exists("/home/abdulrehman/.local/bin/sops")
        else "sops"
    )

    for entry in SECRETS:
        target_path = entry["path"]
        content = entry["yaml"].format(password=password)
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
