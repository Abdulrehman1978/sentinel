# ADR-0003: Python Dependency Management and Tooling via uv

## Status
Accepted

## Context
Python dependency management in complex MLOps projects often suffers from slow resolver performance, cross-platform lockfile inconsistencies, and environment pollution. We need deterministic, reproducible environments with pinned dependencies and fast resolution in both local WSL2 environments and GitHub Actions CI.

## Decision
We adopt `uv` as the exclusive Python package resolver and environment manager, pinning Python to 3.11 (`3.11.18` CPython).
- Dependencies and metadata are declared in standard `pyproject.toml`.
- Deterministic dependencies are locked in `uv.lock`.
- CI strictly enforces dependency lockfile integrity using `uv sync --locked`.
- Code linting and formatting are managed using `ruff` (`tool.ruff`).
- Static type checking is strictly enforced using `mypy` (`tool.mypy`).

## Alternatives Considered
- **pip + requirements.txt with hashes**: Usable, but resolving hashes manually is slow and lacks integrated virtual environment and tool management.
- **Poetry**: Mature, but significantly slower resolver and introduces proprietary configuration formats.
- **Conda / Mamba**: Good for binary packages, but heavy memory overhead and complex installation in CI.

## Consequences
### Positive
- Sub-second dependency resolution and virtualenv creation.
- Strict cross-platform reproducibility guaranteed by `uv.lock`.
- Tool consolidation: `uv` manages Python versions, virtualenvs, dependencies, and tool execution.

### Negative / Trade-offs
- Developers and CI environments must have `uv` installed (`curl -LsSf https://astral.sh/uv/install.sh | sh`).

## Plain English Summary
We chose `uv` as our Python package and virtual environment tool because it is written in Rust and resolves dependencies in fractions of a second. It locks every dependency down to the exact version in `uv.lock`, ensuring that what runs on a developer laptop in WSL matches GitHub Actions CI byte-for-byte. We also lock our Python runtime to Python 3.11 to guarantee binary wheel compatibility with machine learning libraries.
