"""scripts/upload_to_minio.py

Uploads local dataset directly to MinIO bucket via S3 API so MinIO generates xl.meta metadata.
"""

import os
from pathlib import Path

import boto3


def main() -> None:
    data_path = Path("data/raw/paysim.csv")
    if not data_path.exists():
        raise FileNotFoundError(f"Dataset not found at {data_path}")

    size_mb = data_path.stat().st_size / (1024 * 1024)
    print(f"Uploading {data_path} ({size_mb:.1f} MB) to MinIO via S3 API...")
    s3 = boto3.client(
        "s3",
        endpoint_url=os.getenv(
            "MLFLOW_S3_ENDPOINT_URL", "http://minio.sentinel-data.svc.cluster.local:9000"
        ),
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
    )
    # Ensure bucket exists
    try:
        s3.create_bucket(Bucket="sentinel-dvc")
    except Exception:
        pass

    s3.upload_file(str(data_path), "sentinel-dvc", "data/paysim.csv")
    print("Upload completed successfully via S3 API!")


if __name__ == "__main__":
    main()
