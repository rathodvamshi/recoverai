"""
Bridge between the pandas-row world of the pipeline and the relational world.

Contract enforced here (tests pin it):
* `orm_case_to_pipeline_dict` emits EXACTLY the OBSERVABLE_KEYS the decision
  pipeline consumes - derived `is_cold_start`, NaN/NULL-safe values, and
  NEVER `true_affinity` (that lives only in simulation_secrets).
* audit trails written to DB convert audit.record's epoch floats into UTC
  datetimes at this boundary; services.agent.audit stays untouched so lab
  behavior is byte-identical.
"""
from __future__ import annotations
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy.orm import Session

from recoverai.db.orm import (
    AuditEvent,
    CaseStatus,
    Customer,
    Payment,
    RecoveryCase,
    SimulationSecret,
)
from recoverai.services.policy.policy_engine import Policy

# The observable feature/context keys a case row exposes to model+policy code.
OBSERVABLE_KEYS = (
    "case_id", "customer_id", "tenure_days", "is_cold_start",
    "prior_success_rate", "prior_failure_rate", "lifetime_value",
    "amount", "method", "failure_reason", "failure_severity",
    "retry_count", "recent_contact_count", "recent_complaints",
    "cancelled", "already_captured",
)


def _scalar(value):
    """NaN/numpy scalars -> None / plain python floats-ints."""
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (bool, int, str)):
        return value
    if hasattr(value, "item"):
        return value.item()
    return value


def add_dataset_row(session: Session, row) -> RecoveryCase:
    """Persist one generate_dataset row as customer+payment+case+secret."""
    case_id = str(row["case_id"])
    customer_id = str(row["customer_id"])
    amount = float(row["amount"])

    customer = Customer(
        customer_id=customer_id,
        lifetime_value=_scalar(row.get("lifetime_value")),
        tenure_days=int(row["tenure_days"]),
        prior_success_rate=_scalar(row.get("prior_success_rate")),
        prior_failure_rate=_scalar(row.get("prior_failure_rate")),
        recent_contact_count=int(row.get("recent_contact_count") or 0),
        recent_complaints=int(row.get("recent_complaints") or 0),
        cancelled=bool(row.get("cancelled")),
    )
    payment = Payment(
        payment_id=row.get("payment_id") or f"pay_{case_id}",
        customer_id=customer_id,
        amount=amount,
        currency="INR",
        method=str(row.get("method")),
        status="failed",
        failure_reason=str(row["failure_reason"]),
        failure_severity=str(row["failure_severity"]),
        retry_count=int(row.get("retry_count") or 0),
        already_captured=bool(row.get("already_captured")),
    )
    case = RecoveryCase(
        case_id=case_id,
        payment_id=payment.payment_id,
        customer_id=customer_id,
        amount_at_risk=amount,
        cause=str(row["failure_reason"]),
        status=CaseStatus.DETECTED,
    )
    secret = SimulationSecret(
        case_id=case_id,
        true_affinity=float(_scalar(row.get("true_affinity")) or 0.0),
    )
    session.add_all([customer, payment, case, secret])
    return case


def persist_dataframe(session: Session, df: pd.DataFrame) -> int:
    for _, row in df.iterrows():
        add_dataset_row(session, row)
    session.commit()
    return len(df)


def orm_case_to_pipeline_dict(case: RecoveryCase, payment: Payment, customer: Customer) -> dict:
    """The exact observable shape the pipeline consumes - no hidden fields."""
    return {
        "case_id": case.case_id,
        "customer_id": customer.customer_id,
        "tenure_days": int(customer.tenure_days),
        "is_cold_start": bool(customer.tenure_days < 14),
        "prior_success_rate": _scalar(customer.prior_success_rate),
        "prior_failure_rate": _scalar(customer.prior_failure_rate),
        "lifetime_value": _scalar(customer.lifetime_value),
        "amount": float(payment.amount),
        "method": payment.method,
        "failure_reason": payment.failure_reason,
        "failure_severity": payment.failure_severity,
        "retry_count": int(payment.retry_count),
        "recent_contact_count": int(customer.recent_contact_count),
        "recent_complaints": int(customer.recent_complaints),
        "cancelled": bool(customer.cancelled),
        "already_captured": bool(payment.already_captured),
    }


def persist_audit_trail(session: Session, case_id: str, trail: list[dict]) -> int:
    """Write engine audit events; epoch timestamps become UTC datetimes."""
    for event in trail:
        session.add(AuditEvent(
            event_id=str(event["event_id"]),
            case_id=case_id,
            actor_type=str(event["actor_type"]),
            action=str(event["action"]),
            evidence=dict(event.get("evidence") or {}),
            policy_result=event.get("policy_result"),
            outcome=event.get("outcome"),
            timestamp=datetime.fromtimestamp(float(event["timestamp"]), tz=timezone.utc),
        ))
    session.commit()
    return len(trail)


def persist_policy_defaults(session: Session, policy: Policy | None = None) -> None:
    """Get-or-create the singleton policies row from dataclass defaults."""
    from recoverai.db.orm import Policy as PolicyRow

    existing = session.get(PolicyRow, 1)
    if existing is not None:
        return
    src = policy or Policy()
    session.add(PolicyRow(
        id=1,
        active=True,
        auto_recovery_max_amount=src.auto_recovery_max_amount,
        max_retry_attempts=src.max_retry_attempts,
        max_customer_contacts=src.max_customer_contacts,
        approval_threshold=src.approval_threshold,
        high_risk_severities=list(src.high_risk_severities),
        min_cooldown_hours=src.min_cooldown_hours,
    ))
    session.commit()
