"""Converter contract: observable-dict shape, NaN handling, affinity isolation."""
import numpy as np
import pandas as pd

from recoverai.db.converter import (
    OBSERVABLE_KEYS,
    add_dataset_row,
    orm_case_to_pipeline_dict,
    persist_audit_trail,
)
from recoverai.services.agent.audit import record


def _row(**overrides):
    base = dict(
        case_id="case_a1b2c3", customer_id="cust_000001", tenure_days=10,
        prior_success_rate=np.nan, prior_failure_rate=0.3, lifetime_value=1500.0,
        amount=900.5, method="upi", failure_reason="insufficient_funds",
        failure_severity="medium", retry_count=1, recent_contact_count=2,
        recent_complaints=0, cancelled=False, already_captured=False,
        true_affinity=0.77,
    )
    base.update(overrides)
    return pd.Series(base)


def test_row_persists_all_four_pieces(memory_db):
    _, factory = memory_db
    with factory() as session:
        add_dataset_row(session, _row())
        session.commit()

        from recoverai.db.orm import Customer, Payment, RecoveryCase, SimulationSecret
        assert session.query(RecoveryCase).count() == 1
        assert session.query(Customer).count() == 1

        secret = session.get(SimulationSecret, "case_a1b2c3")
        assert secret is not None and secret.true_affinity == 0.77

        payment = session.query(Payment).one()
        assert payment.payment_id == "pay_case_a1b2c3"
        assert payment.amount == 900.5
        assert payment.failure_reason == "insufficient_funds"


def test_pipeline_dict_has_exactly_observable_keys_and_no_affinity(memory_db):
    _, factory = memory_db
    with factory() as session:
        add_dataset_row(session, _row())
        session.commit()
        from recoverai.db.orm import Customer, Payment, RecoveryCase
        case = session.query(RecoveryCase).one()
        payment = session.query(Payment).one()
        customer = session.query(Customer).one()

    out = orm_case_to_pipeline_dict(case, payment, customer)

    assert set(out) == set(OBSERVABLE_KEYS)
    assert "true_affinity" not in out
    assert out["is_cold_start"] is True            # tenure 10 < 14, derived not stored
    assert out["prior_success_rate"] is None       # NaN -> NULL -> None
    assert out["amount"] == 900.5
    assert out["retry_count"] == 1
    assert out["cancelled"] is False


def test_warm_customer_is_not_cold_start(memory_db):
    _, factory = memory_db
    with factory() as session:
        add_dataset_row(session, _row(tenure_days=500))
        session.commit()
        from recoverai.db.orm import Customer, Payment, RecoveryCase
        out = orm_case_to_pipeline_dict(
            session.query(RecoveryCase).one(),
            session.query(Payment).one(),
            session.query(Customer).one(),
        )
    assert out["is_cold_start"] is False


def test_audit_trail_timestamps_become_utc_datetimes(memory_db):
    _, factory = memory_db
    trail = []
    record(trail, "case_a1b2c3", "system", "DETECTED", {"amount": 900.5})

    with factory() as session:
        written = persist_audit_trail(session, "case_a1b2c3", trail)
        from recoverai.db.orm import AuditEvent
        event = session.query(AuditEvent).one()

    assert written == 1
    assert event.timestamp.tzinfo is not None
    assert event.timestamp.year >= 2026          # epoch seconds -> sane wall clock
    assert event.action == "DETECTED"
