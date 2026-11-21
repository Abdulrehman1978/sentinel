#!/usr/bin/env python3
"""Idempotently initialize required MinIO S3 buckets."""

import os

import boto3
from botocore.client import Config

ENDPOINT_URL = os.getenv("MLFLOW_S3_ENDPOINT_URL", "http://localhost:9000")
ACCESS_KEY = os.getenv("AWS_ACCESS_KEY_ID", "minioadmin")
SECRET_KEY = os.getenv("AWS_SECRET_ACCESS_KEY", "minioadmin_password")

BUCKETS = ["sentinel-mlflow", "sentinel-dvc", "sentinel-drift"]


def init_buckets() -> None:
    s3_client = boto3.client(
        "s3",
        endpoint_url=ENDPOINT_URL,
        aws_access_key_id=ACCESS_KEY,
        aws_secret_access_key=SECRET_KEY,
        config=Config(signature_version="s3v4"),
        region_name="us-east-1",
    )
    existing_buckets = [b["Name"] for b in s3_client.list_buckets().get("Buckets", [])]
    for bucket in BUCKETS:
        if bucket not in existing_buckets:
            s3_client.create_bucket(Bucket=bucket)
            print(f"Created MinIO bucket: {bucket}")
        else:
            print(f"Bucket already exists: {bucket}")


if __name__ == "__main__":
    init_buckets()
