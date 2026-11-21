# ADR-0005: Serving-Time Feature Validity and Synthetic Dataset Realism Traps

## Status
Accepted

## Context
Sentinel's payload workload is real-time fraud detection on financial mobile money transactions using the PaySim synthetic dataset. To ensure high engineering integrity, feature engineering must reflect what is genuinely computable at authorization time in production.

PaySim contains the following columns: `step`, `type`, `amount`, `nameOrig`, `oldbalanceOrg`, `newbalanceOrig`, `nameDest`, `oldbalanceDest`, `newbalanceDest`, `isFraud`, and `isFlaggedFraud`.

Several critical pitfalls must be addressed:
1. **Post-Transaction Balance Leakage**: Columns `newbalanceOrig` and `newbalanceDest` represent ledger balances *after* the transaction has completed. In real-time inference (when a transaction is evaluated for approval), post-settlement balances are not yet known. Using them introduces lookahead leakage.
2. **Heuristic Rule Leakage**: `isFlaggedFraud` is an artificial rule flag applied by the synthetic simulator (marking transfers > 200,000). Using this column leaks heuristic logic directly into the model.
3. **Account Repetition in PaySim**: Unlike real retail banking data where customer accounts transact repeatedly, PaySim's synthetic generator creates unique origin accounts for almost every transaction (over 99.8% appear only once). Computing complex historical rolling aggregations (e.g., 24-hour velocity) consumes significant memory while offering almost no real signal.
4. **Synthetic Score Inflation Trap**: PaySim was generated using agent-based modeling with rigid synthetic fraud rules. Consequently, gradient-boosted tree models (LightGBM/XGBoost) can easily learn these synthetic boundaries, achieving artificially high PR-AUC scores (> 0.99). Treating this as evidence of "superior ML modeling" is an anti-pattern.
5. **Holdout Partition Fraud Rate Shift**: The overall PaySim dataset has a fraud rate of ~0.13% (8,213 frauds across 6,362,620 transactions). However, on the temporal holdout partition (steps 601–743), the observed fraud rate rises to ~1.54% (1,600 frauds across 103,573 transactions). This occurs because legitimate transaction volume drops significantly in the final simulation steps while fraud attempts persist at a constant rate. This is an inherent temporal volume and prior shift in PaySim that models and drift monitors must accommodate.

## Decision
1. **Valid Serving-Time Features**:
   - `type`: Categorical transaction type (`CASH_OUT`, `TRANSFER`, etc.).
   - `amount`: Transaction amount and log-scaled amount (`log1p(amount)`).
   - `oldbalanceOrg`: Sender account balance immediately prior to transaction.
   - `oldbalanceDest`: Recipient account balance immediately prior to transaction.
   - `amount_to_oldbalance_orig_ratio`: `amount / (oldbalanceOrg + 1.0)`.
   - `orig_zero_balance_flag`: Binary indicator if sender account was empty (`oldbalanceOrg == 0`).
   - `dest_zero_balance_flag`: Binary indicator if recipient account was empty (`oldbalanceDest == 0`).
   - `hour_of_day`: Derived from `step % 24` representing cyclical diurnal step time.
2. **Explicitly Banned Features**:
   - `newbalanceOrig`, `newbalanceDest`: Post-settlement ledger state. Banned from training and serving feature pipelines.
   - `isFlaggedFraud`: Heuristic rule label. Banned from training and serving feature pipelines.
3. **Feature Parity and Skew Bar**:
   - Training and serving feature outputs must be identical within numerical tolerance on tested inputs, validated continuously via automated skew tests (`tests/skew/test_skew.py`).
4. **Documentation Bar**:
   - High PR-AUC scores (> 0.95) must be documented as an artifact of synthetic data generator boundaries rather than claimed as production-grade fraud prevention performance.
   - The holdout fraud rate rise to 1.54% must be documented as a temporal distribution shift rather than treated as an anomaly.

## Alternatives Considered
- **Including `newbalanceOrig` / `newbalanceDest`**: Rejected due to fundamental violation of causal temporal integrity at transaction authorization time.
- **Complex Rolling Account Aggregates**: Rejected because PaySim accounts have negligible repetition, introducing compute and memory overhead with negligible information gain.

## Consequences
### Positive
- Strict causal validity: Features computed during offline model training match exactly what is computable in the real-time `POST /v1/predict` request path.
- Lean feature transformation pipeline suitable for sub-100ms inference SLOs.
- Intellectual honesty in project documentation and technical interviews.

### Negative / Trade-offs
- The model does not use customer historical velocity profiles, reflecting PaySim's transactional limitation.

## Plain English Summary
In a real payment system, when a user swipes a card or sends money, you only know their balance *before* the transfer, not after it clears. We explicitly exclude the `newbalance*` columns and the simulator's artificial `isFlaggedFraud` rule from our feature set to prevent lookahead leakage. Furthermore, because PaySim is a synthetic dataset generated by mathematical rules, decision trees can achieve near-perfect scores; we document this honestly rather than pretending we achieved a miracle in fraud detection. Lastly, transaction volume drops in late simulation steps while fraud attempts continue, pushing the holdout fraud rate to 1.54%—a natural drift pattern we will monitor in production.
