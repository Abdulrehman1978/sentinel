# Sentinel Results & Experimental Evidence

This directory stores raw, reproducible output logs and artifacts from:
- Model evaluations (`results/models/`)
- Canary rollouts and rollback experiments (`results/rollouts/`)
- Load and stress benchmarks (`results/loadtests/`)
- Chaos experiments (`results/chaos/`)

## Reporting Contract

1. **Never commit fabricated or estimated numbers.** Every number documented in the README, ADRs, or resumes must cite a specific raw result file in this directory.
2. Every committed result file must record:
   - Git commit SHA
   - Execution timestamp
   - Command line invoked
   - Hardware specifications (CPU, RAM, OS, kind version)
   - Raw output data
