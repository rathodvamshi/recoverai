"""
Candidate Action Generator (PRD 9.6) + Recovery Strategy Optimizer (PRD 9.7).

Expected Net Recovery = P(recovery) * amount - action_cost - expected_discount_cost - friction_cost

The optimizer can and does choose STOP — whenever every actionable candidate
has non-positive expected net recovery. (PRD 9.8 send-timing intelligence is
deliberately not modeled yet; actions are evaluated as immediate.)
"""
from __future__ import annotations
from dataclasses import dataclass
from recoverai.services.recovery.actions import ACTIONS
from recoverai.services.simulation.world import ACTION_BASE_COST

EXPECTED_DISCOUNT_RATE = {"retry": 0.0, "payment_link": 0.05, "reminder": 0.0, "human_escalation": 0.02}

# Historical default retry cap; Policy.max_retry_attempts is threaded through
# generate_candidates so a future Policy Center can raise/lower it without
# touching this module.
DEFAULT_MAX_RETRY_ATTEMPTS = 2


@dataclass
class Candidate:
    action: str
    probability: float
    cost: float
    discount_cost: float
    friction_cost: float
    expected_net_recovery: float
    rationale: str


def friction_cost(action: str, contacts_so_far: int) -> float:
    """Bounded heuristic friction cost, in rupees, standing in for relationship damage."""
    base = {"retry": 2.0, "payment_link": 3.0, "reminder": 4.0, "human_escalation": 6.0}[action]
    fatigue_multiplier = 1 + 0.5 * contacts_so_far
    return round(base * fatigue_multiplier, 2)


def generate_candidates(row, model, contacts_so_far: int, retry_count: int,
                        max_retry_attempts: int = DEFAULT_MAX_RETRY_ATTEMPTS) -> list[Candidate]:
    """Builds candidates + always includes STOP so the optimizer can choose it."""
    candidates = []

    if row.get("cancelled"):
        # deterministic short-circuit: never propose a paid action on a cancellation
        return [Candidate("stop", 0.0, 0.0, 0.0, 0.0, 0.0, "customer cancelled — recovery not applicable")]

    for action in ACTIONS:
        if action == "retry" and retry_count >= max_retry_attempts:
            continue  # prerequisite: retry has a max-attempts cap
        if action == "human_escalation" and row["amount"] < 500:
            continue  # not worth escalation cost for small amounts

        p = model.predict(row, action)
        cost = ACTION_BASE_COST[action]
        discount = round(row["amount"] * EXPECTED_DISCOUNT_RATE[action] * p, 2)
        friction = friction_cost(action, contacts_so_far)
        expected_net = p * row["amount"] - cost - discount - friction
        candidates.append(Candidate(
            action=action, probability=round(p, 4), cost=cost, discount_cost=discount,
            friction_cost=friction, expected_net_recovery=round(expected_net, 2),
            rationale=f"P(recover)={p:.2f} on amount ₹{row['amount']:.0f}, "
                      f"net after cost ₹{cost:.0f}+discount ₹{discount:.0f}+friction ₹{friction:.0f}",
        ))

    # STOP is always a candidate, at zero expected net recovery and zero cost
    candidates.append(Candidate("stop", 0.0, 0.0, 0.0, 0.0, 0.0,
                                 "baseline: taking no action costs nothing and risks nothing"))
    return candidates


def choose_best(candidates: list[Candidate]) -> Candidate:
    return max(candidates, key=lambda c: c.expected_net_recovery)
