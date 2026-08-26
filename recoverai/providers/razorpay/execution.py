"""Phase 7B execution: Payment Link creation only through provider adapter.

Enforces:
  - APPROVED / APPROVAL_REQUIRED (with valid approval) only
  - BLOCKED / STOP never touch provider
  - Re-checks already_captured before execution
  - Idempotency: at most one PENDING/CREATED ProviderOperation per (case_id, "payment_link")
  - Provider timeout/error => NOT recovered (status FAILED, no recovered_amount touch)
"""

from __future__ import annotations
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from recoverai.db.orm import (
    CaseStatus, Payment, ProviderEvent, ProviderOperation, RecoveryCase,
)
from recoverai.providers.razorpay.payment_links import (
    PaymentLinkError, PaymentLinkResult, create_payment_link,
)


class ExecutionBlocked(RuntimeError):
    pass


def _audit(session: Session, case_id: str, action: str, evidence: dict, outcome: str | None = None) -> None:
    from recoverai.db.orm import AuditEvent
    import hashlib, json
    event_id = f"exec_{hashlib.sha256(f'{case_id}:{action}:{json.dumps(evidence, sort_keys=True)}'.encode()).hexdigest()[:24]}"
    if session.query(AuditEvent).filter(AuditEvent.event_id == event_id).first() is None:
        session.add(AuditEvent(
            event_id=event_id, case_id=case_id, actor_type="system", action=action,
            evidence=evidence, outcome=outcome, timestamp=datetime.now(timezone.utc),
        ))


def execute_payment_link(session: Session, *, case_id: str, approval_id: str | None) -> ProviderOperation:
    """Idempotent Payment Link execution. Returns the operation row.

    Raises ExecutionBlocked for any policy/state violation.
    Raises PaymentLinkError for provider failures.
    """
    case: RecoveryCase | None = session.query(RecoveryCase).filter(RecoveryCase.case_id == case_id).first()
    if case is None:
        raise ExecutionBlocked("case not found")

    # 1) Final policy check
    if case.status in (CaseStatus.CLOSED, CaseStatus.BLOCKED):
        raise ExecutionBlocked(f"case status {case.status.value} cannot execute")
    decision = case.decision or ("APPROVED" if case.status == CaseStatus.APPROVED else ("APPROVAL_REQUIRED" if case.status == CaseStatus.APPROVAL_REQUIRED else None))
    if decision not in ("APPROVED", "APPROVAL_REQUIRED"):
        raise ExecutionBlocked(f"decision {decision} cannot execute")
    if decision == "APPROVAL_REQUIRED":
        if not approval_id:
            raise ExecutionBlocked("approval required")
        # Verify approval record exists for this case (recorded in audit trail)
        from recoverai.db.orm import AuditEvent
        appr = session.query(AuditEvent).filter(
            AuditEvent.case_id == case_id,
            AuditEvent.action == "APPROVAL_GRANTED",
            AuditEvent.outcome == "approved",
        ).first()
        if appr is None:
            raise ExecutionBlocked("valid approval not found")

    # 2) Re-check payment state immediately before execution
    payment: Payment | None = session.query(Payment).filter(Payment.payment_id == case.payment_id).first()
    if payment is None:
        raise ExecutionBlocked("payment not found")
    if payment.already_captured or payment.status == "captured":
        # Stop recovery; do NOT call provider
        case.status = CaseStatus.STOP
        _audit(session, case.case_id, "EXECUTION_SKIPPED_ALREADY_CAPTURED", {
            "payment_id": payment.payment_id, "payment_status": payment.status,
            "already_captured": payment.already_captured,
        }, outcome="stopped")
        session.commit()
        raise ExecutionBlocked("payment already captured")

    # 3) Idempotency: reject if a PENDING/CREATED operation already exists
    existing = session.query(ProviderOperation).filter(
        ProviderOperation.case_id == case_id,
        ProviderOperation.operation == "payment_link",
        ProviderOperation.status.in_(("PENDING", "CREATED")),
    ).first()
    if existing is not None:
        # Idempotent re-execution: return existing
        return existing

    # 4) Create PENDING operation row first (audit + dedupe)
    import hashlib
    op = ProviderOperation(
        operation_id=f"op_{hashlib.sha256(str(case_id).encode()).hexdigest()[:16]}_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        case_id=case_id, operation="payment_link", status="PENDING",
        provider="razorpay", environment="RAZORPAY_TEST",
    )
    session.add(op)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        existing = session.query(ProviderOperation).filter(
            ProviderOperation.case_id == case_id, ProviderOperation.operation == "payment_link"
        ).first()
        if existing is not None:
            return existing
        raise

    _audit(session, case_id, "PAYMENT_LINK_PENDING", {
        "operation_id": op.operation_id, "amount": case.amount_at_risk,
    }, outcome="pending")

    # 5) Call provider
    try:
        result: PaymentLinkResult = create_payment_link(
            case_id=case_id, amount=case.amount_at_risk, currency="INR",
        )
    except PaymentLinkError as exc:
        op.status = "FAILED"
        op.error = str(exc)[:200]
        op.completed_at = datetime.now(timezone.utc)
        _audit(session, case_id, "PAYMENT_LINK_FAILED", {
            "operation_id": op.operation_id, "error": op.error,
        }, outcome="failed")
        session.commit()
        raise

    # 6) Persist safe identifiers
    op.status = result.status
    op.provider_link_id = result.provider_link_id
    op.short_url = result.short_url
    op.test_mode = result.test_mode
    op.completed_at = datetime.now(timezone.utc)
    _audit(session, case_id, "PAYMENT_LINK_CREATED", {
        "operation_id": op.operation_id, "provider_link_id": op.provider_link_id,
        "short_url": op.short_url, "test_mode": op.test_mode,
    }, outcome="created")
    session.commit()
    return op
