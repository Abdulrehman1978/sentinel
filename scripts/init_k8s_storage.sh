#!/usr/bin/env bash
set -euo pipefail

export PATH="/home/abdulrehman/.local/bin:$PATH"

BLUE='\033[0;34m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_pass() { echo -e "${GREEN}[PASS]${NC} $1"; }

log_info "Waiting for postgres deployment in sentinel-data to be Ready..."
kubectl rollout status deployment/postgres -n sentinel-data --timeout=120s

PG_POD=$(kubectl get pod -n sentinel-data -l app.kubernetes.io/name=postgres -o jsonpath='{.items[0].metadata.name}')

log_info "Ensuring 'mlflow' and 'sentinel_airflow' databases exist in PostgreSQL..."
kubectl exec -n sentinel-data "$PG_POD" -- psql -U sentinel -d sentinel -tc "SELECT 1 FROM pg_database WHERE datname = 'mlflow'" | grep -q 1 || \
kubectl exec -n sentinel-data "$PG_POD" -- psql -U sentinel -d sentinel -c "CREATE DATABASE mlflow;"

AIRFLOW_CONN=$(kubectl get secret airflow-credentials -n sentinel-mlops -o jsonpath='{.data.AIRFLOW__DATABASE__SQL_ALCHEMY_CONN}' 2>/dev/null | base64 -d || true)
if [ -n "$AIRFLOW_CONN" ]; then
    AIRFLOW_PW=$(echo "$AIRFLOW_CONN" | sed -E 's/.*:\/\/airflow_user:([^@]+)@.*/\1/')
    kubectl exec -n sentinel-data "$PG_POD" -- psql -U sentinel -d sentinel -tc "SELECT 1 FROM pg_roles WHERE rolname = 'airflow_user'" | grep -q 1 || \
    kubectl exec -n sentinel-data "$PG_POD" -- psql -U sentinel -d sentinel -c "CREATE ROLE airflow_user WITH LOGIN PASSWORD '$AIRFLOW_PW';"
    kubectl exec -n sentinel-data "$PG_POD" -- psql -U sentinel -d sentinel -tc "SELECT 1 FROM pg_database WHERE datname = 'sentinel_airflow'" | grep -q 1 || \
    kubectl exec -n sentinel-data "$PG_POD" -- psql -U sentinel -d sentinel -c "CREATE DATABASE sentinel_airflow OWNER airflow_user;"
    kubectl exec -n sentinel-data "$PG_POD" -- psql -U sentinel -d sentinel -c "GRANT ALL PRIVILEGES ON DATABASE sentinel_airflow TO airflow_user;"
fi
log_pass "'mlflow' and 'sentinel_airflow' databases are initialized."

log_info "Waiting for minio deployment in sentinel-data to be Ready..."
kubectl rollout status deployment/minio -n sentinel-data --timeout=120s

log_info "Ensuring required S3 buckets exist in MinIO..."
MINIO_POD=$(kubectl get pod -n sentinel-data -l app.kubernetes.io/name=minio -o jsonpath='{.items[0].metadata.name}')

S3_USER="${AWS_ACCESS_KEY_ID:-$(kubectl get secret s3-credentials -n sentinel-data -o jsonpath='{.data.AWS_ACCESS_KEY_ID}' | base64 -d)}"
S3_PASS="${AWS_SECRET_ACCESS_KEY:-$(kubectl get secret s3-credentials -n sentinel-data -o jsonpath='{.data.AWS_SECRET_ACCESS_KEY}' | base64 -d)}"
if [ -z "$S3_USER" ] || [ -z "$S3_PASS" ]; then
    echo "ERROR: S3 credentials not found in environment or sentinel-data/s3-credentials secret." >&2
    exit 1
fi

kubectl exec -n sentinel-data "$MINIO_POD" -- mc alias set myminio http://localhost:9000 "$S3_USER" "$S3_PASS" >/dev/null 2>&1 || true
kubectl exec -n sentinel-data "$MINIO_POD" -- mc mb --ignore-existing myminio/sentinel-mlflow myminio/sentinel-dvc myminio/sentinel-drift
log_pass "S3 buckets initialized."

log_info "Configuring MinIO Prometheus metrics token..."
MINIO_TOKEN=$(kubectl exec -n sentinel-data "$MINIO_POD" -- mc admin prometheus generate myminio 2>/dev/null | awk '/bearer_token:/ {print $2}' | tr -d '\r\n')
if [ -n "$MINIO_TOKEN" ]; then
    kubectl create secret generic minio-prometheus-token \
        -n sentinel-monitoring \
        --from-literal=token="$MINIO_TOKEN" \
        --dry-run=client -o yaml | kubectl apply -f -
    kubectl rollout restart deployment/prometheus -n sentinel-monitoring 2>/dev/null || true
    log_pass "MinIO Prometheus metrics token generated and applied to sentinel-monitoring."
fi
