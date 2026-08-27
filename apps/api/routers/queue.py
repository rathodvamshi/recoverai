"""Queue + outcomes + evaluation endpoints.

Two pipelines, two SQL filters, two response contracts:

* GET /api/queue/stats        — LIVE (Payment.environment = RAZORPAY_TEST)
* GET /api/queue/outcomes     — LIVE outcomes only
* GET /api/evaluation/metrics — EVALUATION (Payment.environment = SIMULATION)

Simulation seed rows never enter live totals. Razorpay test rows never enter
evaluation totals. Ground-truth affinity stays on the server.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import case, desc, func
from sqlalchemy.orm import Session

from apps.api.data_mode import EVAL_LABEL, EVALUATION, LIVE, LIVE_LABEL
from apps.api.deps import get_session
from apps.api.schemas import (
    DataModeInfo,
    EvaluationBreakdown,
    OutcomeByAction,
    OutcomeByCause,
    QueueOutcomesResponse,
    QueueStats,
    ReasonCount,
)
from recoverai.db.orm import Environment, Payment, ProviderEvent, RecoveryCase, SimulationSecret

EVALUATION_DATASET_LABEL = "simulation fixture (environment=SIMULATION)"
AFFINITY_THRESHOLD = 0.1
FLAG_THRESHOLD = 0.1


def _live_cases(session: Session):
    return (
        session.query(RecoveryCase)
        .join(Payment, RecoveryCase.payment_id == Payment.payment_id)
        .filter(Payment.environment == Environment.RAZORPAY_TEST)
    )


def _live_filter(query):
    return query.join(Payment, RecoveryCase.payment_id == Payment.payment_id).filter(
        Payment.environment == Environment.RAZORPAY_TEST
    )


def _eval_rows(session: Session):
    return (
        session.query(RecoveryCase, Payment, SimulationSecret)
        .select_from(RecoveryCase)
        .join(Payment, RecoveryCase.payment_id == Payment.payment_id)
        .outerjoin(SimulationSecret, RecoveryCase.case_id == SimulationSecret.case_id)
        .filter(Payment.environment == Environment.SIMULATION)
        .all()
    )


def stats(session: Session = Depends(get_session)) -> QueueStats:  # type: ignore[valid-type]
    base = _live_cases(session)
    total = base.count()
    by_status_rows = (
        _live_filter(session.query(RecoveryCase.status, func.count(RecoveryCase.id)))
        .group_by(RecoveryCase.status)
        .all()
    )
    by_status = {
        status.value if hasattr(status, "value") else str(status): int(n)
        for status, n in by_status_rows
    }
    sums = _live_filter(
        session.query(
            func.coalesce(func.sum(RecoveryCase.amount_at_risk), 0.0),
            func.coalesce(func.sum(RecoveryCase.recovered_amount), 0.0),
            func.coalesce(func.sum(RecoveryCase.net_recovery), 0.0),
            func.avg(RecoveryCase.recovery_probability),
        )
    ).one()
    reasons = (
        _live_filter(
            session.query(RecoveryCase.cause, func.count(RecoveryCase.id).label("n"))
        )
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
        data_mode=LIVE,
        source_label=LIVE_LABEL,
    )


def outcomes(session: Session = Depends(get_session)) -> QueueOutcomesResponse:  # type: ignore[valid-type]
    action_rows = (
        _live_filter(
            session.query(
                RecoveryCase.chosen_action,
                func.count(RecoveryCase.id).label("total_cases"),
                func.sum(RecoveryCase.recovered_amount).label("total_recovered"),
                func.sum(RecoveryCase.net_recovery).label("total_net_recovery"),
                func.sum(case((RecoveryCase.recovered_amount > 0, 1), else_=0)).label(
                    "recovered_cases"
                ),
            )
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
        by_action.append(
            OutcomeByAction(
                action=row.chosen_action,
                total_cases=total,
                recovered_cases=recovered,
                recovery_rate=round(recovered / total, 4) if total > 0 else 0.0,
                total_recovered=round(total_recovered, 2),
                total_net_recovery=round(total_net, 2),
                avg_recovered_per_case=round(total_recovered / total, 2) if total > 0 else 0.0,
            )
        )

    cause_rows = (
        _live_filter(
            session.query(
                RecoveryCase.cause,
                func.count(RecoveryCase.id).label("total_cases"),
                func.sum(RecoveryCase.recovered_amount).label("total_recovered"),
                func.sum(RecoveryCase.net_recovery).label("total_net_recovery"),
                func.sum(case((RecoveryCase.recovered_amount > 0, 1), else_=0)).label(
                    "recovered_cases"
                ),
            )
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
        top_action_row = (
            _live_filter(
                session.query(
                    RecoveryCase.chosen_action,
                    func.sum(RecoveryCase.recovered_amount).label("recovered_sum"),
                )
            )
            .filter(RecoveryCase.cause == row.cause, RecoveryCase.chosen_action.isnot(None))
            .group_by(RecoveryCase.chosen_action)
            .order_by(func.sum(RecoveryCase.recovered_amount).desc())
            .first()
        )
        by_cause.append(
            OutcomeByCause(
                cause=row.cause,
                total_cases=total,
                recovered_cases=recovered,
                recovery_rate=round(recovered / total, 4) if total > 0 else 0.0,
                total_recovered=round(total_recovered, 2),
                total_net_recovery=round(total_net, 2),
                top_action=top_action_row.chosen_action if top_action_row else None,
            )
        )

    overall_total = _live_cases(session).count()
    overall_recovered = sum(r.recovered_cases for r in by_action)
    overall_recovery_rate = (
        round(overall_recovered / overall_total, 4) if overall_total > 0 else 0.0
    )
    overall_net_recovery = round(sum(r.total_net_recovery for r in by_action), 2)
    return QueueOutcomesResponse(
        by_action=by_action,
        by_cause=by_cause,
        overall_recovery_rate=overall_recovery_rate,
        overall_net_recovery=overall_net_recovery,
        data_mode=LIVE,
        source_label=LIVE_LABEL,
    )


def evaluation_metrics(session: Session = Depends(get_session)) -> EvaluationBreakdown:  # type: ignore[valid-type]
    eval_cases = _eval_rows(session)
    total_cases = len(eval_cases)
    with_affinity = [row for row in eval_cases if row.SimulationSecret is not None]
    n_with_affinity = len(with_affinity)
    recoverable = [
        row for row in with_affinity if row.SimulationSecret.true_affinity > AFFINITY_THRESHOLD
    ]
    n_recoverable = len(recoverable)
    flagged = [
        row
        for row in eval_cases
        if row.RecoveryCase.recovery_probability is not None
        and row.RecoveryCase.recovery_probability > FLAG_THRESHOLD
    ]
    n_flagged = len(flagged)
    flagged_with_gt = [row for row in flagged if row.SimulationSecret is not None]

    precision = recall = fpr = fnr = None
    correct_decisions = None
    if n_with_affinity > 0:
        tp = sum(
            1
            for row in flagged_with_gt
            if row.SimulationSecret.true_affinity > AFFINITY_THRESHOLD
        )
        fp = sum(
            1
            for row in flagged_with_gt
            if row.SimulationSecret.true_affinity <= AFFINITY_THRESHOLD
        )
        fn = n_recoverable - tp
        tn = n_with_affinity - n_recoverable - fp
        precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
        recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
        fpr = round(fp / (fp + tn), 4) if (fp + tn) > 0 else None
        fnr = round(fn / (fn + tp), 4) if (fn + tp) > 0 else None
        correct_decisions = tp + tn

    amount_at_risk = sum(row.RecoveryCase.amount_at_risk for row in eval_cases)
    recovered = sum(row.RecoveryCase.recovered_amount for row in eval_cases)
    net = sum(row.RecoveryCase.net_recovery for row in eval_cases)

    by_intervention: dict[str, dict[str, float]] = {}
    by_reason: dict[str, dict[str, float]] = {}
    by_severity: dict[str, dict[str, float]] = {}

    def _collect(bucket: dict[str, dict[str, float]], key: str | None, amount: float, recovered_val: float) -> None:
        label = str(key or "unknown")
        slot = bucket.setdefault(
            label, {"count": 0, "recovery_rate": 0.0, "amount": 0.0, "recovered": 0.0}
        )
        slot["count"] += 1
        slot["amount"] += amount
        slot["recovered"] += recovered_val

    for row in eval_cases:
        _collect(
            by_intervention,
            row.RecoveryCase.chosen_action or "unevaluated",
            row.RecoveryCase.amount_at_risk,
            row.RecoveryCase.recovered_amount,
        )
        _collect(
            by_reason,
            row.RecoveryCase.cause or "unknown",
            row.RecoveryCase.amount_at_risk,
            row.RecoveryCase.recovered_amount,
        )
        _collect(
            by_severity,
            row.Payment.failure_severity or "unknown",
            row.RecoveryCase.amount_at_risk,
            row.RecoveryCase.recovered_amount,
        )

    for category in (by_intervention, by_reason, by_severity):
        for values in category.values():
            values["recovery_rate"] = (
                round(values["recovered"] / values["amount"], 4) if values["amount"] > 0 else 0.0
            )
            values["amount"] = round(values["amount"], 2)
            values["recovered"] = round(values["recovered"], 2)

    recovery_rate = round(recovered / amount_at_risk, 4) if amount_at_risk > 0 else 0.0
    return EvaluationBreakdown(
        total_cases_evaluated=total_cases,
        cases_with_affinity_above_threshold=n_recoverable,
        recovery_opportunities_identified=n_flagged,
        correct_recovery_decisions=correct_decisions,
        precision=precision,
        recall=recall,
        false_positive_rate=fpr,
        false_negative_rate=fnr,
        recovery_rate=recovery_rate,
        expected_recovery=round(net, 2),
        potential_recovery=round(amount_at_risk, 2),
        by_intervention_type=by_intervention,
        by_failure_reason=by_reason,
        by_severity=by_severity,
        data_mode=EVALUATION,
        source_label=EVAL_LABEL,
        dataset_version=f"{EVALUATION_DATASET_LABEL}; n={total_cases}",
        note="Evaluation/fixture data — not real financial transactions",
    )


def data_mode_info(session: Session = Depends(get_session)) -> DataModeInfo:  # type: ignore[valid-type]
    live_count = _live_cases(session).count()
    eval_count = (
        session.query(RecoveryCase)
        .join(Payment, RecoveryCase.payment_id == Payment.payment_id)
        .filter(Payment.environment == Environment.SIMULATION)
        .count()
    )
    return DataModeInfo(
        live_case_count=live_count,
        evaluation_case_count=eval_count,
        live_provider="razorpay" if live_count > 0 else None,
        evaluation_dataset_version=EVALUATION_DATASET_LABEL,
    )


router = APIRouter(prefix="/queue", tags=["queue"])
router.get("/stats", response_model=QueueStats)(stats)
router.get("/outcomes", response_model=QueueOutcomesResponse)(outcomes)
router.get("/data-mode", response_model=DataModeInfo)(data_mode_info)


class ProviderPaymentItem(BaseModel):
    payment_id: str
    provider_payment_id: str | None
    provider_order_id: str | None
    amount: float
    currency: str = "INR"
    status: str
    failure_reason: str | None
    failure_severity: str | None
    environment: str
    provider: str | None
    retry_count: int
    amount_at_risk: float
    case_id: str | None


class ProviderPaymentsResponse(BaseModel):
    items: list[ProviderPaymentItem]
    total: int
    data_mode: str = "LIVE"
    source_label: str = "LIVE — RAZORPAY"


class ProviderEventItem(BaseModel):
    provider_event_id: str
    event_type: str | None
    event_id: str | None
    provider: str | None
    amount: float | None
    currency: str | None
    status: str | None
    signature_verified: bool
    processing_status: str
    received_at: datetime | None
    payload_summary: dict[str, str] | None = None


class ProviderEventsAllResponse(BaseModel):
    items: list[ProviderEventItem]
    total: int
    data_mode: str = "LIVE"
    source_label: str = "LIVE — RAZORPAY"


def live_payments(session: Session = Depends(get_session)) -> ProviderPaymentsResponse:  # type: ignore[valid-type]
    payments = (
        session.query(Payment)
        .filter(Payment.environment == Environment.RAZORPAY_TEST)
        .all()
    )
    items = []
    for p in payments:
        case = session.query(RecoveryCase).filter(RecoveryCase.payment_id == p.payment_id).first()
        items.append(ProviderPaymentItem(
            payment_id=p.payment_id,
            provider_payment_id=p.provider_payment_id,
            provider_order_id=p.provider_order_id,
            amount=float(p.amount) if p.amount else 0.0,
            currency=p.currency or "INR",
            status=str(p.status.value) if hasattr(p.status, "value") else str(p.status) if p.status else "unknown",
            failure_reason=str(p.failure_reason.value) if hasattr(p.failure_reason, "value") else str(p.failure_reason) if p.failure_reason else None,
            failure_severity=str(p.failure_severity.value) if hasattr(p.failure_severity, "value") else str(p.failure_severity) if p.failure_severity else None,
            environment=str(p.environment.value) if hasattr(p.environment, "value") else str(p.environment),
            provider=str(p.provider) if p.provider else None,
            retry_count=p.retry_count or 0,
            amount_at_risk=float(case.amount_at_risk) if case else float(p.amount or 0),
            case_id=case.case_id if case else None,
        ))
    return ProviderPaymentsResponse(
        items=items,
        total=len(items),
        data_mode=LIVE,
        source_label=LIVE_LABEL,
    )


def live_provider_events(session: Session = Depends(get_session)) -> ProviderEventsAllResponse:  # type: ignore[valid-type]
    events = (
        session.query(ProviderEvent)
        .filter(ProviderEvent.provider == "razorpay")
        .order_by(desc(ProviderEvent.received_at))
        .all()
    )
    items = []
    for ev in events:
        payload = {}
        try:
            if ev.normalized_payload and isinstance(ev.normalized_payload, dict):
                payload = {k: str(v)[:200] for k, v in ev.normalized_payload.items()}
        except Exception:
            payload = {}
        amt = None
        if payload.get("amount"):
            try:
                amt = float(payload["amount"])
            except (ValueError, TypeError):
                amt = None
        items.append(ProviderEventItem(
            provider_event_id=ev.provider_event_id or "",
            event_type=str(ev.event_type) if ev.event_type else None,
            event_id=str(ev.event_id) if ev.event_id else None,
            provider=str(ev.provider) if ev.provider else None,
            amount=amt,
            currency=payload.get("currency"),
            status=payload.get("status"),
            signature_verified=bool(ev.signature_verified),
            processing_status=str(ev.processing_status) if ev.processing_status else "unknown",
            received_at=ev.received_at,
            payload_summary=payload or None,
        ))
    return ProviderEventsAllResponse(
        items=items,
        total=len(items),
        data_mode=LIVE,
        source_label=LIVE_LABEL,
    )

router.get("/payments", response_model=ProviderPaymentsResponse)(live_payments)
router.get("/provider-events", response_model=ProviderEventsAllResponse)(live_provider_events)

eval_router = APIRouter(prefix="/evaluation", tags=["evaluation"])
eval_router.get("/metrics", response_model=EvaluationBreakdown)(evaluation_metrics)
