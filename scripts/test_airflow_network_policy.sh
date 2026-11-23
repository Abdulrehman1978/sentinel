#!/usr/bin/env bash
set -euo pipefail

AIRFLOW_POD=$(kubectl get pods -n sentinel-mlops -l app.kubernetes.io/name=airflow -o jsonpath='{.items[0].metadata.name}')
INF_POD=$(kubectl get pods -n sentinel-serving -l app.kubernetes.io/name=inference-api -o jsonpath='{.items[0].metadata.name}')

echo "=== 1. Airflow Egress Authorization Tests ==="
kubectl exec -n sentinel-mlops "${AIRFLOW_POD}" -- python3 -c '
import socket

def test_conn(host, port, timeout=3):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((host, port))
        s.close()
        return "ALLOWED (Connected)"
    except socket.timeout:
        return "BLOCKED (Timeout - Dropped by Calico NetworkPolicy)"
    except Exception as e:
        return f"REJECTED/FAILED ({type(e).__name__}: {e})"

res_pg = test_conn("postgres.sentinel-data.svc.cluster.local", 5432)
res_minio = test_conn("minio.sentinel-data.svc.cluster.local", 9000)
res_mlflow = test_conn("mlflow.sentinel-mlops.svc.cluster.local", 5000)
res_ext = test_conn("1.1.1.1", 80)
res_inf = test_conn("inference-api.sentinel-serving.svc.cluster.local", 8000)

print(f"Airflow -> Postgres (sentinel-data:5432): {res_pg}")
print(f"Airflow -> MinIO (sentinel-data:9000):    {res_minio}")
print(f"Airflow -> MLflow (sentinel-mlops:5000):   {res_mlflow}")
print(f"Airflow -> Unauthorized Ext IP (1.1.1.1:80): {res_ext}")
print(f"Airflow -> Inference API (serving:8000):     {res_inf}")
'

echo ""
echo "=== 2. Cross-Namespace Ingress Test: Can serving reach Airflow UI (8080)? ==="
kubectl exec -n sentinel-serving "${INF_POD}" -- python3 -c '
import socket

s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(3)
try:
    s.connect(("airflow.sentinel-mlops.svc.cluster.local", 8080))
    s.close()
    print("Serving -> Airflow UI (8080): ALLOWED (Currently open to cluster pods)")
except socket.timeout:
    print("Serving -> Airflow UI (8080): BLOCKED (Calico dropped packet)")
except Exception as e:
    print(f"Serving -> Airflow UI (8080): FAILED ({e})")
'
