"""Global pytest fixtures and test configuration."""

import sys

import pytest


@pytest.fixture(scope="session")
def python_version_info() -> tuple[int, int]:
    """Return current major and minor python version."""
    return (sys.version_info.major, sys.version_info.minor)
