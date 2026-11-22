#!/usr/bin/env bash
set -euo pipefail

AIRFLOW_POD=$(kubectl get pods -n sentinel-mlops -l app.kubernetes.io/name=airflow -o jsonpath='{.items[0].metadata.name}')
ADMIN_PW=$(kubectl get secret -n sentinel-mlops airflow-credentials -o jsonpath='{.data.AIRFLOW_ADMIN_PASSWORD}' | base64 -d)

kubectl exec -n sentinel-mlops "${AIRFLOW_POD}" -- python3 -c '
import urllib.request, base64, os

admin_pw = os.environ.get("AIRFLOW_ADMIN_PASSWORD")
auth = base64.b64encode(f"admin:{admin_pw}".encode("utf-8")).decode("ascii")
req = urllib.request.Request("http://127.0.0.1:8080/api/v1/dags", headers={"Authorization": f"Basic {auth}"})

with urllib.request.urlopen(req) as resp:
    print(f"Authenticated API Request: HTTP {resp.status} (Access Granted via SOPS password)")

bad_auth = base64.b64encode(b"admin:invalid_password").decode("ascii")
bad_req = urllib.request.Request("http://127.0.0.1:8080/api/v1/dags", headers={"Authorization": f"Basic {bad_auth}"})
try:
    urllib.request.urlopen(bad_req)
    print("ERROR: Invalid password was accepted!")
except urllib.error.HTTPError as e:
    print(f"Unauthenticated / Bad Password: HTTP {e.code} (Access Denied as expected)")
'
