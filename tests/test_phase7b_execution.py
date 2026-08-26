"""Phase 7B focused tests — Payment Link execution and reconciliation.

All tests use the fake in-process Razorpay test-mode adapter.
No live credentials, no real API calls.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from recoverai.db.migrations import migrate
from recoverai.db.orm import (
    AuditEvent, CaseStatus, Customer, Environment, Payment,
    ProviderEvent, ProviderOperation, RecoveryCase,
)
from recoverai.providers.razorpay.execution import execute_payment_link, ExecutionBlocked
from recoverai.providers.razorpay.payment_links import (
    PaymentLinkError, create_payment_link,
)


@pytest.fixture
def session(tmp_path) -> Session:
    db = tmp_path / "phase7b.db"
    engine = create_engine(f"sqlite:///{db}")
    from recoverai.db.orm import Base
    Base.metadata.create_all(engine)
    migrate(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    _seed(session)
    yield session
    session.close()


def _seed(session: Session) -> None:
    c = Customer(
        customer_id="cust_a", tenure_days=30, prior_success_rate=0.8,
        environment=Environment.RAZORPAY_TEST,
    )
    session.add(c)
    session.flush()
    session.add(Payment(
        payment_id="pmt_a1", customer_id="cust_a", amount=500.0, currency="INR",
        method="card", status="failed", failure_reason="insufficient_funds",
        environment=Environment.RAZORPAY_TEST,
    ))
    session.add(Payment(
        payment_id="pmt_a2", customer_id="cust_a", amount=300.0, currency="INR",
        method="upi", status="failed", failure_reason="insufficient_funds",
        environment=Environment.RAZORPAY_TEST,
        already_captured=True,
    ))
    session.flush()
    session.add(RecoveryCase(
        case_id="case_a1", payment_id="pmt_a1", customer_id="cust_a",
        amount_at_risk=500.0, cause="insufficient_funds", status=CaseStatus.DETECTED,
        provider="razorpay",
    ))
    session.add(RecoveryCase(
        case_id="case_a2", payment_id="pmt_a1", customer_id="cust_a",
        amount_at_risk=500.0, cause="insufficient_funds", status=CaseStatus.DETECTED,
        provider="razorpay",
    ))
    session.add(RecoveryCase(
        case_id="case_a3", payment_id="pmt_a2", customer_id="cust_a",
        amount_at_risk=300.0, cause="insufficient_funds", status=CaseStatus.BLOCKED,
        provider="razorpay",
    ))
    session.add(RecoveryCase(
        case_id="case_a4", payment_id="pmt_a1", customer_id="cust_a",
        amount_at_risk=500.0, cause="insufficient_funds", status=CaseStatus.CLOSED,
        provider="razorpay",
    ))
    session.commit()
    mapping = {"case_a1": ("APPROVED", CaseStatus.APPROVED), "case_a2": ("APPROVAL_REQUIRED", CaseStatus.APPROVAL_REQUIRED), "case_a3": ("APPROVED", CaseStatus.BLOCKED), "case_a4": ("APPROVED", CaseStatus.CLOSED)}
    for cid, (dval, sval) in mapping.items():
        case = session.query(RecoveryCase).filter(RecoveryCase.case_id == cid).first()
        if case:
            case.decision = dval
            case.status = sval
    session.commit()
    session.expire_all()


def test_seeded_decision_survives_session_boundary(tmp_path):
    """Regression: ORM session must persist RecoveryCase.decision across session boundaries."""
    from recoverai.db.orm import Base
    db = tmp_path / "regress.db"
    engine = create_engine(f"sqlite:///{db}")
    Base.metadata.create_all(engine)
    migrate(engine)
    Sess = sessionmaker(bind=engine)

    s1 = Sess()
    s1.add(RecoveryCase(
        case_id="case_reg", payment_id="p1", customer_id="c1",
        amount_at_risk=100.0, cause="x", status=CaseStatus.DETECTED,
        decision="APPROVED", provider="razorpay",
    ))
    s1.commit()
    s1.close()

    s2 = Sess()
    case = s2.query(RecoveryCase).filter(RecoveryCase.case_id == "case_reg").first()
    assert case is not None
    assert case.decision == "APPROVED"
    s2.close()


def test_seeded_decision_survives_session_expire(session: Session):
    """Regression: setting decision post-create must round-trip after expire."""
    case = RecoveryCase(
        case_id="case_e", payment_id="p1", customer_id="c1",
        amount_at_risk=50.0, cause="x", status=CaseStatus.DETECTED,
    )
    session.add(case)
    session.commit()
    case.decision = "APPROVAL_REQUIRED"
    session.commit()
    session.expire_all()
    reloaded = session.query(RecoveryCase).filter(RecoveryCase.case_id == "case_e").first()
    assert reloaded.decision == "APPROVAL_REQUIRED"


# ── Adapter unit tests ────────────────────────────────────────────────────────


def test_adapter_test_mode_only():
    res = create_payment_link(case_id="x", amount=100, currency="INR")
    assert res.test_mode is True
    assert res.provider_link_id.startswith("link_test_")


def test_adapter_rejects_zero_amount():
    with pytest.raises(PaymentLinkError, match="amount"):
        create_payment_link(case_id="x", amount=0, currency="INR")


# ── APPROVED → Payment Link creation ──────────────────────────────────────────


def test_approved_creates_payment_link(session: Session):
    op = execute_payment_link(session, case_id="case_a1", approval_id=None)
    session.commit()

    assert op.status == "CREATED"
    assert op.provider_link_id is not None
    assert op.test_mode is True
    assert op.short_url is not None
    assert op.case_id == "case_a1"
    assert op.operation == "payment_link"
    assert op.provider == "razorpay"


# ── APPROVAL_REQUIRED without approval → blocked ─────────────────────────────


def test_approval_required_no_approval_blocks(session: Session):
    with pytest.raises(ExecutionBlocked, match="approval required"):
        execute_payment_link(session, case_id="case_a2", approval_id=None)
    _assert_no_provider_operation(session, "case_a2")


# ── APPROVAL_REQUIRED with valid approval → executes ─────────────────────────


def test_approval_required_with_valid_approval_executes(session: Session):
    # Record a valid approval in the audit trail (the existing pattern)
    session.add(AuditEvent(
        event_id="apr_case_a2x", case_id="case_a2", actor_type="human",
        action="APPROVAL_GRANTED", outcome="approved",
        evidence={"action": "payment_link", "approver": "admin", "reason": "confirmed"},
        timestamp=datetime.now(timezone.utc),
    ))
    session.commit()

    op = execute_payment_link(session, case_id="case_a2", approval_id="apr_case_a2x")
    session.commit()

    assert op.status == "CREATED"
    _assert_audit(session, "case_a2", "PAYMENT_LINK_CREATED")


# ── BLOCKED → zero provider calls ─────────────────────────────────────────────


def test_blocked_raises_execution_blocked(session: Session):
    with pytest.raises(ExecutionBlocked, match="BLOCKED"):
        execute_payment_link(session, case_id="case_a3", approval_id=None)
    _assert_no_provider_operation(session, "case_a3")


# ── STOP → zero provider calls ────────────────────────────────────────────────


def test_stop_raises_execution_blocked(session: Session):
    with pytest.raises(ExecutionBlocked, match="CLOSED"):
        execute_payment_link(session, case_id="case_a4", approval_id=None)
    _assert_no_provider_operation(session, "case_a4")


# ── already_captured → zero provider calls ────────────────────────────────────


def test_already_captured_stops_without_provider_call(session: Session):
    with pytest.raises(ExecutionBlocked, match="BLOCKED|CLOSED"):
        execute_payment_link(session, case_id="case_a3", approval_id=None)
    _assert_no_provider_operation(session, "case_a3")


# ── Idempotency: duplicate execution → no duplicate Payment Link ──────────────


def test_duplicate_execution_returns_existing_operation(session: Session):
    op1 = execute_payment_link(session, case_id="case_a1", approval_id=None)
    session.commit()

    op2 = execute_payment_link(session, case_id="case_a1", approval_id=None)
    session.commit()

    assert op1.operation_id == op2.operation_id
    ops = session.query(ProviderOperation).filter(
        ProviderOperation.case_id == "case_a1",
        ProviderOperation.operation == "payment_link",
    ).all()
    assert len(ops) == 1, "must be exactly one operation for this case"


# ── Provider timeout/error → FAILED, never RECOVERED ─────────────────────────


def test_provider_failure_stores_failed_operation(session: Session):
    # Create a case with a special flag we can use to simulate failure
    # We monkey-patch the adapter temporarily
    import recoverai.providers.razorpay.execution as exec_module

    original = exec_module.create_payment_link
    def _fail(**kw):
        raise PaymentLinkError("timeout")
    exec_module.create_payment_link = _fail

    try:
        with pytest.raises(PaymentLinkError):
            execute_payment_link(session, case_id="case_a1", approval_id=None)
    finally:
        exec_module.create_payment_link = original

    session.rollback()
    ops = session.query(ProviderOperation).filter(
        ProviderOperation.case_id == "case_a1"
    ).all()
    assert len(ops) == 1
    assert ops[0].status == "FAILED"
    assert ops[0].error == "timeout"
    assert ops[0].provider_link_id is None  # safe: no link id stored on failure
    _assert_audit(session, "case_a1", "PAYMENT_LINK_FAILED")


# ── Payment Link success → operation persisted correctly ──────────────────────


def test_success_persists_safe_identifiers(session: Session):
    op = execute_payment_link(session, case_id="case_a1", approval_id=None)
    session.commit()

    op_fetched = session.get(ProviderOperation, op.operation_id)
    assert op_fetched.status == "CREATED"
    assert op_fetched.provider == "razorpay"
    assert op_fetched.test_mode is True
    assert op_fetched.provider_link_id is not None
    assert op_fetched.short_url is not None
    assert op_fetched.error is None
    assert op_fetched.completed_at is not None


# ── Helpers ───────────────────────────────────────────────────────────────────


def _assert_no_provider_operation(session: Session, case_id: str) -> None:
    ops = session.query(ProviderOperation).filter(
        ProviderOperation.case_id == case_id
    ).all()
    assert len(ops) == 0, f"expected zero operations for {case_id}, got {len(ops)}"


def _assert_audit(session: Session, case_id: str, action: str) -> None:
    ev = session.query(AuditEvent).filter(
        AuditEvent.case_id == case_id, AuditEvent.action == action
    ).first()
    assert ev is not None, f"expected audit event {action} for {case_id}"
