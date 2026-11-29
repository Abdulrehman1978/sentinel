"""Unit tests for fail-closed configuration validation."""

import pytest
from pydantic import ValidationError
from src.config import Settings


def test_settings_fail_closed_when_s3_credentials_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings must raise ValidationError if S3 credentials are absent."""
    monkeypatch.delenv("SENTINEL_AWS_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("SENTINEL_AWS_SECRET_ACCESS_KEY", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]
