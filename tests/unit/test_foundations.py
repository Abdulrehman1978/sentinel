"""Foundational tests for Phase 0 repository structure and environment standards."""

from pathlib import Path


def test_python_runtime_version(python_version_info: tuple[int, int]) -> None:
    """Verify runtime environment matches the pinned Python 3.11 contract."""
    major, minor = python_version_info
    assert major == 3, f"Expected Python major version 3, got {major}"
    assert minor == 11, f"Expected Python minor version 11 (pinned), got {minor}"


def test_core_scaffold_files_exist() -> None:
    """Verify that all foundational project governance and config files exist."""
    root = Path(__file__).parent.parent.parent
    expected_files = [
        "AGENTS.md",
        "README.md",
        "LICENSE",
        "Makefile",
        "pyproject.toml",
        "uv.lock",
        ".editorconfig",
        ".gitignore",
        ".gitattributes",
        ".pre-commit-config.yaml",
        ".github/dependabot.yml",
        ".github/PULL_REQUEST_TEMPLATE.md",
        ".github/workflows/ci.yml",
        ".github/workflows/security.yml",
        "docs/VERSIONS.md",
        "docs/KNOWN_LIMITATIONS.md",
        "docs/architecture.md",
        "scripts/doctor.sh",
    ]
    for relative_path in expected_files:
        target = root / relative_path
        assert target.exists(), f"Missing required foundational file: {relative_path}"
        assert target.stat().st_size > 0, f"Foundational file is empty: {relative_path}"


def test_architecture_decision_records_structure() -> None:
    """Verify all required ADRs exist and contain standard Nygard sections."""
    root = Path(__file__).parent.parent.parent
    adr_dir = root / "docs" / "adr"
    assert adr_dir.exists(), "ADR directory does not exist"

    expected_adrs = [
        "0000-template.md",
        "0001-stack-and-scope.md",
        "0002-monorepo-structure.md",
        "0003-python-tooling-uv.md",
        "0004-orchestrator-selection.md",
    ]

    required_sections = [
        "## Status",
        "## Context",
        "## Decision",
        "## Consequences",
        "## Plain English Summary",
    ]

    for adr_filename in expected_adrs:
        adr_file = adr_dir / adr_filename
        assert adr_file.exists(), f"Missing ADR: {adr_filename}"
        content = adr_file.read_text(encoding="utf-8")
        for section in required_sections:
            assert section in content, f"ADR {adr_filename} missing section {section}"
