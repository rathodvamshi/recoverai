"""
World Simulator (PRD section 23).

Mirrors what a real provider + real customer would do, without pretending
these are real payments. Every record here is environment=SIMULATION.

This module is the only place allowed to see `true_affinity`. It converts
(case, action) -> (recovered: bool, recovered_amount, cost, discount_cost).
The optimizer and policy engine never see this function or its inputs.
"""
from __future__ import annotations
import numpy as np

ACTION_BASE_COST = {
    "retry": 5.0,
    "payment_link": 20.0,
    "reminder": 2.0,
    "human_escalation": 150.0,
    "stop": 0.0,
}

# How much of the customer's true affinity each action channel can realize.
# This is deliberately reason-dependent: no single action dominates every
# case, so a strategy that picks the SAME action for every case (any of the
# baselines) necessarily leaves money on the table somewhere. This mirrors
# reality — retrying a card that's genuinely expired never works, and
# sending a payment link to someone mid-transient-glitch is overkill.
ACTION_EFFECTIVENESS_BY_REASON = {
    "card_declined_temporary": {"retry": 0.80, "payment_link": 0.55, "reminder": 0.30, "human_escalation": 0.70},
    "bank_server_error":       {"retry": 0.75, "payment_link": 0.55, "reminder": 0.25, "human_escalation": 0.65},
    "insufficient_funds":      {"retry": 0.10, "payment_link": 0.80, "reminder": 0.45, "human_escalation": 0.70},
    "card_expired":            {"retry": 0.02, "payment_link": 0.85, "reminder": 0.35, "human_escalation": 0.70},
    "risk_block":              {"retry": 0.05, "payment_link": 0.25, "reminder": 0.10, "human_escalation": 0.80},
    "customer_cancelled":      {"retry": 0.0, "payment_link": 0.0, "reminder": 0.0, "human_escalation": 0.0},
}

FAILURE_INJECTION_RATE = {
    "duplicate_webhook": 0.03,
    "api_timeout": 0.02,
    "payment_link_creation_error": 0.015,
}


def simulate_action(row, action: str, fatigue_penalty: float, rng: np.random.Generator) -> dict:
    """Returns a dict describing what actually happened in the simulated world."""
    cost = ACTION_BASE_COST[action]
    discount_cost = 0.0

    if action == "stop":
        # stopping touches no provider, so no failure injection applies
        return dict(recovered=False, recovered_amount=0.0, cost=0.0, discount_cost=0.0, exception=None)

    # --- stale-state / already-captured race (PRD 9.11 critical rule) ---
    if row["already_captured"]:
        return dict(recovered=True, recovered_amount=0.0,  # already recovered by other channel, we add 0 new money
                    cost=0.0, discount_cost=0.0, exception="already_paid_race_detected",
                    blocked_duplicate=True)

    # --- random provider failure injection ---
    r = rng.random()
    if action == "payment_link" and r < FAILURE_INJECTION_RATE["payment_link_creation_error"]:
        return dict(recovered=False, recovered_amount=0.0, cost=cost * 0.1,
                    discount_cost=0.0, exception="payment_link_creation_error")
    if r < FAILURE_INJECTION_RATE["api_timeout"]:
        return dict(recovered=False, recovered_amount=0.0, cost=cost * 0.1,
                    discount_cost=0.0, exception="api_timeout")

    if row["cancelled"]:
        # terminal cause: nothing recovers it, mirrors PRD's "stop" example
        return dict(recovered=False, recovered_amount=0.0, cost=cost, discount_cost=0.0, exception=None)

    # payment links sometimes carry a small incentive discount in practice
    if action == "payment_link" and rng.random() < 0.12:
        discount_cost = round(row["amount"] * rng.uniform(0.02, 0.08), 2)

    effectiveness = ACTION_EFFECTIVENESS_BY_REASON.get(row["failure_reason"], {}).get(action, 0.4)
    effective_p = row["true_affinity"] * effectiveness * (1 - fatigue_penalty)
    effective_p = float(np.clip(effective_p, 0, 0.98))
    recovered = rng.random() < effective_p

    return dict(
        recovered=recovered,
        recovered_amount=row["amount"] if recovered else 0.0,
        cost=cost,
        discount_cost=discount_cost,
        exception=None,
    )


def duplicate_webhook_injected(rng: np.random.Generator) -> bool:
    return rng.random() < FAILURE_INJECTION_RATE["duplicate_webhook"]
