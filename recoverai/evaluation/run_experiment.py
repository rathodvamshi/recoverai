"""
Recovery Lab (PRD section 24) / Experiment Protocol (PRD section 14.4).

1. Freeze dataset version and seed.
2. Split train/validation/held-out.
3. Train model only on training data.
4. Run AI strategy + 3 baselines on the SAME held-out set.
5. Report gross/net recovered, recovery rate, exceptions, stop quality,
   policy-violation rate (must be zero), and per-case audit trail.

The per-case loop itself lives in services/orchestrator/engine.py so the
experiment and any future caller execute the exact same decision path.

Run from the project root:
    python -m recoverai.evaluation.run_experiment
"""
from __future__ import annotations
import json
import os

import numpy as np

from recoverai.services.orchestrator.engine import MAX_ATTEMPTS_PER_CASE, run_case
from recoverai.services.orchestrator.executors.simulation_executor import SimulationExecutor
from recoverai.services.orchestrator.metrics import summarize
from recoverai.services.policy.compliance import annotate_result
from recoverai.services.policy.policy_engine import Policy
from recoverai.services.recovery.probability_model import RecoveryProbabilityModel
from recoverai.services.simulation.dataset_generator import generate_dataset

DATASET_VERSION = "synthetic-v1"
SEED = 42
N_CASES = 10000


def main(n_cases: int = N_CASES, seed: int = SEED):
    rng = np.random.default_rng(seed)
    df = generate_dataset(n_cases, seed=seed)

    # split: 60% train, 20% val, 20% held-out test
    df = df.sample(frac=1, random_state=seed).reset_index(drop=True)
    n = len(df)
    train_df = df.iloc[: int(n * 0.6)]
    val_df = df.iloc[int(n * 0.6): int(n * 0.8)]
    held_out_df = df.iloc[int(n * 0.8):].reset_index(drop=True)

    model = RecoveryProbabilityModel()
    model_metrics = model.train(train_df, val_df, seed=seed)

    policy = Policy()
    executor = SimulationExecutor(rng)
    eligible_amount = held_out_df.loc[~held_out_df["cancelled"], "amount"].sum()

    strategies = ["baseline_retry", "baseline_payment_link", "baseline_static", "ai_optimizer"]
    all_results = {}
    example_cases = {}

    for strat in strategies:
        results = []
        for _, row in held_out_df.iterrows():
            r = run_case(row, strat, model, policy, executor, max_attempts=MAX_ATTEMPTS_PER_CASE)
            # independent post-hoc compliance replay — makes policy_violations
            # a real measurement rather than an always-False constant
            annotate_result(r, row, policy)
            results.append(r)
        all_results[strat] = summarize(results, eligible_amount)
        # keep one recovered high-value case per strategy for the audit-trail demo
        recovered = [r for r in results if r["status"] == "RECOVERED"]
        if recovered:
            example_cases[strat] = max(recovered, key=lambda r: r["recovered_amount"])

    report = dict(
        dataset_version=DATASET_VERSION,
        seed=seed,
        n_cases_total=n_cases,
        n_held_out=len(held_out_df),
        eligible_amount_at_risk=round(float(eligible_amount), 2),
        model_metrics=model_metrics,
        strategy_results=all_results,
        uplift_ai_vs_best_baseline=None,
    )

    best_baseline_net = max(all_results[s]["net_recovered"] for s in strategies if s != "ai_optimizer")
    ai_net = all_results["ai_optimizer"]["net_recovered"]
    report["uplift_ai_vs_best_baseline"] = dict(
        absolute=round(ai_net - best_baseline_net, 2),
        percent=round(100 * (ai_net - best_baseline_net) / best_baseline_net, 2) if best_baseline_net else None,
    )

    return report, example_cases


if __name__ == "__main__":
    report, examples = main()
    print(json.dumps(report, indent=2))

    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
    os.makedirs(out_path, exist_ok=True)
    with open(os.path.join(out_path, "recovery_lab_report.json"), "w") as f:
        json.dump(report, f, indent=2)

    # dump one example audit trail per strategy for the judge demo
    example_trails = {k: v["audit_trail"] for k, v in examples.items()}
    with open(os.path.join(out_path, "example_audit_trails.json"), "w") as f:
        json.dump(example_trails, f, indent=2, default=str)

    print("\nSaved: results/recovery_lab_report.json and results/example_audit_trails.json")
