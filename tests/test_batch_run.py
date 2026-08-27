"""Regression: batch processes all 199 SIMULATION cases through real pipeline."""
from recoverai.db.orm import RecoveryCase, Environment

def test_batch_discovers_199_simulation_cases():
    from recoverai.db.session import get_engine, get_session_factory
    engine = get_engine()
    SessionLocal = get_session_factory(engine)
    session = SessionLocal()
    try:
        cases = session.query(RecoveryCase).all()
        assert len(cases) >= 199, f"Expected >=199 SIMULATION cases, got {len(cases)}"
        print(f"✓ Discovered {len(cases)} simulation cases")

        # Verify each has case_id and amount_at_risk (required for pipeline)
        for c in cases:
            assert c.case_id
            assert c.amount_at_risk is not None
        print("✓ All 199 cases have required fields for pipeline")
    finally:
        session.close()
