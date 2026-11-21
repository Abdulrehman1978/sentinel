#!/usr/bin/env bash
set -euo pipefail

export PATH="/home/abdulrehman/.local/bin:$PATH"

BLUE='\033[0;34m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_pass() { echo -e "${GREEN}[PASS]${NC} $1"; }

log_info "Setting up temporary port-forwards to Kubernetes MLflow and MinIO..."
kubectl port-forward -n sentinel-mlops svc/mlflow 5000:5000 >/dev/null 2>&1 &
PF_MLFLOW=$!
kubectl port-forward -n sentinel-data svc/minio 9000:9000 >/dev/null 2>&1 &
PF_MINIO=$!

cleanup() {
    log_info "Terminating background port-forwards..."
    kill $PF_MLFLOW 2>/dev/null || true
    kill $PF_MINIO 2>/dev/null || true
}
trap cleanup EXIT

sleep 3

export MLFLOW_TRACKING_URI="http://localhost:5000"
export MLFLOW_S3_ENDPOINT_URL="http://localhost:9000"
export AWS_ACCESS_KEY_ID="minioadmin"
export AWS_SECRET_ACCESS_KEY="minioadmin_password"
export PYTHONPATH="."

log_info "Training models and registering champion model in MLflow..."
.venv/bin/python pipelines/training/train.py --data-path data/raw/paysim.csv --register-champion

log_pass "Champion model successfully trained, logged, and registered!"
