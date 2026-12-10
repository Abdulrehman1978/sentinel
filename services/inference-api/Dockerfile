FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34 AS builder

WORKDIR /app

RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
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

# Copy the complete locked virtual environment from builder stage
COPY --from=builder /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH"

# Remove pip/wheel build tools from runtime virtualenv to eliminate non-runtime attack surface
RUN rm -rf /app/.venv/lib/python3.11/site-packages/wheel* /app/.venv/bin/wheel /app/.venv/lib/python3.11/site-packages/pip* /app/.venv/bin/pip*

COPY pipelines /app/pipelines
COPY services/inference-api/src /app/src
COPY services/inference-api/alembic /app/alembic
COPY services/inference-api/alembic.ini /app/alembic.ini

# Create and switch to unprivileged user (UID 10001)
RUN groupadd -g 10001 sentinel && \
    useradd -u 10001 -g sentinel -m -s /bin/bash sentinel && \
    chown -R sentinel:sentinel /app

USER 10001:10001

ENV PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    SENTINEL_HOST=0.0.0.0 \
    SENTINEL_PORT=8000

EXPOSE 8000

HEALTHCHECK --interval=5s --timeout=3s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')" || exit 1

CMD ["python", "-m", "uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
