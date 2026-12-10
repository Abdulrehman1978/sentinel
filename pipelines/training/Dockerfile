# Multi-stage build for Sentinel Training Pods
FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34 AS builder

WORKDIR /app

RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /bin/uv

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Runtime stage
FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34 AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
    libc6=2.41-12+deb13u6 \
    libc-bin=2.41-12+deb13u6 \
    libzstd1=1.5.7+dfsg-1+deb13u1 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && rm -rf /usr/local/lib/python3.11/site-packages/* /usr/local/bin/pip* /usr/local/bin/wheel

WORKDIR /app

COPY --from=builder /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH"

# Remove pip/wheel build tools from runtime virtualenv to eliminate non-runtime attack surface
RUN rm -rf /app/.venv/lib/python3.11/site-packages/wheel* /app/.venv/bin/wheel /app/.venv/lib/python3.11/site-packages/pip* /app/.venv/bin/pip*

COPY pipelines /app/pipelines
COPY pyproject.toml /app/pyproject.toml

RUN groupadd -g 10001 sentinel && \
    useradd -u 10001 -g sentinel -m -s /bin/bash sentinel && \
    mkdir -p /app/data && \
    chown -R sentinel:sentinel /app

USER 10001:10001

HEALTHCHECK NONE

ENV PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

ARG GIT_COMMIT_SHA
ENV GIT_COMMIT_SHA=${GIT_COMMIT_SHA}

ENTRYPOINT ["python3", "-m", "pipelines.training.retrain_and_gate"]
