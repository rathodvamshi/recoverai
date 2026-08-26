from __future__ import annotations
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from apps.api.deps import get_session
from apps.api.schemas import QueueStats, ReasonCount
from recoverai.db.orm import RecoveryCase

router = APIRouter(prefix="/queue", tags=["queue"])


@router.get("/stats", response_model=QueueStats)
def stats(session: Session = Depends(get_session)) -> QueueStats:
    base = session.query(RecoveryCase)

    total = base.count()
    by_status_rows = session.query(RecoveryCase.status, func.count(RecoveryCase.id)).group_by(RecoveryCase.status)
    by_status = {status.value if hasattr(status, "value") else str(status): int(n) for status, n in by_status_rows}

    sums = session.query(
        func.coalesce(func.sum(RecoveryCase.amount_at_risk), 0.0),
        func.coalesce(func.sum(RecoveryCase.recovered_amount), 0.0),
        func.coalesce(func.sum(RecoveryCase.net_recovery), 0.0),
        func.avg(RecoveryCase.recovery_probability),
    ).one()

    reasons = (
        session.query(RecoveryCase.cause, func.count(RecoveryCase.id).label("n"))
        .group_by(RecoveryCase.cause)
        .order_by(func.count(RecoveryCase.id).desc())
        .limit(5)
        .all()
    )

    avg_probability = round(float(sums[3]), 4) if sums[3] is not None else None
    return QueueStats(
        total_cases=total,
        by_status=by_status,
        amount_at_risk_total=round(float(sums[0]), 2),
        recovered_total=round(float(sums[1]), 2),
        net_recovery_total=round(float(sums[2]), 2),
        avg_recovery_probability=avg_probability,
        top_reasons=[ReasonCount(reason=reason, count=int(n)) for reason, n in reasons],
    )
