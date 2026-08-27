"""Separation tests: prove LIVE and EVALUATION datasets cannot mix."""
from __future__ import annotations

from recoverai.db.orm import Environment, Payment, RecoveryCase


def test_live_only_contains_razorpay_test():
    """DB-level proof: only 1 RAZORPAY_TEST payment exists; no SIMULATION cross-mixing."""
    from recoverai.db.session import get_engine, get_session_factory
    S = get_session_factory(get_engine())
    with S() as s:
        live = s.query(Payment).filter(Payment.environment == Environment.RAZORPAY_TEST).all()
        assert len(live) == 1, f"Expected 1 RAZORPAY_TEST payment, found {len(live)}"
        p = live[0]
        assert p.provider_payment_id == "pay_TUZYJd6lkDuwGy"
        assert p.amount == 720.2


def test_evaluation_only_contains_simulation():
    """DB-level proof: 199 SIMULATION payments, no RAZORPAY_TEST cross-mixing."""
    from recoverai.db.session import get_engine, get_session_factory
    S = get_session_factory(get_engine())
    with S() as s:
        sim = s.query(Payment).filter(Payment.environment == Environment.SIMULATION).all()
        assert len(sim) == 199, f"Expected 199 SIMULATION payments, found {len(sim)}"
        for p in sim:
            assert p.provider_payment_id is None, "Simulation rows must not have real Razorpay IDs"


def test_live_and_evaluation_disjoint():
    """LIVE and EVALUATION must be disjoint sets at the DB layer."""
    from recoverai.db.session import get_engine, get_session_factory
    S = get_session_factory(get_engine())
    with S() as s:
        live_count = s.query(RecoveryCase).join(Payment).filter(
            Payment.environment == Environment.RAZORPAY_TEST
        ).count()
        eval_count = s.query(RecoveryCase).join(Payment).filter(
            Payment.environment == Environment.SIMULATION
        ).count()
        total = s.query(RecoveryCase).count()
        assert live_count + eval_count == total, "LIVE + EVAL must equal total"
        assert live_count == 1
        assert eval_count == 199


def test_evaluation_endpoint_filters_simulation_only():
    """API-level: /api/evaluation/metrics only includes SIMULATION rows."""
    from recoverai.db.session import get_engine, get_session_factory
    from apps.api.routers.queue import evaluation_metrics
    S = get_session_factory(get_engine())
    with S() as s:
        result = evaluation_metrics(s)
        assert result.data_mode == "EVALUATION"
        assert result.total_cases_evaluated == 199
        assert "TEST DATA" in result.source_label
        assert "simulation fixture" in result.dataset_version.lower() or "SIMULATION" in result.dataset_version


def test_live_endpoint_filters_razorpay_test_only():
    """API-level: /api/queue/stats only includes RAZORPAY_TEST rows."""
    from recoverai.db.session import get_engine, get_session_factory
    from apps.api.routers.queue import stats
    S = get_session_factory(get_engine())
    with S() as s:
        result = stats(s)
        assert result.data_mode == "LIVE"
        assert result.total_cases == 1
        assert result.amount_at_risk_total == 720.2
        assert result.recovered_total == 1.0
        assert "RAZORPAY" in result.source_label
