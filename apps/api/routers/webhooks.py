from __future__ import annotations
import hashlib
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from apps.api.deps import get_session
from recoverai.db.orm import AuditEvent, CaseStatus, Environment, Payment, ProviderEvent, RecoveryCase
from recoverai.providers.razorpay.mapper import find_matching_records
from recoverai.providers.razorpay.signatures import verify_signature
from recoverai.providers.razorpay.webhooks import SUPPORTED_EVENTS, normalize_event

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

SUCCESS_EVENTS = {"payment.captured", "order.paid", "payment_link.paid"}


def _audit(session: Session, case_id: str, action: str, evidence: dict, outcome: str | None = None) -> None:
    event_id = f"provider_{hashlib.sha256(f'{case_id}:{action}:{json.dumps(evidence, sort_keys=True)}'.encode()).hexdigest()[:24]}"
    if session.query(AuditEvent).filter(AuditEvent.event_id == event_id).first() is None:
        session.add(AuditEvent(
            event_id=event_id, case_id=case_id, actor_type="provider", action=action,
            evidence=evidence, outcome=outcome, timestamp=datetime.now(timezone.utc),
        ))


@router.post("/razorpay", status_code=200)
async def razorpay_webhook(request: Request, session: Session = Depends(get_session)) -> Response:
    raw_body = await request.body()
    signature = request.headers.get("x-razorpay-signature")
    event_id = request.headers.get("x-razorpay-event-id")
    secret = request.app.state.settings.razorpay_webhook_secret
    if not verify_signature(raw_body, signature, secret or ""):
        raise HTTPException(status_code=401, detail="invalid webhook signature")
    if not event_id:
        raise HTTPException(status_code=400, detail="missing x-razorpay-event-id")
    try:
        payload = json.loads(raw_body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="malformed webhook payload") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("event"), str):
        raise HTTPException(status_code=400, detail="webhook event is required")

    event_type = payload["event"]
    payload_hash = hashlib.sha256(raw_body).hexdigest()
    try:
        event = ProviderEvent(
            provider="razorpay", event_id=event_id, provider_event_id=event_id, event_type=event_type,
            payload_hash=payload_hash, normalized_payload={}, signature_verified=True,
            processing_status="VERIFIED",
        )
        session.add(event)
        session.flush()
    except IntegrityError:
        session.rollback()
        return Response(content=json.dumps({"status": "duplicate", "event_id": event_id}), media_type="application/json")

    normalized = normalize_event(event_id, event_type, payload)
    event.normalized_payload = {
        "event_type": normalized.event_type, "provider_payment_id": normalized.provider_payment_id,
        "provider_order_id": normalized.provider_order_id, "amount": normalized.amount,
        "currency": normalized.currency, "status": normalized.status,
    }
    if event_type not in SUPPORTED_EVENTS:
        event.processing_status = "IGNORED"
        event.processed_at = datetime.now(timezone.utc)
        session.commit()
        return Response(content=json.dumps({"status": "ignored", "event_id": event_id}), media_type="application/json")

    payment, case = find_matching_records(session, normalized)

    if event_type in SUCCESS_EVENTS:
        if payment is None and case is None:
            event.processing_status = "UNMATCHED"
            event.error = "no matching payment or order for success event"
            event.processed_at = datetime.now(timezone.utc)
            session.commit()
            return Response(content=json.dumps({"status": "unmatched", "event_id": event_id}), media_type="application/json")

        if payment is not None:
            payment.provider = "razorpay"
            payment.environment = Environment.RAZORPAY_TEST
            payment.provider_payment_id = normalized.provider_payment_id or payment.provider_payment_id
            payment.provider_order_id = normalized.provider_order_id or payment.provider_order_id
            payment.provider_status = normalized.status or "captured"
            payment.status = "captured"
            payment.already_captured = True
            payment.last_provider_event_id = event_id
        already_recovered = case is not None and (case.status == CaseStatus.RECOVERED or (case.recovered_amount or 0) > 0)
        if case is not None and not already_recovered and (normalized.amount is None or normalized.amount > 0):
            case.recovered_amount = float(normalized.amount)
            case.status = CaseStatus.RECOVERED
            case.provider_payment_id = normalized.provider_payment_id or case.provider_payment_id
            case.provider_order_id = normalized.provider_order_id or case.provider_order_id
            case.provider_status = normalized.status or "captured"
            case.provider = "razorpay"
            case.last_provider_event_id = event_id
            case.net_recovery = case.recovered_amount - (case.total_cost or 0) - (case.total_discount_cost or 0)
            _audit(session, case.case_id, "RECONCILED_FROM_WEBHOOK", {
                "provider_event_id": event_id,
                "provider_payment_id": normalized.provider_payment_id,
                "recovered_amount": case.recovered_amount,
                "event_type": event_type,
            }, outcome="reconciled")
        else:
            if case is not None:
                _audit(session, case.case_id, "DUPLICATE_SUCCESS_IGNORED", {
                    "provider_event_id": event_id,
                    "recovered_amount": case.recovered_amount,
                }, outcome="duplicate_ignored")
        event.processing_status = "PROCESSED"
        event.processed_at = datetime.now(timezone.utc)
        session.commit()
        return Response(content=json.dumps({
            "status": "reconciled" if (case is not None and not already_recovered) else "duplicate",
            "event_id": event_id,
            "case_id": case.case_id if case else None,
            "recovered_amount": case.recovered_amount if case is not None else 0,
        }), media_type="application/json")

    # Failure path
    if payment is None:
        event.processing_status = "UNMATCHED"
        event.error = "no matching payment or order"
        event.processed_at = datetime.now(timezone.utc)
        session.commit()
        return Response(content=json.dumps({"status": "unmatched", "event_id": event_id}), media_type="application/json")

    if case is None:
        case_id = normalized.metadata.get("recoverai_case_id") or f"case_{normalized.provider_payment_id or payment.payment_id}"
        case = RecoveryCase(
            case_id=case_id, payment_id=payment.payment_id, customer_id=payment.customer_id,
            amount_at_risk=float(normalized.amount if normalized.amount is not None else payment.amount),
            cause=normalized.failure_reason or "payment_failed", status=CaseStatus.DETECTED,
            provider="razorpay", provider_payment_id=normalized.provider_payment_id,
            provider_order_id=normalized.provider_order_id, provider_case_reference=case_id,
        )
        session.add(case)
        session.flush()
        _audit(session, case.case_id, "CASE_CREATED_FROM_PAYMENT_FAILURE", {
            "provider": "razorpay", "provider_event_id": event_id,
            "provider_payment_id": normalized.provider_payment_id,
        })
    payment.provider = "razorpay"
    payment.environment = Environment.RAZORPAY_TEST
    payment.provider_payment_id = normalized.provider_payment_id or payment.provider_payment_id
    payment.provider_order_id = normalized.provider_order_id or payment.provider_order_id
    payment.provider_status = normalized.status
    payment.status = "failed"
    payment.failure_reason = normalized.failure_reason or payment.failure_reason
    payment.last_provider_event_id = event_id
    event.processing_status = "PROCESSED"
    event.processed_at = datetime.now(timezone.utc)
    _audit(session, case.case_id, "PAYMENT_FAILED_RECEIVED", {
        "provider": "razorpay", "provider_event_id": event_id,
        "provider_payment_id": normalized.provider_payment_id,
    })
    session.commit()
    return Response(content=json.dumps({"status": "processed", "case_id": case.case_id, "event_id": event_id}), media_type="application/json")
