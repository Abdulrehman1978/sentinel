# ADR-0015: Holdout Evaluation Dataset Governance and Leakage Prevention

## Status
Accepted

## Context
In automated machine learning delivery platforms, the candidate model evaluation gate is the final safeguard before progressive deployment. If candidate models are tuned or selected against the same test set repeatedly, adaptive overfitting occurs (test set leakage). Furthermore, in temporal fraud detection on transaction data, random splitting leaks future transaction patterns into past training splits.

## Decision
We establish strict governance protocols for the Sentinel holdout evaluation dataset:

1. **Strict Temporal Partitioning**:
   - The holdout dataset is partitioned strictly by simulation timestep (`step > 600`, covering integer timesteps 601 through 743 inclusive of PaySim's 743 hourly steps), representing unseen future transactions (exactly 103,573 rows).
   - Any prior informal references to `step >= 600` are formally reconciled to the strict mathematical boundary `step > 600` (equivalent to `step >= 601`). Timestep 600 belongs to the validation split (`400 < step <= 600`).
   - Training partition is `step <= 400` (5,787,030 rows) and validation partition is `400 < step <= 600` (472,017 rows). Total rows across all partitions: 5,787,030 + 472,017 + 103,573 = 6,362,620 rows.
   - The holdout dataset has an exact cryptographic SHA-256 hash: `7c635c7ad1ded02ab5ea7a261f1922bb85c4341d369dcb41f449f3424375430f`.
   - It is never sampled randomly across the entire dataset.

2. **Gating-Only Access (Forbidden for Tuning)**:
   - The holdout set is stored in MinIO at `s3://sentinel-data/holdout/holdout_v1.parquet` with sha256 checksum tracking.
   - It is loaded strictly by `pipelines/evaluation/gates.py` during Gate execution.
   - It is strictly forbidden as an input to any training or hyperparameter tuning task.

3. **MLflow Usage Counter Audit Trail**:
   - Every candidate evaluation run records the holdout dataset SHA-256 hash (`sentinel.holdout_hash`).
   - The candidate model run metadata logs an audit tag `sentinel.holdout_evaluation_count` incremented across iterations to detect test-set fatigue and potential adaptive overfitting.

4. **Phase 5 Data Scope vs. Phase 7 Drift Retraining**:
   - In Phase 5, the closed retraining loop is tested and verified using controlled subsets and variations of PaySim (varying random seeds, hyperparameters, and feature windows) against the fixed holdout set.
   - Production covariate shift and concept drift transaction streams arrive in Phase 7 via the Traffic Simulator.

## Consequences
### Positive
- Zero data leakage between training, validation, and final promotion gating.
- Auditable provenance: every model promotion decision can be re-evaluated against the exact immutable holdout hash.

### Negative / Trade-offs
- The holdout set must be maintained as a versioned artifact and kept static until scheduled platform-wide benchmark updates.
