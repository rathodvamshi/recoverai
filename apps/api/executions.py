"""
Execution boundary - the ONLY code path in the API that triggers recovery runs.

Everything about "how a run happens" is deliberately concentrated here so
future semantics (idempotency keys, duplicate-execution protection, async
workers, real-provider execution) change this module alone. Phase 5 keeps
the simple demo semantics: each call executes one fresh engine run against
current case state and persists it; `run_id` stamps the run's stored
candidates so later protection can group/reject per-run.

The decision logic itself lives entirely in recoverai.services - this module
only assembles inputs (observable row from ORM + secrets-fed executor) and
persists outputs.
"""
from __future__ import annotations
import uuid
from dataclasses import asdict

import numpy as np
from sqlalchemy.orm import Session

from recoverai.db.converter import orm_case_to_pipeline_dict, persist_audit_trail
from recoverai.db.orm import (
    CaseStatus,
    Customer,
    Payment,
    RecoveryCandidate,
    RecoveryCase,
    SimulationSecret,
)
from recoverai.services.orchestrator.engine import MAX_ATTEMPTS_PER_CASE, PolicyCandidate, run_case
from recoverai.services.orchestrator.executors.simulation_executor import SimulationExecutor
from recoverai.services.policy.compliance import annotate_result
from recoverai.services.policy.policy_engine import Policy, check_policy
from recoverai.services.recovery.optimizer import choose_best, generate_candidates


def build_observable_row(session: Session, case_id: str):
    """(case, payment, customer, observable_row) or raises LookupError."""
    triple = (
        session.query(RecoveryCase, Payment, Customer)
        .join(Payment, RecoveryCase.payment_id == Payment.payment_id)
        .join(Customer, RecoveryCase.customer_id == Customer.customer_id)
        .filter(RecoveryCase.case_id == case_id)
        .one_or_none()
    )
    if triple is None:
        raise LookupError(case_id)
    case, payment, customer = triple
    return case, payment, customer, orm_case_to_pipeline_dict(case, payment, customer)


def preview_candidates(session: Session, case_id: str, model, policy: Policy) -> dict:
    """Live economics for a case without executing anything."""
    case, payment, _customer, row = build_observable_row(session, case_id)
    candidates = generate_candidates(
        row, model, contacts_so_far=case.contacts, retry_count=payment.retry_count,
        max_retry_attempts=policy.max_retry_attempts,
    )
    best = choose_best(candidates)
    decisions = []
    for cand in candidates:
        verdict = check_policy(row, PolicyCandidate(action=cand.action), case.contacts, policy)
        decisions.append(dict(action=cand.action, decision=verdict.decision, reason=verdict.reason))
    return dict(
        case_id=case_id,
        candidates=[asdict(c) for c in candidates],
        policy_decisions=decisions,
        chosen_action=best.action,
    )


def execute_case(session: Session, case_id: str, model, policy: Policy,
                 rng_seed: int | None = None) -> dict:
    """Run the engine once against current state and persist everything."""
    case, payment, _customer, row = build_observable_row(session, case_id)

    rng = np.random.default_rng(rng_seed)
    executor = SimulationExecutor(
        rng, true_affinity_lookup=lambda cid: session.get(SimulationSecret, cid).true_affinity)

    # pre-run candidate snapshot: what the optimizer saw before attempt #1.
    # Per-attempt decisions live in the audit trail; these rows carry run_id
    # so future idempotency/protection can reason about whole runs.
    run_id = uuid.uuid4().hex[:12]
    snapshot = generate_candidates(
        row, model, contacts_so_far=case.contacts, retry_count=payment.retry_count,
        max_retry_attempts=policy.max_retry_attempts)
    best = choose_best(snapshot)
    for cand in snapshot:
        session.add(RecoveryCandidate(
            case_id=case_id, action=cand.action, probability=cand.probability,
            cost=cand.cost, discount_cost=cand.discount_cost, friction_cost=cand.friction_cost,
            expected_net_recovery=cand.expected_net_recovery, rationale=cand.rationale,
            chosen=(cand.action == best.action), run_id=run_id))

    result = run_case(row, "ai_optimizer", model, policy, executor,
                      max_attempts=MAX_ATTEMPTS_PER_CASE)
    result = annotate_result(result, row, policy)

    # persist aggregates onto the case row
    try:
        case.status = CaseStatus[result["status"]]
    except KeyError:
        case.status = CaseStatus.FAILED
    case.recovered_amount = result["recovered_amount"]
    case.total_cost = result["cost"]
    case.total_discount_cost = result["discount"]
    case.net_recovery = result["net_recovery"]
    case.attempts = result["attempts"]
    case.contacts = result["contacts"]
    case.approvals_required = result["approvals_required"]
    case.policy_violations = bool(result["policy_violation"])
    case.chosen_action = best.action
    case.recovery_probability = best.probability
    session.commit()

    persist_audit_trail(session, case_id, result["audit_trail"])

    payload = {k: v for k, v in result.items() if k not in ("audit_trail", "policy_violations_detail")}
    payload["run_id"] = run_id
    payload["audit_trail"] = result["audit_trail"]
    return payload
