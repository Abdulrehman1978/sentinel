"""Configuration settings for Sentinel Traffic Simulator."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SENTINEL_SIM_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = Field(default="0.0.0.0", description="Bind host")
    port: int = Field(default=8090, description="Bind port")
    target_url: str = Field(
        default="http://inference-api.sentinel-serving.svc.cluster.local:8000",
        description="Inference API base URL",
    )
    database_url: str = Field(
        default="",
        description="Least-privilege PostgreSQL DSN (label_writer) for delayed label updates",
    )
    auth_token: str = Field(
        default="",
        description="Optional Bearer token protecting control endpoints",
    )
    default_rps: float = Field(default=2.0, gt=0.0, le=100.0)
    label_delay_seconds: float = Field(default=30.0, ge=0.0)
    seed: int = Field(default=42)
    autostart: bool = Field(default=False)
