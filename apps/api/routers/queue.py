from __future__ import annotations
from fastapi import APIRouter, Depends
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from apps.api.deps import get_session
from apps.api.schemas import (
    QueueStats, ReasonCount,
    QueueOutcomesResponse, OutcomeByAction, OutcomeByCause,
)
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


@router.get("/outcomes", response_model=QueueOutcomesResponse)
def outcomes(session: Session = Depends(get_session)) -> QueueOutcomesResponse:
    """Aggregate recovery outcomes by intervention/action and by cause."""
    # Outcomes by action
    action_rows = (
        session.query(
            RecoveryCase.chosen_action,
            func.count(RecoveryCase.id).label("total_cases"),
            func.sum(RecoveryCase.recovered_amount).label("total_recovered"),
            func.sum(RecoveryCase.net_recovery).label("total_net_recovery"),
            func.sum(case((RecoveryCase.recovered_amount > 0, 1), else_=0)).label("recovered_cases"),
        )
        .filter(RecoveryCase.chosen_action.isnot(None))
        .group_by(RecoveryCase.chosen_action)
        .all()
    )

    by_action = []
    for row in action_rows:
        total = int(row.total_cases)
        recovered = int(row.recovered_cases or 0)
        total_recovered = float(row.total_recovered or 0.0)
        total_net = float(row.total_net_recovery or 0.0)
        by_action.append(OutcomeByAction(
            action=row.chosen_action,
            total_cases=total,
            recovered_cases=recovered,
            recovery_rate=round(recovered / total, 4) if total > 0 else 0.0,
            total_recovered=round(total_recovered, 2),
            total_net_recovery=round(total_net, 2),
            avg_recovered_per_case=round(total_recovered / total, 2) if total > 0 else 0.0,
        ))

    # Outcomes by cause
    cause_rows = (
        session.query(
            RecoveryCase.cause,
            func.count(RecoveryCase.id).label("total_cases"),
            func.sum(RecoveryCase.recovered_amount).label("total_recovered"),
            func.sum(RecoveryCase.net_recovery).label("total_net_recovery"),
            func.sum(case((RecoveryCase.recovered_amount > 0, 1), else_=0)).label("recovered_cases"),
        )
        .group_by(RecoveryCase.cause)
        .all()
    )

    by_cause = []
    for row in cause_rows:
        total = int(row.total_cases)
        recovered = int(row.recovered_cases or 0)
        total_recovered = float(row.total_recovered or 0.0)
        total_net = float(row.total_net_recovery or 0.0)
        # Find top action for this cause
        top_action_row = (
            session.query(
                RecoveryCase.chosen_action,
                func.sum(RecoveryCase.recovered_amount).label("recovered_sum"),
            )
            .filter(RecoveryCase.cause == row.cause, RecoveryCase.chosen_action.isnot(None))
            .group_by(RecoveryCase.chosen_action)
            .order_by(func.sum(RecoveryCase.recovered_amount).desc())
            .first()
        )
        by_cause.append(OutcomeByCause(
            cause=row.cause,
            total_cases=total,
            recovered_cases=recovered,
            recovery_rate=round(recovered / total, 4) if total > 0 else 0.0,
            total_recovered=round(total_recovered, 2),
            total_net_recovery=round(total_net, 2),
            top_action=top_action_row.chosen_action if top_action_row else None,
        ))

    # Overall
    overall_total = total
    overall_recovered = sum(r.recovered_cases for r in by_action)
    overall_recovery_rate = round(overall_recovered / overall_total, 4) if overall_total > 0 else 0.0
    overall_net_recovery = round(sum(r.total_net_recovery for r in by_action), 2)

    return QueueOutcomesResponse(
        by_action=by_action,
        by_cause=by_cause,
        overall_recovery_rate=overall_recovery_rate,
        overall_net_recovery=overall_net_recovery,
    )
