"""Configuration settings for Sentinel Retrain Orchestrator."""

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SENTINEL_RETRAIN_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8085)
    auth_token: str = Field(default="", description="Required Bearer token for webhook & API")
    database_url: str = Field(default="", description="PostgreSQL DSN for retrain_audit")
    airflow_url: str = Field(default="http://airflow.sentinel-mlops.svc.cluster.local:8080")
    airflow_username: str = Field(default="")
    airflow_password: str = Field(default="")
    airflow_dag_id: str = Field(default="continuous_retraining_and_gating")
    cooldown_seconds: int = Field(default=3600, ge=0)
    max_retrains_per_day: int = Field(default=3, ge=1)

    @model_validator(mode="after")
    def _require_auth_token(self) -> "Settings":
        if not self.auth_token.strip():
            raise ValueError("SENTINEL_RETRAIN_AUTH_TOKEN must be set")
        return self
