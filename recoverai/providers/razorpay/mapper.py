from __future__ import annotations
from sqlalchemy.orm import Session

from recoverai.db.orm import Payment, RecoveryCase
from recoverai.providers.base import NormalizedProviderEvent


def find_matching_records(session: Session, event: NormalizedProviderEvent):
    payment = None
    case = None
    if event.provider_payment_id:
        payment = session.query(Payment).filter(Payment.provider_payment_id == event.provider_payment_id).one_or_none()
    if payment is None and event.provider_order_id:
        payment = session.query(Payment).filter(Payment.provider_order_id == event.provider_order_id).one_or_none()
    if payment is None and event.metadata.get("recoverai_payment_id"):
        payment = session.query(Payment).filter(
            Payment.payment_id == event.metadata["recoverai_payment_id"]
        ).one_or_none()
    case_id = event.metadata.get("recoverai_case_id") or event.metadata.get("case_id")
    if case_id:
        case = session.query(RecoveryCase).filter(RecoveryCase.case_id == case_id).one_or_none()
        if case is not None and payment is None:
            payment = session.query(Payment).filter(Payment.payment_id == case.payment_id).one_or_none()
    if case is None and payment is not None:
        case = session.query(RecoveryCase).filter(RecoveryCase.payment_id == payment.payment_id).one_or_none()
    return payment, case