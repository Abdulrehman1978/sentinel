"""Time-based dataset splitting logic with fixed holdout isolation."""

import hashlib
from dataclasses import dataclass

import pandas as pd

DEFAULT_TRAIN_MAX_STEP = 400
DEFAULT_VAL_MAX_STEP = 600


@dataclass(frozen=True)
class TemporalSplit:
    """Holds temporal split DataFrames with holdout metadata."""

    train_df: pd.DataFrame
    val_df: pd.DataFrame
    holdout_df: pd.DataFrame
    holdout_hash: str
    train_step_range: tuple[int, int]
    val_step_range: tuple[int, int]
    holdout_step_range: tuple[int, int]


def compute_dataframe_hash(df: pd.DataFrame) -> str:
    """Compute deterministic SHA-256 hash of a DataFrame content."""
    sha = hashlib.sha256()
    # Hash column names and string representations of rows
    sha.update(str(list(df.columns)).encode("utf-8"))
    sha.update(pd.util.hash_pandas_object(df, index=False).to_numpy().tobytes())
    return sha.hexdigest()


def split_temporal_data(
    df: pd.DataFrame,
    train_max_step: int = DEFAULT_TRAIN_MAX_STEP,
    val_max_step: int = DEFAULT_VAL_MAX_STEP,
) -> TemporalSplit:
    """Perform strict time-based split on PaySim step column.

    Prevents lookahead leakage by strictly partitioning by simulation time step.

    Args:
        df: Raw or pre-filtered PaySim DataFrame containing 'step'
        train_max_step: Upper bound (inclusive) of training steps
        val_max_step: Upper bound (inclusive) of validation steps

    Returns:
        TemporalSplit object with train, validation, holdout, and cryptographic hash.
    """
    if "step" not in df.columns:
        raise ValueError("DataFrame must contain 'step' column for temporal splitting")

    train_mask = df["step"] <= train_max_step
    val_mask = (df["step"] > train_max_step) & (df["step"] <= val_max_step)
    holdout_mask = df["step"] > val_max_step

    train_df = df[train_mask].copy()
    val_df = df[val_mask].copy()
    holdout_df = df[holdout_mask].copy()

    if len(train_df) == 0:
        raise ValueError(f"No rows matched training split (step <= {train_max_step})")
    if len(val_df) == 0:
        raise ValueError(
            f"No rows matched validation split ({train_max_step} < step <= {val_max_step})"
        )
    if len(holdout_df) == 0:
        raise ValueError(f"No rows matched holdout split (step > {val_max_step})")

    # Verify temporal isolation
    assert train_df["step"].max() < val_df["step"].min(), "Temporal leakage between train and val"
    assert val_df["step"].max() < holdout_df["step"].min(), (
        "Temporal leakage between val and holdout"
    )

    holdout_hash = compute_dataframe_hash(holdout_df)

    return TemporalSplit(
        train_df=train_df,
        val_df=val_df,
        holdout_df=holdout_df,
        holdout_hash=holdout_hash,
        train_step_range=(int(train_df["step"].min()), int(train_df["step"].max())),
        val_step_range=(int(val_df["step"].min()), int(val_df["step"].max())),
        holdout_step_range=(int(holdout_df["step"].min()), int(holdout_df["step"].max())),
    )
