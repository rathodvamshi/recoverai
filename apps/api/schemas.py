"""Pydantic v2 response/request contracts.

Shapes intentionally mirror the dicts the decision layer already produces
(engine result dict, Candidate dataclass, audit event dict) so the API is a
thin translator - never a second implementation of the logic.
"""
from __future__ import annotations
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class HealthOut(BaseModel):
    status: str
    model_loaded: bool
    database: str


class ReasonCount(BaseModel):
    reason: str
    count: int


class QueueStats(BaseModel):
    total_cases: int
    by_status: dict[str, int]
    amount_at_risk_total: float
    recovered_total: float
    net_recovery_total: float
    avg_recovery_probability: float | None
    top_reasons: list[ReasonCount]


class CustomerOut(BaseModel):
    customer_id: str
    tenure_days: int
    is_cold_start: bool
    prior_success_rate: float | None
    prior_failure_rate: float | None
    lifetime_value: float | None
    recent_contact_count: int
    recent_complaints: int
    cancelled: bool


class PaymentOut(BaseModel):
    payment_id: str
    amount: float
    currency: str
    method: str
    status: str
    failure_reason: str | None
    failure_severity: str | None
    retry_count: int
    already_captured: bool


class CaseSummary(BaseModel):
    case_id: str
    status: str
    cause: str
    failure_severity: str | None
    amount_at_risk: float
    recovery_probability: float | None
    recovered_amount: float
    net_recovery: float
    attempts: int
    contacts: int
    strategy_name: str
    provider: str | None = None
    provider_payment_id: str | None = None
    provider_order_id: str | None = None
    provider_case_reference: str | None = None
    provider_payment_link_id: str | None = None


class AuditEventOut(BaseModel):
    event_id: str
    actor_type: str
    action: str
    evidence: dict[str, Any]
    policy_result: str | None
    outcome: str | None
    timestamp: datetime


class CaseDetail(CaseSummary):
    customer: CustomerOut
    payment: PaymentOut
    audit_trail: list[AuditEventOut]


class ProviderEventOut(BaseModel):
    provider_event_id: str
    event_type: str | None
    event_id: str | None
    provider: str | None
    amount: float | None
    currency: str | None
    status: str | None
    signature_verified: bool
    processing_status: str
    received_at: datetime
    processed_at: datetime | None


class CasesResponse(BaseModel):
    items: list[CaseSummary]
    total: int


class CandidateOut(BaseModel):
    action: str
    probability: float
    cost: float
    discount_cost: float
    friction_cost: float
    expected_net_recovery: float
    rationale: str


class PolicyDecision(BaseModel):
    action: str
    decision: str  # APPROVED | APPROVAL_REQUIRED | BLOCKED
    reason: str


class CandidatesResponse(BaseModel):
    case_id: str
    candidates: list[CandidateOut]
    policy_decisions: list[PolicyDecision]
    chosen_action: str


class ExecuteRequest(BaseModel):
    rng_seed: int | None = Field(default=None, description="set for a reproducible demo run")


class ExecuteOut(BaseModel):
    run_id: str
    case_id: str
    status: str
    recovered_amount: float
    cost: float
    discount: float
    net_recovery: float
    attempts: int
    contacts: int
    exceptions: list[str]
    approvals_required: int
    policy_violation: bool
    audit_trail: list[AuditEventOut]


class PolicyIn(BaseModel):
    active: bool = True
    auto_recovery_max_amount: float = Field(ge=0)
    max_retry_attempts: int = Field(ge=0, le=10)
    max_customer_contacts: int = Field(ge=0, le=10)
    approval_threshold: float = Field(ge=0)
    high_risk_severities: list[str] = Field(min_length=1)
    min_cooldown_hours: float = Field(ge=0)


class PolicyOut(PolicyIn):
    updated_at: datetime | None = None


class SeedRequest(BaseModel):
    n: int = Field(default=200, ge=1, le=5000)
    seed: int = 7


class SeedOut(BaseModel):
    seeded: int
    message: str


class RecommendationRequest(BaseModel):
    case_ids: list[str] = Field(min_length=1, max_length=200)


class RecommendationItem(BaseModel):
    case_id: str
    candidates: list[CandidateOut]
    policy_decisions: list[PolicyDecision]
    chosen_action: str
    amount_at_risk: float
    cause: str
    failure_severity: str | None
    recovery_probability: float | None


class RecommendationsResponse(BaseModel):
    items: list[RecommendationItem]


class OutcomeByAction(BaseModel):
    action: str
    total_cases: int
    recovered_cases: int
    recovery_rate: float
    total_recovered: float
    total_net_recovery: float
    avg_recovered_per_case: float


class OutcomeByCause(BaseModel):
    cause: str
    total_cases: int
    recovered_cases: int
    recovery_rate: float
    total_recovered: float
    total_net_recovery: float
    top_action: str | None


class ProviderEventsResponse(BaseModel):
    case_id: str
    items: list[ProviderEventOut]


class QueueOutcomesResponse(BaseModel):
    by_action: list[OutcomeByAction]
    by_cause: list[OutcomeByCause]
    overall_recovery_rate: float
    overall_net_recovery: float
