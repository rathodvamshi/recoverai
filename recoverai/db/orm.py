"""
RecoverAI relational schema (PRD section 12) - SQLAlchemy 2.0 typed declarative.

Replaces the original plain-dataclass scaffolding that nothing imported.
Design rules this module enforces:

* `simulation_secrets.true_affinity` is the ONLY home of the hidden ground
  truth. It is never stored on recovery_cases/features_json and never
  serialized by db.converter.
* audit_events.timestamp is a real datetime (UTC); the epoch floats produced
  by services.agent.audit are converted at the persistence boundary only -
  audit.record itself stays untouched so lab behavior is unchanged.
* policies is a singleton row (id=1) seeded from Policy() defaults, ready
  for a future Policy Center to update in place.
"""
from __future__ import annotations
import enum
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Enum as SAEnum, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


class Base(DeclarativeBase):
    pass


class UTCDateTime(TypeDecorator):
    """SQLite drops tzinfo on the way out; normalize reads back to UTC."""

    impl = DateTime
    cache_ok = True

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class Environment(str, enum.Enum):
    SIMULATION = "SIMULATION"
    RAZORPAY_TEST = "RAZORPAY_TEST"


class CaseStatus(str, enum.Enum):
    DETECTED = "DETECTED"
    ANALYZING = "ANALYZING"
    RECOMMENDED = "RECOMMENDED"
    POLICY_CHECK = "POLICY_CHECK"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    APPROVED = "APPROVED"
    BLOCKED = "BLOCKED"
    EXECUTING = "EXECUTING"
    WAITING_FOR_OUTCOME = "WAITING_FOR_OUTCOME"
    RECOVERED = "RECOVERED"
    FAILED = "FAILED"
    NEXT_ACTION_EVALUATION = "NEXT_ACTION_EVALUATION"
    STOPPED = "STOPPED"
    ESCALATED = "ESCALATED"
    CLOSED = "CLOSED"


class ActionType(str, enum.Enum):
    RETRY = "retry"
    PAYMENT_LINK = "payment_link"
    REMINDER = "reminder"
    HUMAN_ESCALATION = "human_escalation"
    STOP = "stop"


def _enum(enum_cls):
    # native_enum=False -> plain VARCHAR + CHECK; portable across SQLite/Postgres
    return SAEnum(enum_cls, native_enum=False, length=32)


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    lifetime_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    tenure_days: Mapped[int]
    prior_success_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    prior_failure_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    recent_contact_count: Mapped[int] = mapped_column(default=0)
    recent_complaints: Mapped[int] = mapped_column(default=0)
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    fatigue_score: Mapped[float] = mapped_column(Float, default=0.0)
    environment: Mapped[Environment] = mapped_column(_enum(Environment), default=Environment.SIMULATION)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), server_default=func.now())


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    provider_payment_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    provider_order_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    provider_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    provider_created_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    last_provider_event_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.customer_id"), index=True)
    amount: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(8), default="INR")
    method: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32))
    failure_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    failure_severity: Mapped[str | None] = mapped_column(String(16), nullable=True)
    retry_count: Mapped[int] = mapped_column(default=0)
    subscription_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    checkout_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    already_captured: Mapped[bool] = mapped_column(Boolean, default=False)
    environment: Mapped[Environment] = mapped_column(_enum(Environment), default=Environment.SIMULATION)
    raw_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now(), nullable=True)


class RecoveryCase(Base):
    __tablename__ = "recovery_cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    provider_payment_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    provider_order_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    provider_case_reference: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    payment_id: Mapped[str] = mapped_column(ForeignKey("payments.payment_id"), index=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.customer_id"), index=True)
    amount_at_risk: Mapped[float] = mapped_column(Float)
    cause: Mapped[str] = mapped_column(String(64))
    status: Mapped[CaseStatus] = mapped_column(_enum(CaseStatus), default=CaseStatus.DETECTED)
    priority: Mapped[float] = mapped_column(Float, default=0.0)
    recovery_probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    chosen_action: Mapped[str | None] = mapped_column(String(32), nullable=True)
    attempts: Mapped[int] = mapped_column(default=0)
    contacts: Mapped[int] = mapped_column(default=0)
    recovered_amount: Mapped[float] = mapped_column(Float, default=0.0)
    total_cost: Mapped[float] = mapped_column(Float, default=0.0)
    total_discount_cost: Mapped[float] = mapped_column(Float, default=0.0)
    net_recovery: Mapped[float] = mapped_column(Float, default=0.0)
    strategy_name: Mapped[str] = mapped_column(String(32), default="ai_optimizer")
    exceptions: Mapped[list] = mapped_column(JSON, default=list)
    approvals_required: Mapped[int] = mapped_column(default=0)
    policy_violations: Mapped[bool] = mapped_column(Boolean, default=False)
    decision: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    features_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now(), nullable=True)


class RecoveryCandidate(Base):
    __tablename__ = "recovery_candidates"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("recovery_cases.case_id"), index=True)
    action: Mapped[str] = mapped_column(String(32))
    probability: Mapped[float] = mapped_column(Float)
    cost: Mapped[float] = mapped_column(Float)
    discount_cost: Mapped[float] = mapped_column(Float)
    friction_cost: Mapped[float] = mapped_column(Float)
    expected_net_recovery: Mapped[float] = mapped_column(Float)
    rationale: Mapped[str] = mapped_column(Text)
    chosen: Mapped[bool] = mapped_column(Boolean, default=False)
    run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), server_default=func.now())


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("recovery_cases.case_id"), index=True)
    actor_type: Mapped[str] = mapped_column(String(16))  # system | ai | policy | human
    action: Mapped[str] = mapped_column(String(128))
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    policy_result: Mapped[str | None] = mapped_column(Text, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)


class Policy(Base):
    """Singleton row (id=1): the Control Brain configuration, Policy-Center-ready."""

    __tablename__ = "policies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    auto_recovery_max_amount: Mapped[float] = mapped_column(Float, default=5000.0)
    max_retry_attempts: Mapped[int] = mapped_column(default=2)
    max_customer_contacts: Mapped[int] = mapped_column(default=2)
    approval_threshold: Mapped[float] = mapped_column(Float, default=5000.0)
    high_risk_severities: Mapped[list] = mapped_column(JSON, default=lambda: ["high"])
    min_cooldown_hours: Mapped[float] = mapped_column(Float, default=6.0)
    updated_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), server_default=func.now(), onupdate=func.now(), nullable=True)


class ProviderEvent(Base):
    """Webhook/provider event log - the dedupe layer duplicate webhooks hit."""

    __tablename__ = "provider_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(32), default="simulation", index=True)
    # Kept nullable for databases created by the Phase 4-6 schema.
    event_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    provider_event_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    event_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    normalized_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    signature_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    processing_status: Mapped[str] = mapped_column(String(32), default="RECEIVED")
    received_at: Mapped[datetime] = mapped_column(UTCDateTime(), server_default=func.now())
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProviderOperation(Base):
    __tablename__ = "provider_operations"
    operation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), index=True)
    operation: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32))
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    provider_link_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    short_url: Mapped[str | None] = mapped_column(String(256), nullable=True)
    environment: Mapped[str | None] = mapped_column(String(32), nullable=True)
    test_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class SimulationSecret(Base):
    """The ONLY place true_affinity may live. Read exclusively by the
    simulation executor feeding world.simulate_action; never serialized."""

    __tablename__ = "simulation_secrets"

    case_id: Mapped[str] = mapped_column(
        ForeignKey("recovery_cases.case_id"), primary_key=True)
    true_affinity: Mapped[float] = mapped_column(Float)
