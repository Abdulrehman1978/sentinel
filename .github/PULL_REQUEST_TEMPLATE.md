## Description
<!-- Provide a concise summary of the change and reason for it -->

## Type of Change
- [ ] `feat`: New feature / capability
- [ ] `fix`: Bug fix
- [ ] `test`: Added or updated tests
- [ ] `refactor`: Structural refactoring with unchanged behavior
- [ ] `docs`: Documentation update / ADR
- [ ] `ci`: CI/CD automation or workflow change
- [ ] `chore`: Maintenance / dependencies

## Quality Gates Checklist
- [ ] `make lint` passes cleanly (ruff, mypy)
- [ ] `make test` passes cleanly with coverage target met
- [ ] Added automated tests covering new/changed paths
- [ ] Architecture Decision Record (ADR) added if introducing architectural decisions
- [ ] Pinned dependencies updated in `pyproject.toml` and verified with `uv sync --locked`
- [ ] No unmeasured performance claims included
