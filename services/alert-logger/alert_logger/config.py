"""Configuration settings for Sentinel Alert Logger."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration for alert-logger webhook receiver."""

    model_config = SettingsConfigDict(
        env_prefix="ALERT_LOGGER_",
        case_sensitive=False,
    )

    auth_token: str = "sentinel-alert-logger-token"
    port: int = 8080
    host: str = "0.0.0.0"
    max_history_size: int = 100
