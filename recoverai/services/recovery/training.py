"""
Shared training utilities.

The Recovery Lab (evaluation/run_experiment.py) and the artifact trainer
(scripts/train_model.py) MUST split data identically or their models silently
diverge — so the 60/20/20 protocol lives here and both import it.
"""
from __future__ import annotations
import pandas as pd


def split_dataset(df: pd.DataFrame, seed: int) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Deterministic 60% train / 20% validation / 20% held-out split."""
    df = df.sample(frac=1, random_state=seed).reset_index(drop=True)
    n = len(df)
    train_df = df.iloc[: int(n * 0.6)]
    val_df = df.iloc[int(n * 0.6): int(n * 0.8)]
    held_out_df = df.iloc[int(n * 0.8):].reset_index(drop=True)
    return train_df, val_df, held_out_df
