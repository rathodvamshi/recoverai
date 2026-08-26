"""Strategy name -> action selection, extracted verbatim from the harness.

`select_action` returns (action, candidates) where `candidates` is populated
only for "ai_optimizer" (the audit trail embeds their rationales).
Unknown strategy names raise ValueError, exactly as before.
"""
from __future__ import annotations

from recoverai.evaluation.baselines import (
    baseline_always_payment_link,
    baseline_always_retry,
    baseline_static_rules,
)
from recoverai.services.recovery.optimizer import choose_best, generate_candidates


def select_action(strategy_name: str, row, model, contacts_so_far: int, retry_count: int):
    if strategy_name == "ai_optimizer":
        candidates = generate_candidates(row, model, contacts_so_far, retry_count)
        return choose_best(candidates).action, candidates
    if strategy_name == "baseline_retry":
        return baseline_always_retry(row, contacts_so_far, retry_count), None
    if strategy_name == "baseline_payment_link":
        return baseline_always_payment_link(row, contacts_so_far, retry_count), None
    if strategy_name == "baseline_static":
        return baseline_static_rules(row, contacts_so_far, retry_count), None
    raise ValueError(strategy_name)
