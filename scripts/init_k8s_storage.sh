#!/usr/bin/env bash
set -euo pipefail

export PATH="/home/abdulrehman/.local/bin:$PATH"

BLUE='\033[0;34m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_pass() { echo -e "${GREEN}[PASS]${NC} $1"; }

log_info "Waiting for postgres pod in sentinel-data to be Ready..."
kubectl wait --for=condition=Ready pod -l app.kubernetes.io/name=postgres -n sentinel-data --timeout=60s

PG_POD=$(kubectl get pod -n sentinel-data -l app.kubernetes.io/name=postgres -o jsonpath='{.items[0].metadata.name}')

log_info "Ensuring 'mlflow' database exists in PostgreSQL..."
kubectl exec -n sentinel-data "$PG_POD" -- psql -U sentinel -d sentinel -tc "SELECT 1 FROM pg_database WHERE datname = 'mlflow'" | grep -q 1 || \
kubectl exec -n sentinel-data "$PG_POD" -- psql -U sentinel -d sentinel -c "CREATE DATABASE mlflow;"
log_pass "'mlflow' database is initialized."

log_info "Waiting for minio pod in sentinel-data to be Ready..."
kubectl wait --for=condition=Ready pod -l app.kubernetes.io/name=minio -n sentinel-data --timeout=60s

log_info "Ensuring required S3 buckets exist in MinIO..."
kubectl port-forward -n sentinel-data svc/minio 9000:9000 >/dev/null 2>&1 &
PF_PID=$!
sleep 2

S3_USER="${AWS_ACCESS_KEY_ID:-$(kubectl get secret s3-credentials -n sentinel-data -o jsonpath='{.data.AWS_ACCESS_KEY_ID}' 2>/dev/null | base64 -d || echo "minioadmin")}"
S3_PASS="${AWS_SECRET_ACCESS_KEY:-$(kubectl get secret s3-credentials -n sentinel-data -o jsonpath='{.data.AWS_SECRET_ACCESS_KEY}' 2>/dev/null | base64 -d || echo "minioadmin_password")}"

MLFLOW_S3_ENDPOINT_URL="http://localhost:9000" AWS_ACCESS_KEY_ID="$S3_USER" AWS_SECRET_ACCESS_KEY="$S3_PASS" .venv/bin/python scripts/init_storage.py

kill $PF_PID 2>/dev/null || true
log_pass "S3 buckets initialized."
