"""End-to-end persistence smoke: seed, join, audit round-trip, leakage guard."""
import json

import numpy as np
from sqlalchemy import inspect as sa_inspect

from recoverai.db.converter import (
    orm_case_to_pipeline_dict,
    persist_audit_trail,
    persist_dataframe,
    persist_policy_defaults,
)
from recoverai.db.orm import AuditEvent, Customer, Payment, RecoveryCase, SimulationSecret
from recoverai.db.session import get_session_factory, init_db
from recoverai.services.orchestrator.engine import run_case
from recoverai.services.orchestrator.executors.simulation_executor import SimulationExecutor
from recoverai.services.policy.policy_engine import Policy
from recoverai.services.simulation.dataset_generator import generate_dataset


def _seeded(tmp_path, n=25, seed=11):
    from recoverai.db.session import get_engine
    engine = get_engine(f"sqlite:///{(tmp_path / 'smoke.db').as_posix()}")
    init_db(engine)
    factory = get_session_factory(engine)

    df = generate_dataset(n, seed=seed)
    with factory() as session:
        persist_policy_defaults(session)
        persist_dataframe(session, df)
    return engine, factory


def test_seed_counts_and_join_consistency(tmp_path):
    engine, _factory = _seeded(tmp_path)
    with engine.connect() as conn:
        from sqlalchemy import text
        cases = conn.execute(text("SELECT COUNT(*) FROM recovery_cases")).scalar()
        payments = conn.execute(text("SELECT COUNT(*) FROM payments")).scalar()
        customers = conn.execute(text("SELECT COUNT(*) FROM customers")).scalar()
        secrets = conn.execute(text("SELECT COUNT(*) FROM simulation_secrets")).scalar()
        joined = conn.execute(text(
            "SELECT COUNT(*) FROM recovery_cases c "
            "JOIN payments p ON p.payment_id = c.payment_id "
            "JOIN customers cu ON cu.customer_id = c.customer_id "
            "WHERE p.amount = c.amount_at_risk")).scalar()

    assert (cases, payments, customers, secrets) == (25, 25, 25, 25)
    assert joined == 25


def test_true_affinity_stored_only_in_secrets_table(tmp_path):
    engine, _factory = _seeded(tmp_path)
    inspector = sa_inspect(engine)
    for table in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns(table)}
        if table == "simulation_secrets":
            assert "true_affinity" in cols
        else:
            assert "true_affinity" not in cols, f"leak: {table}.{cols}"


def test_serialized_cases_never_expose_affinity(tmp_path):
    _, factory = _seeded(tmp_path)
    with factory() as session:
        rows = (
            session.query(RecoveryCase, Payment, Customer)
            .join(Payment, RecoveryCase.payment_id == Payment.payment_id)
            .join(Customer, RecoveryCase.customer_id == Customer.customer_id)
            .all()
        )
        blob = json.dumps(
            [orm_case_to_pipeline_dict(c, p, cu) for c, p, cu in rows])
        assert "true_affinity" not in blob
        # and the hidden values really did make it into the secret table:
        assert session.query(SimulationSecret).filter(
            SimulationSecret.true_affinity > 0).count() > 0


def test_engine_result_and_audit_trail_persist_roundtrip(tmp_path):
    engine, factory = _seeded(tmp_path, n=8, seed=3)
    rng = np.random.default_rng(5)
    policy = Policy()

    with factory() as session:
        rows = (
            session.query(RecoveryCase, Payment, Customer)
            .join(Payment, RecoveryCase.payment_id == Payment.payment_id)
            .join(Customer, RecoveryCase.customer_id == Customer.customer_id)
            .all()
        )
        case, payment, customer = rows[0]
        pipeline_row = orm_case_to_pipeline_dict(case, payment, customer)

        def affinity_from_secrets(case_id: str) -> float:
            return session.get(SimulationSecret, case_id).true_affinity

        # sanitized row + secrets-backed lookup: the intended persistence-land flow
        executor = SimulationExecutor(rng, true_affinity_lookup=affinity_from_secrets)
        result = run_case(pipeline_row, "baseline_retry", None, policy, executor)
        written = persist_audit_trail(session, case.case_id, result["audit_trail"])

        assert "true_affinity" not in pipeline_row  # engine stayed blind
        assert written == len(result["audit_trail"])
        assert written >= 2  # at least DETECTED + one POLICY_CHECK
        events = session.query(AuditEvent).filter_by(case_id=case.case_id).all()
        assert events[0].action == "DETECTED"
        assert all(e.timestamp.tzinfo is not None for e in events)


def test_policy_singleton_seeded_from_defaults(memory_db):
    from recoverai.db.orm import Policy as PolicyRow
    from recoverai.services.policy.policy_engine import Policy

    _engine, factory = memory_db
    with factory() as session:
        persist_policy_defaults(session)
        persist_policy_defaults(session)  # idempotent
        row = session.get(PolicyRow, 1)

    src = Policy()
    assert row is not None
    assert row.auto_recovery_max_amount == src.auto_recovery_max_amount
    assert row.max_retry_attempts == src.max_retry_attempts
    assert row.max_customer_contacts == src.max_customer_contacts
    assert row.approval_threshold == src.approval_threshold
    assert row.high_risk_severities == list(src.high_risk_severities)
