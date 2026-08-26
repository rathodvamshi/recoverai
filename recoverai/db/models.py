"""
RecoverAI data model (PRD section 12).

These are plain dataclasses rather than an ORM so the whole pipeline can run
standalone for the Recovery Lab / batch evaluation. Swapping in SQLAlchemy +
Postgres later is a drop-in replacement — nothing above this layer should care.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional, Any


class Environment(str, Enum):
    SIMULATION = "SIMULATION"
    RAZORPAY_TEST = "RAZORPAY_TEST"


class CaseStatus(str, Enum):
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


class ActionType(str, Enum):
    RETRY = "retry"
    PAYMENT_LINK = "payment_link"
    REMINDER = "reminder"
    HUMAN_ESCALATION = "human_escalation"
    STOP = "stop"


@dataclass
class Customer:
    customer_id: str
    lifetime_value: float
    tenure_days: int
    prior_success_rate: float
    prior_failure_rate: float
    recent_contact_count: int = 0
    recent_complaints: int = 0
    cancelled: bool = False
    fatigue_score: float = 0.0


@dataclass
class Payment:
    payment_id: str
    customer_id: str
    amount: float
    currency: str
    method: str
    status: str
    failure_reason: Optional[str]
    failure_severity: Optional[str]
    retry_count: int = 0
    subscription_state: Optional[str] = None
    checkout_state: Optional[str] = None
    environment: Environment = Environment.SIMULATION
    already_captured: bool = False  # used for stale-state / race tests


@dataclass
class RecoveryCandidate:
    action: ActionType
    timing_hours_from_now: float
    probability: float
    cost: float
    discount_cost: float
    friction_cost: float
    expected_net_recovery: float
    rationale: str


@dataclass
class AuditEvent:
    event_id: str
    case_id: str
    actor_type: str  # "system" | "ai" | "policy" | "human"
    action: str
    evidence: dict[str, Any]
    policy_result: Optional[str]
    timestamp: datetime
    outcome: Optional[str] = None


@dataclass
class RecoveryCase:
    case_id: str
    payment: Payment
    customer: Customer
    amount_at_risk: float
    cause: str
    status: CaseStatus = CaseStatus.DETECTED
    priority: float = 0.0
    recovery_probability: Optional[float] = None
    candidates: list[RecoveryCandidate] = field(default_factory=list)
    chosen_action: Optional[ActionType] = None
    attempts: int = 0
    contacts: int = 0
    recovered_amount: float = 0.0
    total_cost: float = 0.0
    audit_trail: list[AuditEvent] = field(default_factory=list)
    strategy_name: str = "ai_optimizer"
    exception: Optional[str] = None
