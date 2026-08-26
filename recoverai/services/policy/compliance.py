"""
Independent compliance auditor for recovery cases.

Replays a finished case's audit trail through check_policy WITHOUT reusing
any of the engine's gating state — if the two ever disagree about whether an
executed action was permitted, that is a policy_violation. This is what
makes the `policy_violations` metric a real measurement instead of the
tautology it used to be (it was initialized False and never set).
"""
from __future__ import annotations

from recoverai.services.orchestrator.engine import PolicyCandidate
from recoverai.services.policy.policy_engine import Policy, check_policy

CONTACT_ACTIONS = ("payment_link", "reminder", "human_escalation")


def violations_for_trail(row, trail: list[dict], policy: Policy) -> list[dict]:
    """Returns one entry per executed action the independent replay would BLOCK.

    Reconstructs contacts_so_far purely from the trail: every previously
    executed contact-type action counts toward the cap, mirroring how the
    engine incremented its counters.
    """
    violations = []
    contacts_so_far = 0
    for event in trail:
        action_name = event.get("action", "")
        if not action_name.startswith("ACTION_EXECUTED:"):
            continue
        executed = action_name.split(":", 1)[1]
        verdict = check_policy(row, PolicyCandidate(action=executed), contacts_so_far, policy)
        if verdict.decision == "BLOCKED":
            violations.append(dict(action=executed, reason=verdict.reason,
                                   at_contact_count=contacts_so_far))
        if executed in CONTACT_ACTIONS:
            contacts_so_far += 1
    return violations


def annotate_result(result: dict, row, policy: Policy) -> dict:
    """Sets result['policy_violation'] from an independent replay of its trail."""
    found = violations_for_trail(row, result["audit_trail"], policy)
    result["policy_violation"] = bool(found)
    result["policy_violations_detail"] = found
    return result
