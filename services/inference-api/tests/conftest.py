"""Pytest fixtures for inference-api tests."""

import pytest


@pytest.fixture(autouse=True)
def _test_s3_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """Provide non-production S3 credentials for Settings validation in tests."""
    monkeypatch.setenv("SENTINEL_AWS_ACCESS_KEY_ID", "test-access-key")
    monkeypatch.setenv("SENTINEL_AWS_SECRET_ACCESS_KEY", "test-secret-key")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test-access-key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test-secret-key")
