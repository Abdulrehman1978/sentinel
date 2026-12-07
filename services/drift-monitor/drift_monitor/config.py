"""Configuration settings for Sentinel Drift & Quality Monitor."""

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SENTINEL_DRIFT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8086)
    database_url: str = Field(default="", description="PostgreSQL DSN for prediction_logs")
    s3_endpoint_url: str = Field(default="http://minio.sentinel-data.svc.cluster.local:9000")
    aws_access_key_id: str = Field(default="")
    aws_secret_access_key: str = Field(default="")
    require_s3_credentials: bool = Field(default=True)
    drift_bucket: str = Field(default="sentinel-drift")
    reference_key: str = Field(default="reference/paysim_reference.parquet")
    window_minutes: int = Field(default=15, ge=1)
    min_samples: int = Field(default=30, ge=5)
    drift_share_threshold: float = Field(default=0.3, gt=0.0, le=1.0)
    psi_threshold: float = Field(default=0.2, gt=0.0, description="Per-feature PSI drift level")
    ks_p_value_threshold: float = Field(
        default=0.01, gt=0.0, lt=1.0, description="KS p-value below which scores have drifted"
    )
    ks_statistic_threshold: float = Field(
        default=0.1, gt=0.0, le=1.0, description="Minimum KS statistic (effect size) for drift"
    )
    hysteresis_windows: int = Field(default=3, ge=1)
    clear_windows: int = Field(default=2, ge=1)
    poll_interval_seconds: int = Field(default=60, ge=5)

    @model_validator(mode="after")
    def _validate_s3(self) -> "Settings":
        if self.require_s3_credentials and (
            not self.aws_access_key_id.strip() or not self.aws_secret_access_key.strip()
        ):
            raise ValueError(
                "SENTINEL_DRIFT_AWS_ACCESS_KEY_ID and "
                "SENTINEL_DRIFT_AWS_SECRET_ACCESS_KEY must be set"
            )
        return self
