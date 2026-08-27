from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from apps.api.deps import get_model, get_session, load_policy
from apps.api.executions import build_observable_row, execute_case, preview_candidates
from apps.api.schemas import (
    AuditEventOut,
    CaseDetail,
    CaseSummary,
    CandidateOut,
    CandidatesResponse,
    CasesResponse,
    CustomerOut,
    ExecuteOut,
    ExecuteRequest,
    PaymentOut,
    PolicyDecision,
    ProviderEventOut,
    ProviderEventsResponse,
    RecommendationItem,
    RecommendationRequest,
    RecommendationsResponse,
)
from apps.api.data_mode import EVAL_LABEL, EVALUATION, LIVE_LABEL, environment_for
from recoverai.db.converter import orm_case_to_pipeline_dict
from recoverai.db.orm import AuditEvent, CaseStatus, Customer, Payment, ProviderEvent, ProviderOperation, RecoveryCase
from recoverai.services.orchestrator.engine import PolicyCandidate
from recoverai.services.policy.compliance import check_policy
from recoverai.services.recovery.optimizer import choose_best, generate_candidates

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
        provider=case.provider,
        provider_payment_id=case.provider_payment_id,
        provider_order_id=case.provider_order_id,
        provider_case_reference=case.provider_case_reference,
        provider_payment_link_id=None,
        updated_at=case.updated_at,
        decision=case.decision,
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
    data_mode: str = Query(default="LIVE", pattern="^(LIVE|EVALUATION)$"),
) -> CasesResponse:
    rows = (
        session.query(RecoveryCase, Payment)
        .join(Payment, RecoveryCase.payment_id == Payment.payment_id)
        .filter(Payment.environment == environment_for(data_mode))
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
    source_label = EVAL_LABEL if data_mode == EVALUATION else LIVE_LABEL
    return CasesResponse(items=items, total=total, data_mode=data_mode, source_label=source_label)


@router.get("/{case_id}", response_model=CaseDetail)
def case_detail(case_id: str, session: Session = Depends(get_session)) -> CaseDetail:
    try:
        case, payment, customer, _observable = build_observable_row(session, case_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=f"case '{case_id}' not found") from exc

    # Authoritative source: provider_operations.provider_link_id for this case
    op = session.query(ProviderOperation).filter(
        ProviderOperation.case_id == case_id,
        ProviderOperation.operation == "payment_link",
    ).first()
    provider_payment_link_id = op.provider_link_id if op else None

    events = (
        session.query(AuditEvent)
        .filter(AuditEvent.case_id == case_id)
        .order_by(AuditEvent.timestamp.asc(), AuditEvent.id.asc())
        .all()
    )
    summary = _summary(case, payment)
    summary_dict = summary.model_dump()
    summary_dict["provider_payment_link_id"] = provider_payment_link_id
    return CaseDetail(
        **summary_dict,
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


@router.get("/{case_id}/provider-events", response_model=ProviderEventsResponse)
def get_provider_events_for_case(
    case_id: str,
    session: Session = Depends(get_session),
) -> ProviderEventsResponse:
    case = session.query(RecoveryCase).filter(RecoveryCase.case_id == case_id).first()
    if case is None:
        raise HTTPException(status_code=404, detail=f"case '{case_id}' not found")
    provider_payment_id = case.provider_payment_id
    provider_order_id = case.provider_order_id
    events = session.query(ProviderEvent).filter(
        ProviderEvent.provider == "razorpay",
    ).order_by(ProviderEvent.received_at.desc()).all()
    items = []
    for e in events:
        norm = e.normalized_payload or {}
        if not isinstance(norm, dict):
            continue
        event_payment_id = norm.get("provider_payment_id")
        event_order_id = norm.get("provider_order_id")
        matched = False
        if provider_payment_id and event_payment_id == provider_payment_id:
            matched = True
        if provider_order_id and event_order_id == provider_order_id:
            matched = True
        if not matched:
            continue
        amount_val = norm.get("amount")
        try:
            amount_float = float(amount_val) if amount_val is not None else None
        except (TypeError, ValueError):
            amount_float = None
        items.append(ProviderEventOut(
            provider_event_id=e.provider_event_id,
            event_type=e.event_type,
            event_id=e.event_id,
            provider=e.provider,
            amount=amount_float,
            currency=norm.get("currency") if isinstance(norm, dict) else None,
            status=norm.get("status") if isinstance(norm, dict) else None,
            signature_verified=e.signature_verified,
            processing_status=e.processing_status,
            received_at=e.received_at,
            processed_at=e.processed_at,
        ))
    return ProviderEventsResponse(case_id=case_id, items=items)


@router.post("/recommendations", response_model=RecommendationsResponse)
def batch_recommendations(
    body: RecommendationRequest,
    session: Session = Depends(get_session),
    model=Depends(get_model),
) -> RecommendationsResponse:
    """Batch candidate recommendations for queue rows - uses existing decision logic."""
    _require_model(model)
    policy = load_policy(session)

    # Fetch all cases with payments in one query
    rows = (
        session.query(RecoveryCase, Payment, Customer)
        .join(Payment, RecoveryCase.payment_id == Payment.payment_id)
        .join(Customer, RecoveryCase.customer_id == Customer.customer_id)
        .filter(RecoveryCase.case_id.in_(body.case_ids))
        .all()
    )

    items = []
    for case, payment, customer in rows:
        # Build observable row
        row = orm_case_to_pipeline_dict(case, payment, customer)

        # Generate candidates using existing logic
        candidates = generate_candidates(
            row, model, contacts_so_far=case.contacts, retry_count=payment.retry_count,
            max_retry_attempts=policy.max_retry_attempts,
        )
        best = choose_best(candidates)
        decisions = []
        for cand in candidates:
            verdict = check_policy(row, PolicyCandidate(action=cand.action), case.contacts, policy)
            decisions.append(PolicyDecision(action=cand.action, decision=verdict.decision, reason=verdict.reason))

        items.append(RecommendationItem(
            case_id=case.case_id,
            candidates=[CandidateOut(**c.__dict__) for c in candidates],
            policy_decisions=decisions,
            chosen_action=best.action,
            amount_at_risk=case.amount_at_risk,
            cause=case.cause,
            failure_severity=payment.failure_severity,
            recovery_probability=case.recovery_probability,
        ))

    # Return items in the same order as requested
    ordered_items = sorted(items, key=lambda x: body.case_ids.index(x.case_id))
    return RecommendationsResponse(items=ordered_items)
