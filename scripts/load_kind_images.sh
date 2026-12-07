#!/usr/bin/env bash
set -euo pipefail

# scripts/load_kind_images.sh
# Dev shortcut (ADR-0008): builds/pulls and loads GHCR-tagged images into the local Kind node
# so pods start cleanly even when GHCR packages are private or after CI tag bumps.

export PATH="${HOME}/.local/bin:/usr/local/bin:$PATH"
CLUSTER_NAME="${KIND_CLUSTER_NAME:-sentinel}"

if ! kind get clusters 2>/dev/null | grep -q "^${CLUSTER_NAME}$"; then
    echo "ERROR: Kind cluster '${CLUSTER_NAME}' is not running." >&2
    exit 1
fi

TRAINING_IMAGE=$(grep -E 'DEFAULT_TRAINING_IMAGE\s*=' pipelines/dags/retrain_and_gate.py | head -n1 | sed -E 's/.*"([^"]+)".*/\1/')
ALERT_LOGGER_IMAGE=$(grep -E 'image:\s*ghcr.io/.*/sentinel-alert-logger:' infra/k8s/base/monitoring/alert-logger.yaml | head -n1 | awk '{print $2}')

dev_tag_for() {
    local img="$1"
    awk -v img="$img" '$0 ~ img {found=1; next} found && /newTag:/ {print $2; exit}' infra/k8s/overlays/dev/kustomization.yaml
}

INFERENCE_IMAGE="ghcr.io/abdulrehman1978/sentinel-inference-api:$(dev_tag_for sentinel-inference-api)"
TRAFFIC_SIM_IMAGE="ghcr.io/abdulrehman1978/sentinel-traffic-simulator:$(dev_tag_for sentinel-traffic-simulator)"
DRIFT_MONITOR_IMAGE="ghcr.io/abdulrehman1978/sentinel-drift-monitor:$(dev_tag_for sentinel-drift-monitor)"
RETRAIN_ORCH_IMAGE="ghcr.io/abdulrehman1978/sentinel-retrain-orchestrator:$(dev_tag_for sentinel-retrain-orchestrator)"

load_or_build() {
    local image="$1"
    local dockerfile="$2"
    local extra_args="${3:-}"
    echo "[INFO] Ensuring ${image} is loaded into kind '${CLUSTER_NAME}'..."
    if ! docker image inspect "${image}" >/dev/null 2>&1; then
        if ! docker pull "${image}" >/dev/null 2>&1; then
            echo "[INFO] Building ${image} locally from ${dockerfile}..."
            # shellcheck disable=SC2086
            docker build -f "${dockerfile}" ${extra_args} -t "${image}" .
        fi
    fi
    kind load docker-image "${image}" --name "${CLUSTER_NAME}"
}

if [ -n "${TRAINING_IMAGE}" ]; then
    GIT_SHA=$(git rev-parse HEAD 2>/dev/null || echo "")
    load_or_build "${TRAINING_IMAGE}" "pipelines/training/Dockerfile" "--build-arg GIT_COMMIT_SHA=${GIT_SHA}"
fi
if [ -n "${ALERT_LOGGER_IMAGE}" ]; then
    load_or_build "${ALERT_LOGGER_IMAGE}" "services/alert-logger/Dockerfile"
fi
for pair in \
    "${INFERENCE_IMAGE}|services/inference-api/Dockerfile" \
    "${TRAFFIC_SIM_IMAGE}|services/traffic-simulator/Dockerfile" \
    "${DRIFT_MONITOR_IMAGE}|services/drift-monitor/Dockerfile" \
    "${RETRAIN_ORCH_IMAGE}|services/retrain-orchestrator/Dockerfile"; do
    img="${pair%%|*}"
    df="${pair##*|}"
    if [ -n "${img}" ] && [ "${img##*:}" != "" ]; then
        load_or_build "${img}" "${df}"
    fi
done

echo "[PASS] Dev images loaded into kind '${CLUSTER_NAME}'."
