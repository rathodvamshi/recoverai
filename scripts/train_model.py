"""
Train the recovery probability model once and persist it as an artifact.

Usage (from the project root):
    python -m scripts.train_model [--n-cases 10000] [--seed 42]

Writes:
    models/artifacts/model.joblib        - the pickled RecoveryProbabilityModel
    models/artifacts/model_metrics.json  - metrics + provenance (features,
                                           sklearn version, seed, dataset size)

Uses the SAME split_dataset protocol as the Recovery Lab so the artifact and
any lab-produced model can never diverge on split discipline.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import joblib
import sklearn

PROJECT_ROOT = Path(__file__).resolve().parents[1]

from recoverai.services.recovery.probability_model import FEATURE_COLS, RecoveryProbabilityModel
from recoverai.services.recovery.training import split_dataset
from recoverai.services.simulation.dataset_generator import generate_dataset


def train_and_save(n_cases: int, seed: int, out_dir: Path) -> dict:
    df = generate_dataset(n_cases, seed=seed)
    train_df, val_df, _held_out = split_dataset(df, seed)

    model = RecoveryProbabilityModel()
    metrics = model.train(train_df, val_df, seed=seed)

    out_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, out_dir / "model.joblib")

    metadata = dict(
        dataset_version="synthetic-v1",
        n_cases=n_cases,
        seed=seed,
        feature_cols=list(FEATURE_COLS),
        sklearn_version=sklearn.__version__,
        metrics=metrics,
    )
    (out_dir / "model_metrics.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n-cases", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-dir", type=Path,
                        default=PROJECT_ROOT / "models" / "artifacts")
    args = parser.parse_args()

    metadata = train_and_save(args.n_cases, args.seed, args.out_dir)
    print(json.dumps(metadata, indent=2))
    print(f"\nSaved: {args.out_dir / 'model.joblib'}")


if __name__ == "__main__":
    main()
