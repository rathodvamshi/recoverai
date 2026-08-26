"""
Model artifact loading.

The trained RandomForest is persisted to models/artifacts/model.joblib by
scripts/train_model.py and committed, so a deployed process never needs to
retrain at boot. Missing artifacts degrade gracefully (load_model -> None):
callers (e.g. a future API health endpoint) surface that instead of crashing.
"""
from __future__ import annotations
import json
from pathlib import Path

import joblib

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ARTIFACT_DIR = PROJECT_ROOT / "models" / "artifacts"
MODEL_FILENAME = "model.joblib"
METRICS_FILENAME = "model_metrics.json"


def model_path(artifact_dir: Path | None = None) -> Path:
    return (artifact_dir or DEFAULT_ARTIFACT_DIR) / MODEL_FILENAME


def load_model(artifact_dir: Path | None = None):
    """Returns the trained RecoveryProbabilityModel, or None if absent."""
    path = model_path(artifact_dir)
    if not path.exists():
        return None
    return joblib.load(path)


def load_metrics(artifact_dir: Path | None = None) -> dict | None:
    path = (artifact_dir or DEFAULT_ARTIFACT_DIR) / METRICS_FILENAME
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
