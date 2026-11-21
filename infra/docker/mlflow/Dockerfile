FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
    mlflow==3.18.0 \
    psycopg2-binary==2.9.10 \
    "psycopg[binary]==3.2.5" \
    boto3==1.35.0

# Create unprivileged user (UID 10001)
RUN groupadd -g 10001 mlflow && \
    useradd -u 10001 -g mlflow -m -s /bin/bash mlflow

USER 10001:10001

EXPOSE 5000

HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:5000/health || exit 1
