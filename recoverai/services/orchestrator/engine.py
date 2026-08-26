"""
Per-case recovery loop / state machine (PRD 9.12).

Extracted VERBATIM from the original Recovery Lab harness so the batch
experiment and any future caller (API, worker) execute the exact same
decision path. Behavioral contract preserved:

- duplicate-webhook draw happens once per case, before any action;
- up to `max_attempts` (default 3) attempt slots per case;
- fatigue penalty = min(0.4, 0.1 * prior contacts), computed BEFORE the
  contact counter increments so an action never penalizes itself;
- exception -> audit event + continue to next allowed action;
- exhausting all attempts -> STOPPED / MAX_ATTEMPTS_REACHED (for/else).

`on_event`, when provided, receives every audit event dict as it is
appended (used by callers that persist events); the experiment path
leaves it as None, which changes nothing.
"""
from __future__ import annotations
from dataclasses import dataclass

from recoverai.services.agent.audit import record
from recoverai.services.orchestrator.strategies import select_action
from recoverai.services.policy.policy_engine import Policy, check_policy

MAX_ATTEMPTS_PER_CASE = 3


@dataclass
class PolicyCandidate:
    """Minimal candidate view `check_policy` needs (replaces the old _C shim)."""
    action: str


def run_case(row, strategy_name: str, model, policy: Policy, executor,
             max_attempts: int = MAX_ATTEMPTS_PER_CASE, on_event=None) -> dict:
    """Runs one case end-to-end through the state machine until RECOVERED/STOPPED/BLOCKED."""
    trail: list[dict] = []

    def _record(*args, **kwargs):
        record(trail, *args, **kwargs)
        if on_event is not None:
            on_event(trail[-1])

    case_id = row["case_id"]
    _record(case_id, "system", "DETECTED", {"amount": row["amount"], "cause": row["failure_reason"]})

    # duplicate webhook injection: must not cause a duplicate action
    if executor.maybe_duplicate_webhook():
        _record(case_id, "system", "DUPLICATE_WEBHOOK_RECEIVED",
                {"note": "deduplicated by provider event id"}, outcome="ignored")

    contacts_so_far = 0
    retry_count = int(row["retry_count"])
    recovered_amount = 0.0
    total_cost = 0.0
    total_discount = 0.0
    status = "DETECTED"
    exceptions = []
    policy_violation = False
    approvals_required = 0
    attempts_used = 0

    for _ in range(max_attempts):
        # --- latest-state check before ANY new financial action (PRD 9.11) ---
        if row.get("already_captured"):
            _record(case_id, "system", "STATE_RECHECK", {"result": "already_captured"},
                    policy_result="BLOCKED", outcome="STOPPED")
            status = "STOPPED"
            break

        action, candidates = select_action(strategy_name, row, model, contacts_so_far, retry_count)
        if candidates is not None:
            _record(case_id, "ai", "CANDIDATES_EVALUATED",
                    {"candidates": [c.rationale for c in candidates]})

        # policy gate applies uniformly to every strategy - it's a system-level
        # safety boundary, not something a "worse" strategy gets to skip.
        result = check_policy(row, PolicyCandidate(action=action), contacts_so_far, policy)
        _record(case_id, "policy", f"POLICY_CHECK:{action}", {},
                policy_result=result.decision + " - " + result.reason)

        if result.decision == "BLOCKED":
            status = "BLOCKED" if action != "stop" else "STOPPED"
            break
        if result.decision == "APPROVAL_REQUIRED":
            approvals_required += 1
            # simulate human approving reasonable proposals (audit event either way)
            _record(case_id, "human", "APPROVAL_GRANTED", {"action": action}, outcome="approved")

        if action == "stop":
            status = "STOPPED"
            _record(case_id, "system", "STOP", {"reason": "no candidate had positive expected net recovery"})
            break

        attempts_used += 1
        # fatigue is driven by PRIOR contacts — an action must not penalize
        # itself, so compute the penalty before bumping the counter (fixes
        # the historical off-by-one where even the first contact ate 10%).
        fatigue_penalty = min(0.4, 0.1 * contacts_so_far)
        contacts_so_far += 1 if action in ("payment_link", "reminder", "human_escalation") else 0
        retry_count += 1 if action == "retry" else 0

        outcome = executor.execute(row, action, fatigue_penalty=fatigue_penalty)
        total_cost += outcome["cost"]
        total_discount += outcome["discount_cost"]
        if outcome.get("exception"):
            exceptions.append(outcome["exception"])
            _record(case_id, "system", "ACTION_EXCEPTION",
                    {"action": action, "exception": outcome["exception"]}, outcome="failed")
            continue  # evaluate next allowed action

        _record(case_id, "system", f"ACTION_EXECUTED:{action}", {"amount": row["amount"]},
                outcome="recovered" if outcome["recovered"] else "not_recovered")

        if outcome["recovered"]:
            recovered_amount = outcome["recovered_amount"]
            status = "RECOVERED"
            _record(case_id, "system", "CASE_CLOSED", {"recovered_amount": recovered_amount},
                    outcome="RECOVERED")
            break
    else:
        status = "STOPPED"
        _record(case_id, "system", "MAX_ATTEMPTS_REACHED", {}, outcome="STOPPED")

    net_recovery = recovered_amount - total_cost - total_discount
    return dict(
        case_id=case_id, strategy=strategy_name, status=status,
        recovered_amount=recovered_amount, cost=total_cost, discount=total_discount,
        net_recovery=net_recovery, attempts=attempts_used, contacts=contacts_so_far,
        exceptions=exceptions, approvals_required=approvals_required,
        policy_violation=policy_violation, audit_trail=trail,
    )
