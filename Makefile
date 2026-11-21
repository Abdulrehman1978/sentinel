.PHONY: help doctor install lint format test up down demo loadtest chaos docs clean storage-up storage-down train

SHELL := /usr/bin/env bash

help:
	@echo "Sentinel Platform Automation"
	@echo ""
	@echo "Available commands:"
	@echo "  make doctor         Verify development prerequisites and environment"
	@echo "  make install        Install and lock dependencies via uv"
	@echo "  make lint           Run static linting and type checking (ruff, mypy)"
	@echo "  make format         Automatically format code and fix lint issues"
	@echo "  make test           Execute test suite with coverage report"
	@echo "  make storage-up     Start local MinIO, Postgres, and MLflow services"
	@echo "  make storage-down   Stop local storage services"
	@echo "  make train          Run model training pipeline (supports ARGS=...)"
	@echo "  make clean          Remove temporary caches and build artifacts"
	@echo ""
	@echo "Platform operations (Available in upcoming phases):"
	@echo "  make up             Start kind cluster and core infrastructure (Phase 4)"
	@echo "  make down           Tear down local kind cluster (Phase 4)"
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

train:
	@MLFLOW_S3_ENDPOINT_URL=$${MLFLOW_S3_ENDPOINT_URL:-http://localhost:9000} \
	 AWS_ACCESS_KEY_ID=$${AWS_ACCESS_KEY_ID:-minioadmin} \
	 AWS_SECRET_ACCESS_KEY=$${AWS_SECRET_ACCESS_KEY:-minioadmin_password} \
	 AWS_DEFAULT_REGION=$${AWS_DEFAULT_REGION:-us-east-1} \
	 uv run python -m pipelines.training.train $(ARGS)

clean:
	@rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage results/artifacts
	@find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true

up:
	@echo "Phase 4 will implement local kind cluster bootstrap ('make up')."

down:
	@echo "Phase 4 will implement local kind cluster teardown ('make down')."

demo:
	@echo "Phase 8/11 will implement the automated closed-loop demo ('make demo')."

loadtest:
	@echo "Phase 9 will implement k6 load testing ('make loadtest')."

chaos:
	@echo "Phase 9 will implement Chaos Mesh experiments ('make chaos')."

docs:
	@echo "Documentation located in docs/ directory."
