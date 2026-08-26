"""Audit Trail (PRD section 9.13). Every decision is reconstructable."""
from __future__ import annotations
import uuid
import time


def record(trail: list, case_id: str, actor_type: str, action: str, evidence: dict,
           policy_result: str | None = None, outcome: str | None = None):
    trail.append(dict(
        event_id=uuid.uuid4().hex[:12],
        case_id=case_id,
        actor_type=actor_type,
        action=action,
        evidence=evidence,
        policy_result=policy_result,
        timestamp=time.time(),
        outcome=outcome,
    ))
