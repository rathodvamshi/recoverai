"""
Golden regression gate for the Recovery Lab.

History: the orchestrator extraction (engine.run_case) was proven faithful
against a verbatim copy of the original inline harness loop — that fast
legacy-comparison test passed on the full strategy × case matrix and was
then retired, since Phase 3 intentionally changes decision-path behavior
and re-editing a frozen "reference copy" after every fix would make it
tautological. The proof lives in git history.

What guards the numbers now:
  * this module's slow test — the full 10k-case lab must reproduce the
    committed golden aggregates exactly (tests/golden/), and
  * tests/test_engine_behavior.py — targeted unit tests for each
    decision-path property, plus
  * the optimizer / policy / world / baselines / compliance unit suites.

After any INTENTIONAL behavioral change: regenerate the golden artifacts
from a verified run and commit them together with the change.
"""
import json
import os
from pathlib import Path

import pytest

from recoverai.evaluation.run_experiment import main

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"


@pytest.mark.slow
def test_full_run_matches_golden():
    """Full 10k-case lab vs the committed golden baseline."""
    if os.environ.get("RECOVERAI_SLOW") != "1":
        pytest.skip("set RECOVERAI_SLOW=1 to run the full-experiment parity check")
    report, _ = main()
    golden = json.loads((GOLDEN_DIR / "recovery_lab_report.json").read_text(encoding="utf-8"))
    assert report["eligible_amount_at_risk"] == golden["eligible_amount_at_risk"]
    assert report["model_metrics"] == golden["model_metrics"]
    assert report["strategy_results"] == golden["strategy_results"]
    assert report["uplift_ai_vs_best_baseline"] == golden["uplift_ai_vs_best_baseline"]
