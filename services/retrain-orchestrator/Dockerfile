FROM ghcr.io/astral-sh/uv:0.13.9@sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d AS uv
FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34 AS builder

WORKDIR /app
COPY --from=uv /uv /uvx /bin/

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34 AS runtime

RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends \
    libc6=2.41-12+deb13u6 \
    libc-bin=2.41-12+deb13u6 \
    libzstd1=1.5.7+dfsg-1+deb13u1 \
    && rm -rf /var/lib/apt/lists/* \
    && rm -rf /usr/local/lib/python3.11/site-packages/* /usr/local/bin/pip* /usr/local/bin/wheel

WORKDIR /app

COPY --from=builder /app/.venv /app/.venv
RUN rm -rf /app/.venv/lib/python3.11/site-packages/wheel* /app/.venv/bin/wheel /app/.venv/lib/python3.11/site-packages/pip* /app/.venv/bin/pip*

COPY services/retrain-orchestrator/retrain_orchestrator /app/retrain_orchestrator

RUN groupadd -g 10001 sentinel && \
    useradd -u 10001 -g sentinel -m -s /bin/bash sentinel && \
    chown -R sentinel:sentinel /app

ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app"
ENV PYTHONUNBUFFERED=1

USER 10001:10001
EXPOSE 8085

HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8085/healthz')" || exit 1

CMD ["uvicorn", "retrain_orchestrator.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8085"]
