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

sops --decrypt infra/k8s/base/data/database-credentials.enc.yaml | kubectl apply -f -
sops --decrypt infra/k8s/base/serving/database-credentials.enc.yaml | kubectl apply -f -
sops --decrypt infra/k8s/base/mlops/database-credentials.enc.yaml | kubectl apply -f -
sops --decrypt infra/k8s/base/mlops/airflow-credentials.enc.yaml | kubectl apply -f -

echo "All namespace database secrets applied successfully."
