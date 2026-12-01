.PHONY: help doctor install lint format test up down demo loadtest chaos docs clean storage-up storage-down train cluster-up cluster-down cluster-reset load-images scale-down-optional scale-up-optional test-netpol k8s-dev verify-gitops bootstrap

SHELL := /usr/bin/env bash
export PATH := $(HOME)/.local/bin:$(PATH)

help:
	@echo "Sentinel Platform Automation"
	@echo ""
	@echo "Available commands:"
	@echo "  make doctor         Verify development prerequisites and environment"
	@echo "  make install        Install and lock dependencies via uv"
	@echo "  make lint           Run static linting and type checking (ruff, mypy)"
	@echo "  make format         Automatically format code and fix lint issues"
	@echo "  make test           Execute test suite with coverage report"
	@echo "  make storage-up     Start local MinIO, Postgres, and MLflow services (Docker Compose)"
	@echo "  make storage-down   Stop local storage services"
	@echo "  make train          Run model training pipeline (supports ARGS=...)"
	@echo "  make clean          Remove temporary caches and build artifacts"
	@echo ""
	@echo "Kubernetes & GitOps operations (Phase 4):"
	@echo "  make cluster-up     Start local kind cluster with Calico CNI and dev overlays"
	@echo "  make cluster-down   Tear down local kind cluster"
	@echo "  make test-netpol    Run Calico NetworkPolicy & PSA verification suite"
	@echo "  make k8s-dev        Apply dev Kustomize overlay (namespaces, policies)"
	@echo "  make verify-gitops  Verify Argo CD application sync, health, and targetRevision"
	@echo "  make up             Start local kind cluster and base infrastructure"
	@echo "  make down           Tear down local kind cluster"
	@echo ""
	@echo "Platform operations (Upcoming phases):"
	@echo "  make demo           Run end-to-end automated closed-loop demonstration"

doctor:
	@./scripts/doctor.sh

install:
	@uv sync --extra dev

lint:
	@echo "Running ruff check..."
	@uv run ruff check .
	@echo "Running ruff format check..."
	@uv run ruff format --check .
	@echo "Running mypy type checks..."
	@uv run mypy pipelines tests services/inference-api/src services/inference-api/tests

format:
	@uv run ruff check --fix .
	@uv run ruff format .

test:
	@echo "Running test suite..."
	@uv run pytest -v --cov=pipelines --cov=services --cov-report=term-missing

storage-up:
	@docker compose up -d
	@uv run python scripts/init_storage.py

storage-down:
	@docker compose down

SENTINEL_DATA_DIR ?= $(HOME)/.sentinel/kind-data

train:
	@test -n "$${AWS_ACCESS_KEY_ID}" || (echo "ERROR: AWS_ACCESS_KEY_ID must be set" >&2; exit 1)
	@test -n "$${AWS_SECRET_ACCESS_KEY}" || (echo "ERROR: AWS_SECRET_ACCESS_KEY must be set" >&2; exit 1)
	@MLFLOW_S3_ENDPOINT_URL=$${MLFLOW_S3_ENDPOINT_URL:-http://localhost:9000} \
	 AWS_DEFAULT_REGION=$${AWS_DEFAULT_REGION:-us-east-1} \
	 uv run python -m pipelines.training.train $(ARGS)

clean:
	@rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage results/artifacts
	@find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true

cluster-up:
	@./scripts/bootstrap_kind.sh

bootstrap:
	@./scripts/init_k8s_storage.sh
	@./scripts/seed_champion_model.sh

cluster-down:
	@kind delete cluster --name sentinel

cluster-reset:
	@test -n "$(SENTINEL_DATA_DIR)" || (echo "ERROR: SENTINEL_DATA_DIR must be non-empty" >&2; exit 1)
	@read -r -p "This will DELETE all Postgres, MinIO, and Prometheus data in $(SENTINEL_DATA_DIR). Continue? [y/N] " ans && [ "$${ans}" = "y" ] || [ "$${ans}" = "Y" ]
	@kind delete cluster --name sentinel
	@docker run --rm -v $(SENTINEL_DATA_DIR):/data busybox:1.36.1 sh -c "rm -rf /data/postgres/* /data/postgres/.[!.]* /data/minio/* /data/minio/.[!.]* /data/prometheus/* /data/prometheus/.[!.]*" 2>/dev/null || true

load-images:
	@./scripts/load_kind_images.sh

test-netpol:
	@./scripts/test_network_policies.sh

verify-gitops:
	@./scripts/verify_gitops.sh

k8s-dev:
	@kubectl apply -k infra/k8s/overlays/dev

scale-down-optional:
	@kubectl -n sentinel-monitoring scale deployment/grafana deployment/alertmanager deployment/kube-state-metrics --replicas=0

scale-up-optional:
	@kubectl -n sentinel-monitoring scale deployment/grafana deployment/alertmanager deployment/kube-state-metrics --replicas=1

up: cluster-up

down: cluster-down

demo:
	@echo "Phase 8/11 will implement the automated closed-loop demo ('make demo')."

loadtest:
	@echo "Phase 9 will implement k6 load testing ('make loadtest')."

chaos:
	@echo "Phase 9 will implement Chaos Mesh experiments ('make chaos')."

docs:
	@echo "Documentation located in docs/ directory."
