#!/bin/bash
set -euo pipefail

MODE="${1:-passing}"
MEM_LIMIT="${2:-3072Mi}"
DATA_PATH="${3:-s3://sentinel-dvc/data/paysim.csv}"
REQUEST_MEM="${4:-128Mi}"
GIT_SHA="${5:-4491fab4bab5b7ef168057433db681182fbdcff3}"

CONF=$(cat <<EOF
{"mode":"${MODE}","limit_memory":"${MEM_LIMIT}","request_memory":"${REQUEST_MEM}","data_path":"${DATA_PATH}","git_commit_sha":"${GIT_SHA}"}
EOF
)

echo "Triggering continuous_retraining_and_gating with conf: ${CONF}"
kubectl exec -n sentinel-mlops deploy/airflow -- airflow dags trigger continuous_retraining_and_gating -c "${CONF}"
