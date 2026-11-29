"""Global pytest fixtures and test configuration."""

import sys

import pytest


@pytest.fixture(autouse=True)
def _test_s3_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """Provide non-production S3 credentials for unit and integration tests."""
    monkeypatch.setenv("SENTINEL_AWS_ACCESS_KEY_ID", "test-access-key")
    monkeypatch.setenv("SENTINEL_AWS_SECRET_ACCESS_KEY", "test-secret-key")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test-access-key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test-secret-key")


@pytest.fixture(scope="session")
def python_version_info() -> tuple[int, int]:
    """Return current major and minor python version."""
    return (sys.version_info.major, sys.version_info.minor)
