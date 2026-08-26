"""Model artifact lifecycle: save -> reload must predict identically."""
import json

import joblib
import sklearn

from recoverai.services.recovery.actions import ACTIONS
from recoverai.services.recovery.model_store import load_metrics, load_model
from recoverai.services.recovery.probability_model import FEATURE_COLS, RecoveryProbabilityModel
from recoverai.services.recovery.training import split_dataset
from recoverai.services.simulation.dataset_generator import generate_dataset
from scripts.train_model import train_and_save


def _trained_pair(seed=7, n=120):
    df = generate_dataset(n, seed=seed)
    train_df, val_df, held_out_df = split_dataset(df, seed)
    model = RecoveryProbabilityModel()
    model.train(train_df, val_df, seed=seed)
    return model, held_out_df


def test_roundtrip_predictions_identical(tmp_path):
    model, held_out = _trained_pair()

    train_and_save(n_cases=120, seed=7, out_dir=tmp_path)
    loaded = joblib.load(tmp_path / "model.joblib")

    for _, row in held_out.iterrows():
        for action in ACTIONS:
            # pickled float64s survive byte-exact: no tolerance allowed here
            assert loaded.predict(row, action) == model.predict(row, action)


def test_metadata_records_provenance(tmp_path):
    train_and_save(n_cases=120, seed=7, out_dir=tmp_path)
    meta = json.loads((tmp_path / "model_metrics.json").read_text(encoding="utf-8"))

    assert meta["dataset_version"] == "synthetic-v1"
    assert meta["n_cases"] == 120
    assert meta["seed"] == 7
    assert meta["feature_cols"] == list(FEATURE_COLS)
    assert meta["sklearn_version"] == sklearn.__version__
    assert set(meta["metrics"]) == {
        "roc_auc", "pr_auc", "brier", "val_positive_rate", "n_train", "n_val"}


def test_load_model_degrades_gracefully_when_missing(tmp_path):
    assert load_model(artifact_dir=tmp_path) is None
    assert load_metrics(artifact_dir=tmp_path) is None


def test_store_helpers_read_written_artifacts(tmp_path):
    model, _ = _trained_pair()
    train_and_save(n_cases=120, seed=7, out_dir=tmp_path)

    loaded = load_model(artifact_dir=tmp_path)
    metrics = load_metrics(artifact_dir=tmp_path)
    assert isinstance(loaded, RecoveryProbabilityModel)
    assert metrics["seed"] == 7 and metrics["sklearn_version"] == sklearn.__version__
