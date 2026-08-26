from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from apps.api.deps import get_model, get_session, load_policy
from apps.api.executions import build_observable_row, execute_case, preview_candidates
from apps.api.schemas import (
    AuditEventOut,
    CaseDetail,
    CaseSummary,
    CandidatesResponse,
    CasesResponse,
    CustomerOut,
    ExecuteOut,
    ExecuteRequest,
    PaymentOut,
)
from recoverai.db.orm import AuditEvent, CaseStatus, Payment, RecoveryCase

router = APIRouter(prefix="/cases", tags=["cases"])


def _summary(case: RecoveryCase, payment: Payment) -> CaseSummary:
    return CaseSummary(
        case_id=case.case_id,
        status=case.status.value if isinstance(case.status, CaseStatus) else str(case.status),
        cause=case.cause,
        failure_severity=payment.failure_severity,
        amount_at_risk=case.amount_at_risk,
        recovery_probability=case.recovery_probability,
        recovered_amount=case.recovered_amount,
        net_recovery=case.net_recovery,
        attempts=case.attempts,
        contacts=case.contacts,
        strategy_name=case.strategy_name,
    )


def _require_model(model):
    if model is None:
        raise HTTPException(
            status_code=503,
            detail="model artifact not loaded - run python -m scripts.train_model",
        )
    return model


@router.get("", response_model=CasesResponse)
def list_cases(
    session: Session = Depends(get_session),
    status: str | None = Query(default=None),
    min_amount: float | None = Query(default=None, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> CasesResponse:
    rows = (
        session.query(RecoveryCase, Payment)
        .join(Payment, RecoveryCase.payment_id == Payment.payment_id)
    )
    if status:
        try:
            rows = rows.filter(RecoveryCase.status == CaseStatus[status.upper()])
        except KeyError as exc:
            raise HTTPException(status_code=422, detail=f"unknown status '{status}'") from exc
    if min_amount is not None:
        rows = rows.filter(RecoveryCase.amount_at_risk >= min_amount)

    total = rows.count()
    ordered = rows.order_by(RecoveryCase.amount_at_risk.desc(), RecoveryCase.case_id)
    items = [_summary(case, payment) for case, payment in ordered.offset(offset).limit(limit)]
    return CasesResponse(items=items, total=total)


@router.get("/{case_id}", response_model=CaseDetail)
def case_detail(case_id: str, session: Session = Depends(get_session)) -> CaseDetail:
    try:
        case, payment, customer, _observable = build_observable_row(session, case_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=f"case '{case_id}' not found") from exc

    events = (
        session.query(AuditEvent)
        .filter(AuditEvent.case_id == case_id)
        .order_by(AuditEvent.timestamp.asc(), AuditEvent.id.asc())
        .all()
    )
    return CaseDetail(
        **_summary(case, payment).model_dump(),
        customer=CustomerOut(
            customer_id=customer.customer_id,
            tenure_days=customer.tenure_days,
            is_cold_start=customer.tenure_days < 14,
            prior_success_rate=customer.prior_success_rate,
            prior_failure_rate=customer.prior_failure_rate,
            lifetime_value=customer.lifetime_value,
            recent_contact_count=customer.recent_contact_count,
            recent_complaints=customer.recent_complaints,
            cancelled=customer.cancelled,
        ),
        payment=PaymentOut(
            payment_id=payment.payment_id,
            amount=payment.amount,
            currency=payment.currency,
            method=payment.method,
            status=payment.status,
            failure_reason=payment.failure_reason,
            failure_severity=payment.failure_severity,
            retry_count=payment.retry_count,
            already_captured=payment.already_captured,
        ),
        audit_trail=[
            AuditEventOut(
                event_id=e.event_id, actor_type=e.actor_type, action=e.action,
                evidence=e.evidence or {}, policy_result=e.policy_result,
                outcome=e.outcome, timestamp=e.timestamp,
            )
            for e in events
        ],
    )


@router.get("/{case_id}/candidates", response_model=CandidatesResponse)
def candidates_preview(
    case_id: str,
    session: Session = Depends(get_session),
    model=Depends(get_model),
) -> CandidatesResponse:
    _require_model(model)
    policy = load_policy(session)
    try:
        payload = preview_candidates(session, case_id, model, policy)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=f"case '{case_id}' not found") from exc
    return CandidatesResponse(**payload)


@router.post("/{case_id}/execute", response_model=ExecuteOut)
def execute(
    case_id: str,
    body: ExecuteRequest | None = None,
    session: Session = Depends(get_session),
    model=Depends(get_model),
) -> ExecuteOut:
    _require_model(model)
    policy = load_policy(session)
    rng_seed = body.rng_seed if body else None
    try:
        payload = execute_case(session, case_id, model, policy, rng_seed=rng_seed)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=f"case '{case_id}' not found") from exc
    return ExecuteOut(**payload)
