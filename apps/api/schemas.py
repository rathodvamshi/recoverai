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
    data_mode: str = "LIVE"  # "LIVE" or "EVALUATION"
    source_label: str = "LIVE — RAZORPAY"  # for UI display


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
    updated_at: datetime | None = None
    decision: str | None = None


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
    data_mode: str = "LIVE"
    source_label: str = "LIVE — RAZORPAY"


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


class EvaluationBreakdown(BaseModel):
    """Model evaluation metrics computed from fixture/test dataset with ground truth.
    
    ground-truth labels (true_affinity) exist only in simulation_secrets and are
    NOT exposed to the model or policy engine at runtime. This lets us compute
    honest precision/recall/false-positive numbers against the hidden ground truth.
    """
    total_cases_evaluated: int
    cases_with_affinity_above_threshold: int  # cases where recovery was theoretically possible
    recovery_opportunities_identified: int  # cases RecoverAI flagged for intervention
    correct_recovery_decisions: int | None  # only if ground-truth labels exist (optional)
    precision: float | None  # only if ground truth labels exist
    recall: float | None
    false_positive_rate: float | None
    false_negative_rate: float | None
    recovery_rate: float  # observed recovery rate in evaluation dataset
    expected_recovery: float  # expected based on economics
    potential_recovery: float  # maximum theoretically possible
    by_intervention_type: dict[str, dict[str, float]]  # intervention -> {count, recovery_rate, amount}
    by_failure_reason: dict[str, dict[str, float]]
    by_severity: dict[str, dict[str, float]]
    data_mode: str = "EVALUATION"
    source_label: str = "MODEL EVALUATION — TEST DATA"
    dataset_version: str = "simulation fixture"
    note: str = "Evaluation/fixture data — not real financial transactions"


class ProviderEventsResponse(BaseModel):
    case_id: str
    items: list[ProviderEventOut]
    data_mode: str = "LIVE"
    source_label: str = "LIVE — RAZORPAY"


class QueueOutcomesResponse(BaseModel):
    by_action: list[OutcomeByAction]
    by_cause: list[OutcomeByCause]
    overall_recovery_rate: float
    overall_net_recovery: float
    data_mode: str = "LIVE"
    source_label: str = "LIVE — RAZORPAY"


class DataModeInfo(BaseModel):
    """Snapshot of what data modes are available."""
    live_case_count: int
    evaluation_case_count: int
    live_provider: str | None
    evaluation_dataset_version: str | None
