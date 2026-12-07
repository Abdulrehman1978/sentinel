#!/usr/bin/env bash
set -euo pipefail

# scripts/apply_secrets.sh
# Decrypts SOPS secrets and applies them to their respective namespaces in the kind cluster.

export SOPS_AGE_KEY_FILE="${SOPS_AGE_KEY_FILE:-$HOME/.sentinel/age.key}"
export PATH="/home/abdulrehman/.local/bin:$PATH"

if [ ! -f "$SOPS_AGE_KEY_FILE" ]; then
    echo "ERROR: SOPS age key file not found at $SOPS_AGE_KEY_FILE"
    exit 1
fi

echo "Applying SOPS secrets to cluster using key $SOPS_AGE_KEY_FILE..."

# Database credentials
sops --decrypt infra/k8s/base/data/database-credentials.enc.yaml | kubectl apply -f -
sops --decrypt infra/k8s/base/serving/database-credentials.enc.yaml | kubectl apply -f -
sops --decrypt infra/k8s/base/mlops/database-credentials.enc.yaml | kubectl apply -f -
sops --decrypt infra/k8s/base/mlops/airflow-credentials.enc.yaml | kubectl apply -f -

# S3 credentials
sops --decrypt infra/k8s/base/data/s3-credentials.enc.yaml | kubectl apply -f -
sops --decrypt infra/k8s/base/serving/s3-credentials.enc.yaml | kubectl apply -f -
sops --decrypt infra/k8s/base/mlops/s3-credentials.enc.yaml | kubectl apply -f -

# Monitoring secrets
sops --decrypt infra/k8s/base/monitoring/alert-logger-secret.enc.yaml | kubectl apply -f -
sops --decrypt infra/k8s/base/monitoring/alertmanager-secret.enc.yaml | kubectl apply -f -
sops --decrypt infra/k8s/base/monitoring/grafana-secret.enc.yaml | kubectl apply -f -
sops --decrypt infra/k8s/base/monitoring/minio-prometheus-token.enc.yaml | kubectl apply -f -

# Phase 7 service secrets
sops --decrypt infra/k8s/base/serving/traffic-simulator-db-secret.enc.yaml | kubectl apply -f -
sops --decrypt infra/k8s/base/monitoring/drift-monitor-db-secret.enc.yaml | kubectl apply -f -
sops --decrypt infra/k8s/base/monitoring/s3-credentials.enc.yaml | kubectl apply -f -
sops --decrypt infra/k8s/base/mlops/retrain-orchestrator-secret.enc.yaml | kubectl apply -f -

echo "All namespace SOPS secrets applied successfully."
