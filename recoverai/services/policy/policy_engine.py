"""
Control Brain / Policy Engine (PRD section 9.9).

The Recovery Brain (optimizer) proposes; this module decides authority.
Pure deterministic code — no LLM, no ML — because policy_violation_rate
must be zero in the final controlled system (PRD 14, North Star metrics).
"""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class Policy:
    auto_recovery_max_amount: float = 5000.0
    max_retry_attempts: int = 2
    max_customer_contacts: int = 2
    approval_threshold: float = 5000.0
    high_risk_severities: tuple = ("high",)
    min_cooldown_hours: float = 6.0


@dataclass
class PolicyResult:
    decision: str  # "APPROVED" | "APPROVAL_REQUIRED" | "BLOCKED"
    reason: str


def check_policy(row, candidate, contacts_so_far: int, policy: Policy) -> PolicyResult:
    # latest-state wins / stale-state protection is enforced by the caller
    # before this is ever invoked (re-fetch payment state first).
    if row.get("already_captured"):
        return PolicyResult("BLOCKED", "payment already captured — no further financial action")

    if row.get("cancelled") and candidate.action != "stop":
        return PolicyResult("BLOCKED", "customer cancelled — automated recovery not permitted")

    if candidate.action == "stop":
        return PolicyResult("APPROVED", "stop requires no authority check")

    if contacts_so_far >= policy.max_customer_contacts:
        return PolicyResult("BLOCKED", f"customer contact cap reached ({policy.max_customer_contacts})")

    # retries don't count against the contact cap; the attempts cap lives in
    # the optimizer's max_retry_attempts and MAX_ATTEMPTS_PER_CASE.

    if row["failure_severity"] in policy.high_risk_severities and candidate.action != "human_escalation":
        return PolicyResult("APPROVAL_REQUIRED", "high-risk failure reason requires human approval before automation")

    if row["amount"] > policy.approval_threshold:
        return PolicyResult("APPROVAL_REQUIRED", f"amount ₹{row['amount']:.0f} exceeds approval threshold")

    if row["amount"] <= policy.auto_recovery_max_amount:
        return PolicyResult("APPROVED", f"amount within auto-recovery limit (₹{policy.auto_recovery_max_amount:.0f})")

    return PolicyResult("APPROVAL_REQUIRED", "does not meet any auto-approval rule")
