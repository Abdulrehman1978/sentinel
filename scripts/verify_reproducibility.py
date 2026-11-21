"""Reproducibility Verification Script for Sentinel ML Training.

Verifies that training with identical random seed and dataset hash produces identical
model prediction probabilities and evaluation metrics within numerical tolerance (atol=1e-5).
Saves raw comparison evidence to results/reproducibility_evidence.json.
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

# Add repo root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipelines.features.engineering import compute_features_df
from pipelines.training.metrics import evaluate_predictions
from pipelines.training.split import split_temporal_data
from pipelines.training.train import predict_probs, train_model

DATA_PATH = Path("data/raw/paysim.csv")


def main() -> None:
    print(f"Loading full dataset from {DATA_PATH} for definitive reproducibility verification...")
    df = pd.read_csv(DATA_PATH)

    splits = split_temporal_data(df, train_max_step=400, val_max_step=600)
    holdout_hash = splits.holdout_hash
    print(f"Dataset split completed. Holdout SHA-256 hash: {holdout_hash}")

    X_train = compute_features_df(splits.train_df)
    y_train = splits.train_df["isFraud"].to_numpy().astype(int)

    X_val = compute_features_df(splits.val_df)
    y_val = splits.val_df["isFraud"].to_numpy().astype(int)

    X_holdout = compute_features_df(splits.holdout_df)
    y_holdout = splits.holdout_df["isFraud"].to_numpy().astype(int)

    neg_count = int(np.sum(y_train == 0))
    pos_count = int(np.sum(y_train == 1))
    scale_pos_weight = float(neg_count / max(1, pos_count))

    evidence: dict[str, Any] = {
        "metadata": {
            "timestamp": datetime.now(UTC).isoformat(),
            "data_path": str(DATA_PATH),
            "holdout_hash": holdout_hash,
            "train_rows": len(X_train),
            "val_rows": len(X_val),
            "holdout_rows": len(X_holdout),
            "tolerance": 1e-5,
        }
    }

    for model_type in ["lightgbm", "xgboost"]:
        print(f"\n--- Testing reproducibility for {model_type} ---")

        # Run 1
        print(f"[{model_type}] Executing Run 1...")
        m1, s1 = train_model(model_type, X_train, y_train, scale_pos_weight)
        val_probs1 = predict_probs(m1, s1, X_val)
        val_met1 = evaluate_predictions(y_val, val_probs1)
        thresh1 = float(val_met1["optimal_threshold"])
        holdout_probs1 = predict_probs(m1, s1, X_holdout)
        holdout_met1 = evaluate_predictions(y_holdout, holdout_probs1, threshold=thresh1)

        # Run 2
        print(f"[{model_type}] Executing Run 2 (identical seed & data)...")
        m2, s2 = train_model(model_type, X_train, y_train, scale_pos_weight)
        val_probs2 = predict_probs(m2, s2, X_val)
        val_met2 = evaluate_predictions(y_val, val_probs2)
        thresh2 = float(val_met2["optimal_threshold"])
        holdout_probs2 = predict_probs(m2, s2, X_holdout)
        holdout_met2 = evaluate_predictions(y_holdout, holdout_probs2, threshold=thresh2)

        # Compare probabilities
        max_prob_diff = float(np.max(np.abs(holdout_probs1 - holdout_probs2)))
        probs_match = bool(np.allclose(holdout_probs1, holdout_probs2, atol=1e-5))

        holdout_pr_auc_diff = float(abs(holdout_met1["pr_auc"] - holdout_met2["pr_auc"]))
        cost_diff = float(
            abs(holdout_met1["total_cost_at_optimal"] - holdout_met2["total_cost_at_optimal"])
        )

        print(f"Max prediction probability difference: {max_prob_diff:.8f}")
        print(f"Probabilities identical within 1e-5:   {probs_match}")
        print(
            f"Holdout PR-AUC Run 1: {holdout_met1['pr_auc']:.6f} | "
            f"Run 2: {holdout_met2['pr_auc']:.6f}"
        )
        print(
            f"Holdout Cost Run 1:   ${holdout_met1['total_cost_at_optimal']:.2f} | "
            f"Run 2: ${holdout_met2['total_cost_at_optimal']:.2f}"
        )

        assert probs_match, f"Predictions for {model_type} diverged across identical seeds!"
        assert thresh1 == thresh2, f"Thresholds diverged: {thresh1} != {thresh2}"
        assert holdout_met1["confusion_matrix"] == holdout_met2["confusion_matrix"], (
            "Confusion matrix diverged"
        )

        evidence[model_type] = {
            "max_prob_diff": max_prob_diff,
            "probs_match_within_tolerance": probs_match,
            "threshold_run1": thresh1,
            "threshold_run2": thresh2,
            "holdout_pr_auc_run1": holdout_met1["pr_auc"],
            "holdout_pr_auc_run2": holdout_met2["pr_auc"],
            "holdout_pr_auc_diff": holdout_pr_auc_diff,
            "cost_diff": cost_diff,
            "holdout_cost_run1": holdout_met1["total_cost_at_optimal"],
            "holdout_cost_run2": holdout_met2["total_cost_at_optimal"],
            "confusion_matrix_run1": holdout_met1["confusion_matrix"],
            "confusion_matrix_run2": holdout_met2["confusion_matrix"],
            "reproducible": True,
        }

    results_dir = Path("results")
    results_dir.mkdir(parents=True, exist_ok=True)
    out_path = results_dir / "reproducibility_evidence.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(evidence, f, indent=2)
    print(f"\nReproducibility evidence saved to: {out_path}")


if __name__ == "__main__":
    main()
