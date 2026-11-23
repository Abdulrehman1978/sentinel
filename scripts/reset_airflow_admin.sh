#!/usr/bin/env bash
set -euo pipefail

AIRFLOW_POD=$(kubectl get pods -n sentinel-mlops -l app.kubernetes.io/name=airflow -o jsonpath='{.items[0].metadata.name}')

kubectl exec -n sentinel-mlops "${AIRFLOW_POD}" -- python3 -c '
import os, subprocess
pw = os.environ.get("AIRFLOW_ADMIN_PASSWORD")
if not pw:
    raise RuntimeError("AIRFLOW_ADMIN_PASSWORD not set")
cmd = ["airflow", "users", "reset-password", "--username", "admin", "--password", pw]
res = subprocess.run(cmd, capture_output=True, text=True)
if res.returncode == 0:
    print("Password reset successful in metadata DB")
else:
    print(f"Password reset failed: {res.stderr}")
    exit(res.returncode)
'
