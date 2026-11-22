#!/usr/bin/env bash
set -euo pipefail

# scripts/verify_gitops.sh
# Verifies Argo CD application health, sync status, and target revision integrity.

BLUE='\033[0;34m'
GREEN='\033[0;32m'
RED='\033[0;31m'
NC='\033[0m'

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_pass() { echo -e "${GREEN}[PASS]${NC} $1"; }
log_fail() { echo -e "${RED}[FAIL]${NC} $1"; }

APP_NAME="${1:-sentinel-platform}"
NAMESPACE="${2:-argocd}"

log_info "Verifying Argo CD application '${APP_NAME}' in namespace '${NAMESPACE}'..."

# 1. Check application exists
if ! kubectl get application "${APP_NAME}" -n "${NAMESPACE}" >/dev/null 2>&1; then
    log_fail "Argo CD application '${APP_NAME}' not found in namespace '${NAMESPACE}'."
    exit 1
fi

# 2. Extract application metadata
TARGET_REV=$(kubectl get application "${APP_NAME}" -n "${NAMESPACE}" -o jsonpath='{.spec.source.targetRevision}')
SYNC_STATUS=$(kubectl get application "${APP_NAME}" -n "${NAMESPACE}" -o jsonpath='{.status.sync.status}')
HEALTH_STATUS=$(kubectl get application "${APP_NAME}" -n "${NAMESPACE}" -o jsonpath='{.status.health.status}')
SYNC_REVISION=$(kubectl get application "${APP_NAME}" -n "${NAMESPACE}" -o jsonpath='{.status.sync.revision}')

log_info "Target Revision: ${TARGET_REV}"
log_info "Sync Status:     ${SYNC_STATUS} (Revision: ${SYNC_REVISION:0:7})"
log_info "Health Status:   ${HEALTH_STATUS}"

# 3. Assertions
ERRORS=0

if [ "${TARGET_REV}" != "main" ]; then
    log_fail "Invalid targetRevision: '${TARGET_REV}' (expected: 'main'). Applications must track main branch."
    ERRORS=$((ERRORS + 1))
fi

if [ "${SYNC_STATUS}" != "Synced" ]; then
    log_fail "Application is not Synced (current: '${SYNC_STATUS}')."
    ERRORS=$((ERRORS + 1))
fi

if [ "${HEALTH_STATUS}" != "Healthy" ]; then
    log_fail "Application is not Healthy (current: '${HEALTH_STATUS}')."
    ERRORS=$((ERRORS + 1))
fi

if [ ${ERRORS} -gt 0 ]; then
    log_fail "GitOps verification failed with ${ERRORS} error(s)."
    exit 1
fi

log_pass "Argo CD application '${APP_NAME}' is tracking 'main', fully Synced, and Healthy."
