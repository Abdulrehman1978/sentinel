#!/usr/bin/env bash
# Sentinel Environment Health Check ("doctor")
# Verifies local prerequisites for Linux and WSL2 environments.

set -euo pipefail

COLOR_GREEN="\033[0;32m"
COLOR_RED="\033[0;31m"
COLOR_YELLOW="\033[0;33m"
COLOR_BLUE="\033[0;34m"
COLOR_RESET="\033[0m"

FAILURES=0
WARNINGS=0

check_cmd() {
    local cmd="$1"
    local required_desc="$2"
    local install_hint="$3"
    local is_optional="${4:-false}"

    printf "Checking %-22s ... " "${cmd}"
    if command -v "${cmd}" >/dev/null 2>&1; then
        local version_output=""
        if [ "${cmd}" = "kubectl" ]; then
            version_output=$(kubectl version --client 2>&1 | head -n 1) || true
        elif [ "${cmd}" = "helm" ]; then
            version_output=$(helm version --short 2>&1 | head -n 1) || true
        else
            version_output=$("${cmd}" --version 2>&1 | head -n 1) || true
        fi

        if [ -n "${version_output}" ] && [[ ! "${version_output}" =~ (error|unknown\ flag|unknown\ command) ]]; then
            printf "%bPASSED%b (%s)\n" "${COLOR_GREEN}" "${COLOR_RESET}" "${version_output}"
        else
            if [ "${is_optional}" = "true" ]; then
                printf "%bWARNING%b (%s CLI found but failed execution / not integrated)\n" "${COLOR_YELLOW}" "${COLOR_RESET}" "${cmd}"
                printf "   -> Hint: %s\n" "${install_hint}"
                WARNINGS=$((WARNINGS + 1))
            else
                printf "%bFAILED%b (%s CLI found but failed execution)\n" "${COLOR_RED}" "${COLOR_RESET}" "${cmd}"
                printf "   -> Action: %s\n" "${install_hint}"
                FAILURES=$((FAILURES + 1))
            fi
        fi
    else
        if [ "${is_optional}" = "true" ]; then
            printf "%bWARNING%b (Optional: %s)\n" "${COLOR_YELLOW}" "${COLOR_RESET}" "${required_desc}"
            printf "   -> Hint: %s\n" "${install_hint}"
            WARNINGS=$((WARNINGS + 1))
        else
            printf "%bFAILED%b (Missing %s)\n" "${COLOR_RED}" "${COLOR_RESET}" "${required_desc}"
            printf "   -> Action: %s\n" "${install_hint}"
            FAILURES=$((FAILURES + 1))
        fi
    fi
}

check_docker_daemon() {
    printf "Checking %-22s ... " "docker daemon"
    if docker info >/dev/null 2>&1; then
        printf "%bPASSED%b (Daemon running)\n" "${COLOR_GREEN}" "${COLOR_RESET}"
    else
        printf "%bWARNING%b (Docker daemon not running; required for Phase 1+)\n" "${COLOR_YELLOW}" "${COLOR_RESET}"
        printf "   -> Action: Start Docker Desktop and enable WSL2 integration for Ubuntu.\n"
        WARNINGS=$((WARNINGS + 1))
    fi
}

check_ram() {
    printf "Checking %-22s ... " "host memory (RAM)"
    if [ -f /proc/meminfo ]; then
        local mem_total_kb
        mem_total_kb=$(grep MemTotal /proc/meminfo | awk '{print $2}')
        local mem_total_gb
        mem_total_gb=$(awk "BEGIN {printf \"%.1f\", ${mem_total_kb}/1024/1024}")
        # 10 GB local baseline (WSL .wslconfig memory=10GB yields ~9.7 GB usable; threshold >= 9.0 GB)
        if [ "${mem_total_kb}" -lt 9000000 ]; then
            printf "%bWARNING%b (Detected %s GB; recommended >= 9.0 GB allocation for local stack)\n" "${COLOR_YELLOW}" "${COLOR_RESET}" "${mem_total_gb}"
            WARNINGS=$((WARNINGS + 1))
        else
            printf "%bPASSED%b (Detected %s GB; meets >= 9.0 GB allocation threshold)\n" "${COLOR_GREEN}" "${COLOR_RESET}" "${mem_total_gb}"
        fi
    else
        printf "%bSKIPPED%b (Unable to read /proc/meminfo)\n" "${COLOR_YELLOW}" "${COLOR_RESET}"
    fi
}

echo -e "\n${COLOR_BLUE}=== Sentinel System Doctor ===${COLOR_RESET}\n"

# Core Development Tools (Phase 0)
check_cmd "make" "GNU Make" "sudo apt-get install -y make"
check_cmd "git" "Git VCS" "sudo apt-get install -y git"
check_cmd "uv" "Astral uv package manager" "curl -LsSf https://astral.sh/uv/install.sh | sh"
check_cmd "python3" "Python runtime" "sudo apt-get install -y python3"

# Docker & Container Runtime (Required for Phase 1+)
check_cmd "docker" "Docker CLI (Required for Phase 1+)" "Install Docker Desktop with WSL2 integration" true
if command -v docker >/dev/null 2>&1; then
    check_docker_daemon
fi

# Kubernetes Platform Tools (Phase 4 readiness)
check_cmd "kind" "kind (Kubernetes in Docker)" "curl -Lo ./kind https://kind.sigs.k8s.io/dl/v0.33.0/kind-linux-amd64 && chmod +x ./kind && sudo mv ./kind /usr/local/bin/kind" true
check_cmd "kubectl" "Kubernetes CLI" "curl -LO https://dl.k8s.io/release/v1.37.2/bin/linux/amd64/kubectl && chmod +x ./kubectl && sudo mv ./kubectl /usr/local/bin/kubectl" true
check_cmd "helm" "Helm Package Manager" "curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm | bash (ensure install matches pinned v4)" true

# Memory check
check_ram

echo ""
if [ "${FAILURES}" -eq 0 ]; then
    if [ "${WARNINGS}" -gt 0 ]; then
        printf "%bDoctor completed with %d warning(s). Phase 0 requirements satisfied!%b\n" "${COLOR_GREEN}" "${WARNINGS}" "${COLOR_RESET}"
    else
        printf "%bAll prerequisites verified successfully! System is healthy.%b\n" "${COLOR_GREEN}" "${COLOR_RESET}"
    fi
    exit 0
else
    printf "%bDoctor found %d missing requirement(s). Resolve before continuing.%b\n" "${COLOR_RED}" "${FAILURES}" "${COLOR_RESET}"
    exit 1
fi
