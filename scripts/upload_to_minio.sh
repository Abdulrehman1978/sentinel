#!/bin/bash
set -euo pipefail

MLFLOW_POD=$(kubectl get pod -n sentinel-mlops -l app.kubernetes.io/name=mlflow -o jsonpath="{.items[0].metadata.name}")

cat << 'EOF' > /tmp/upload_helper.py
import sys
import boto3

s3 = boto3.client(
    "s3",
    endpoint_url="http://minio.sentinel-data.svc.cluster.local:9000",
    aws_access_key_id="minioadmin",
    aws_secret_access_key="minioadmin_password",
)
print("Uploading stdin stream to sentinel-dvc/data/paysim.csv...")
s3.upload_fileobj(sys.stdin.buffer, "sentinel-dvc", "data/paysim.csv")
print("Upload completed successfully!")
EOF

kubectl cp /tmp/upload_helper.py sentinel-mlops/${MLFLOW_POD}:/tmp/upload_helper.py
cat /home/abdulrehman/sentinel/data/raw/paysim.csv | kubectl exec -i -n sentinel-mlops ${MLFLOW_POD} -- python3 /tmp/upload_helper.py
