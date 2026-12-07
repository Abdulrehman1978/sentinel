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


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(None, None), ("", None), ("  ", None), ("7", "7"), ("007", "7"), (12, "12")],
)
def test_model_version_is_normalised(raw: object, expected: str | None) -> None:
    """SENTINEL_MODEL_VERSION: empty means alias mode; digits are normalised (ADR-0025)."""
    assert Settings(model_version=raw).model_version == expected  # type: ignore[arg-type]


@pytest.mark.parametrize("raw", ["0", "-1", "v7", "latest", "1.5"])
def test_model_version_rejects_non_positive_integers(raw: str) -> None:
    with pytest.raises(ValidationError):
        Settings(model_version=raw)
