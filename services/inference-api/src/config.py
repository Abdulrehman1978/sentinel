"""Configuration settings for Sentinel Inference API.

Uses pydantic-settings to load typed configuration strictly from environment variables.
No secrets or operational parameters are hardcoded.
"""

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SENTINEL_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Service & Networking
    host: str = Field(default="0.0.0.0", description="Bind host")
    port: int = Field(default=8000, description="Bind port")
    log_level: str = Field(default="INFO", description="Log level")
    environment: str = Field(default="production", description="Runtime environment")

    # MLflow & Model Registry
    mlflow_tracking_uri: str = Field(
        default="http://localhost:5000",
        description="MLflow Tracking Server URI",
    )
    mlflow_s3_endpoint_url: str = Field(
        default="http://localhost:9000",
        description="MinIO / S3 endpoint URL for MLflow artifacts",
    )
    aws_access_key_id: str = Field(
        default="",
        description="S3 / MinIO access key ID (required via SENTINEL_AWS_ACCESS_KEY_ID)",
    )
    aws_secret_access_key: str = Field(
        default="",
        description="S3 / MinIO secret access key (required via SENTINEL_AWS_SECRET_ACCESS_KEY)",
    )

    @model_validator(mode="after")
    def _require_s3_credentials(self) -> "Settings":
        if not self.aws_access_key_id.strip() or not self.aws_secret_access_key.strip():
            raise ValueError(
                "SENTINEL_AWS_ACCESS_KEY_ID and SENTINEL_AWS_SECRET_ACCESS_KEY must be set"
            )
        return self

    aws_default_region: str = Field(default="us-east-1")

    model_name: str = Field(
        default="sentinel-fraud-model",
        description="Registered model name in MLflow",
    )
    model_alias: str = Field(
        default="champion",
        description="Model alias to load for serving",
    )
    model_version: str | None = Field(
        default=None,
        description=(
            "Pin serving to an exact registry version (ADR-0025). When set, it takes precedence "
            "over model_alias, so a model release changes the pod template and Argo Rollouts "
            "can run a canary. Unset or empty keeps alias-based loading."
        ),
    )
    shadow_model_alias: str | None = Field(
        default=None,
        description="Optional challenger model alias for shadow evaluation",
    )

    @field_validator("model_version", mode="before")
    @classmethod
    def _normalise_model_version(cls, value: object) -> object:
        if value is None:
            return None
        text = str(value).strip()
        if text == "":
            return None
        if not text.isdigit() or int(text) < 1:
            raise ValueError("SENTINEL_MODEL_VERSION must be a positive integer registry version")
        return str(int(text))

    # Startup & Resilience
    mlflow_max_retries: int = Field(
        default=5,
        description="Max startup retries when MLflow server is temporarily unreachable",
    )
    mlflow_retry_backoff_base: float = Field(
        default=1.0,
        description="Initial backoff delay in seconds for MLflow connection retry",
    )

    # Database & Prediction Store
    database_url: str = Field(
        default="postgresql://sentinel:sentinel_password@localhost:5432/sentinel",
        description="Synchronous PostgreSQL connection URL",
    )
    async_database_url: str = Field(
        default="postgresql://sentinel:sentinel_password@localhost:5432/sentinel",
        description="Async PostgreSQL connection URL for asyncpg",
    )

    # Async Prediction Queue (Drop-and-Count Architecture)
    queue_max_size: int = Field(
        default=5000,
        description="Bounded prediction logging queue capacity",
    )
    queue_batch_size: int = Field(
        default=100,
        description="Batch size for bulk insertion into prediction_logs",
    )
    queue_flush_interval_seconds: float = Field(
        default=0.5,
        description="Max buffer duration before flushing partial queue batches",
    )

    # Rate Limiting & Protections
    rate_limit: str = Field(
        default="200/minute",
        description="Default client rate limit string",
    )
    max_request_size_bytes: int = Field(
        default=65536,  # 64 KB
        description="Max incoming request payload size in bytes",
    )
    request_timeout_seconds: float = Field(
        default=5.0,
        description="Per-request processing timeout",
    )
    max_batch_size: int = Field(
        default=500,
        description="Maximum allowed items in batch prediction",
    )


def get_settings() -> Settings:
    """Instantiate and return settings singleton."""
    return Settings()
