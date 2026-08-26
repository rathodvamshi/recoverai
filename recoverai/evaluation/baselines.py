"""Baselines A/B/C (PRD section 14.1) — what the AI strategy must beat."""
from __future__ import annotations


def baseline_always_retry(row, contacts_so_far: int, retry_count: int) -> str:
    if row.get("cancelled") or row.get("already_captured"):
        return "stop"
    if retry_count >= 2:
        return "stop"
    return "retry"


def baseline_always_payment_link(row, contacts_so_far: int, retry_count: int) -> str:
    if row.get("cancelled") or row.get("already_captured"):
        return "stop"
    if contacts_so_far >= 2:
        return "stop"
    return "payment_link"


def baseline_static_rules(row, contacts_so_far: int, retry_count: int) -> str:
    """Fixed if/else on failure reason — no economics, no personalization."""
    if row.get("cancelled") or row.get("already_captured"):
        return "stop"
    reason = row["failure_reason"]
    if reason in ("bank_server_error", "card_declined_temporary"):
        return "retry" if retry_count < 2 else "stop"
    if reason in ("insufficient_funds", "card_expired"):
        return "payment_link" if contacts_so_far < 2 else "stop"
    if reason == "risk_block":
        return "human_escalation" if row["amount"] >= 500 else "stop"
    return "stop"
