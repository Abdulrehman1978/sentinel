FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
    mlflow==3.18.0 \
    psycopg2-binary==2.9.10 \
    "psycopg[binary]==3.2.5" \
    boto3==1.35.0

EXPOSE 5000
