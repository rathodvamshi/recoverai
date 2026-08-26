from __future__ import annotations
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from apps.api.deps import get_session
from apps.api.schemas import PolicyIn, PolicyOut
from recoverai.db.converter import persist_policy_defaults
from recoverai.db.orm import Policy as PolicyRow

router = APIRouter(prefix="/policy", tags=["policy"])


def _get_row(session: Session) -> PolicyRow:
    row = session.get(PolicyRow, 1)
    if row is None:
        persist_policy_defaults(session)
        row = session.get(PolicyRow, 1)
    return row


def _out(row: PolicyRow) -> PolicyOut:
    return PolicyOut(
        active=row.active,
        auto_recovery_max_amount=row.auto_recovery_max_amount,
        max_retry_attempts=row.max_retry_attempts,
        max_customer_contacts=row.max_customer_contacts,
        approval_threshold=row.approval_threshold,
        high_risk_severities=list(row.high_risk_severities or []),
        min_cooldown_hours=row.min_cooldown_hours,
        updated_at=row.updated_at,
    )


@router.get("", response_model=PolicyOut)
def get_policy(session: Session = Depends(get_session)) -> PolicyOut:
    return _out(_get_row(session))


@router.put("", response_model=PolicyOut)
def update_policy(body: PolicyIn, session: Session = Depends(get_session)) -> PolicyOut:
    """Live-updates the Control Brain: the next /candidates and /execute calls
    read this row (retry cap flows into generate_candidates via the kwarg
    threaded in Phase 3)."""
    row = _get_row(session)
    row.active = body.active
    row.auto_recovery_max_amount = body.auto_recovery_max_amount
    row.max_retry_attempts = body.max_retry_attempts
    row.max_customer_contacts = body.max_customer_contacts
    row.approval_threshold = body.approval_threshold
    row.high_risk_severities = body.high_risk_severities
    row.min_cooldown_hours = body.min_cooldown_hours
    session.commit()
    session.refresh(row)
    return _out(row)
