"""Unit tests for the Control Brain policy gate."""
import pandas as pd

from recoverai.services.orchestrator.engine import PolicyCandidate
from recoverai.services.policy.policy_engine import Policy, check_policy


def _row(**overrides):
    base = dict(
        amount=1000.0, failure_reason="insufficient_funds", failure_severity="medium",
        cancelled=False, already_captured=False,
    )
    base.update(overrides)
    return pd.Series(base)


def _cand(action):
    return PolicyCandidate(action=action)


def test_already_captured_blocks_everything():
    result = check_policy(_row(already_captured=True), _cand("retry"), 0, Policy())
    assert result.decision == "BLOCKED"


def test_cancelled_blocks_any_nonstop_action():
    result = check_policy(_row(cancelled=True), _cand("payment_link"), 0, Policy())
    assert result.decision == "BLOCKED"


def test_stop_needs_no_authority_check():
    result = check_policy(_row(cancelled=True), _cand("stop"), 5, Policy())
    assert result.decision == "APPROVED"


def test_contact_cap_blocks_further_contact():
    result = check_policy(_row(), _cand("reminder"), Policy().max_customer_contacts, Policy())
    assert result.decision == "BLOCKED"


def test_high_risk_severity_requires_approval_unless_escalation():
    result = check_policy(_row(failure_severity="high", amount=100.0), _cand("reminder"), 0, Policy())
    assert result.decision == "APPROVAL_REQUIRED"
    result = check_policy(_row(failure_severity="high", amount=100.0),
                          _cand("human_escalation"), 0, Policy())
    # escalation on a small amount falls through to the amount rules below -> APPROVED
    assert result.decision == "APPROVED"


def test_amount_above_threshold_requires_approval():
    policy = Policy()
    result = check_policy(_row(amount=policy.approval_threshold + 1), _cand("retry"), 0, policy)
    assert result.decision == "APPROVAL_REQUIRED"


def test_amount_within_auto_recovery_limit_approved():
    policy = Policy()
    result = check_policy(_row(amount=policy.auto_recovery_max_amount), _cand("retry"), 0, policy)
    assert result.decision == "APPROVED"


def test_amount_above_auto_recovery_ceiling_cannot_auto_approve():
    policy = Policy(auto_recovery_max_amount=5000.0, approval_threshold=100000.0)
    result = check_policy(_row(amount=83000.0), _cand("payment_link"), 0, policy)
    assert result.decision == "APPROVAL_REQUIRED"
    assert "auto-approval" in result.reason


def test_stop_is_an_explicit_approved_terminal_decision():
    result = check_policy(_row(amount=83000.0), _cand("stop"), 0, Policy())
    assert result.decision == "APPROVED"
    assert "no authority check" in result.reason
