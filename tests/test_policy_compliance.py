"""Tests for the independent compliance replay (policy_violations detector)."""
import pandas as pd

from recoverai.services.policy.compliance import annotate_result, violations_for_trail
from recoverai.services.policy.policy_engine import Policy


def _row(**overrides):
    base = dict(
        case_id="case_x", amount=1000.0, failure_reason="insufficient_funds",
        failure_severity="medium", retry_count=0, cancelled=False, already_captured=False,
    )
    base.update(overrides)
    return pd.Series(base)


def _event(name):
    return {"action": name}


def test_clean_trail_has_no_violations():
    trail = [
        _event("DETECTED"),
        _event("POLICY_CHECK:payment_link"),
        _event("ACTION_EXECUTED:payment_link"),
        _event("CASE_CLOSED"),
    ]
    assert violations_for_trail(_row(), trail, Policy()) == []


def test_contact_cap_overrun_is_detected():
    # three executed contact actions against a cap of 2 -> the third is a violation
    policy = Policy(max_customer_contacts=2)
    trail = [
        _event("ACTION_EXECUTED:reminder"),
        _event("ACTION_EXECUTED:payment_link"),
        _event("ACTION_EXECUTED:human_escalation"),
    ]
    found = violations_for_trail(_row(), trail, policy)
    assert len(found) == 1
    assert found[0]["action"] == "human_escalation"
    assert found[0]["at_contact_count"] == 2
    assert "contact cap" in found[0]["reason"]


def test_executing_on_already_captured_payment_is_detected():
    trail = [_event("POLICY_CHECK:retry"), _event("ACTION_EXECUTED:retry")]
    found = violations_for_trail(_row(already_captured=True), trail, Policy())
    assert len(found) == 1
    assert "already captured" in found[0]["reason"]


def test_annotate_result_sets_flag_and_detail():
    result = dict(audit_trail=[_event("ACTION_EXECUTED:retry"), _event("ACTION_EXECUTED:retry")],
                  policy_violation=False)
    annotated = annotate_result(result, _row(cancelled=True), Policy())
    assert annotated["policy_violation"] is True
    assert annotated["policy_violations_detail"][0]["action"] == "retry"

    clean = annotate_result(dict(audit_trail=[], policy_violation=False), _row(), Policy())
    assert clean["policy_violation"] is False
    assert clean["policy_violations_detail"] == []
