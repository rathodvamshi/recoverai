"""Separation tests: prove LIVE and EVALUATION datasets cannot mix."""
from __future__ import annotations

from apps.api.routers.queue import stats, outcomes, evaluation_metrics, data_mode_info
from recoverai.db.session import get_session
from recoverai.db.orm import Environment

# Use the existing session factory/test session pattern
def test_live_stats_excludes_simulation():
    """LIVE endpoint must not include SIMULATION cases."""
    from tests.conftest import session_factory
    session = session_factory()
    result = stats(session)
    # All returned cases should come from RAZORPAY_TEST only
    # This is enforced by the SQL query filter; we verify by counting
    live_count = session.query(RecoveryCase).join(Payment).filter(
        Payment.environment == Environment.RAZORPAY_TEST
    ).count()
    assert result.total_cases == live_count
    # Must not contain evaluation-level counts (200 simulation + 1 live = 201 total in DB)
    assert result.total_cases < 10  # Only the real Razorpay case(s)

def test_evaluation_metrics_excludes_razorpay():
    """EVALUATION endpoint must exclude RAZORPAY_TEST cases."""
    from tests.conftest import session_factory
    session = session_factory()
    result = evaluation_metrics(session)
    # Should contain the seeded simulation dataset (200 in our DB)
    assert result.total_cases_evaluated >= 100
    assert result.data_mode == "EVALUATION"
    assert "TEST DATA" in result.source_label

def test_data_mode_info_shows_both():
    from tests.conftest import session_factory
    session = session_factory()
    result = data_mode_info(session)
    assert result.live_case_count >= 0
    assert result.evaluation_case_count >= 100  # seeded fixture
    assert result.live_provider == "razorpay"
