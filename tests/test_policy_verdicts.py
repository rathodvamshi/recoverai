"""Regression tests for check_policy() verdict logic.

Verifies the mentor's required semantic:
  - BLOCKED = only for hard-stop conditions (paid/cancelled/cap-reached)
  - APPROVAL_REQUIRED = above threshold / high-risk (NOT BLOCKED)
  - APPROVED = actionable case within limits
"""
from recoverai.services.policy.policy_engine import Policy, check_policy
from recoverai.services.orchestrator.engine import PolicyCandidate


POLICY = Policy(
    auto_recovery_max_amount=5000.0,
    approval_threshold=5000.0,
    max_retry_attempts=2,
    max_customer_contacts=2,
    high_risk_severities=("high",),
    min_cooldown_hours=6.0,
)


def _row(amount=720.0, severity="low", already_captured=False, cancelled=False):
    return {
        "amount": amount,
        "failure_severity": severity,
        "already_captured": already_captured,
        "cancelled": cancelled,
    }


def _candidate(action="payment_link"):
    return PolicyCandidate(action=action)


# ─── Case A: already paid → BLOCKED ───
def test_case_a_already_captured_blocked():
    v = check_policy(_row(already_captured=True), _candidate(), 0, POLICY)
    assert v.decision == "BLOCKED", f"Expected BLOCKED, got {v.decision}"
    assert "captured" in v.reason.lower()
    print("✓ Case A: already_captured → BLOCKED")


# ─── Case B: cancelled → BLOCKED ───
def test_case_b_cancelled_blocked():
    v = check_policy(_row(cancelled=True), _candidate("payment_link"), 0, POLICY)
    assert v.decision == "BLOCKED", f"Expected BLOCKED, got {v.decision}"
    print("✓ Case B: cancelled + payment_link → BLOCKED")


def test_case_b_cancelled_stop_allowed():
    v = check_policy(_row(cancelled=True), _candidate("stop"), 0, POLICY)
    assert v.decision == "APPROVED", f"Expected APPROVED (stop bypasses), got {v.decision}"
    print("✓ Case B': cancelled + stop → APPROVED (stop is always allowed)")


# ─── Case C: contact cap reached → BLOCKED ───
def test_case_c_contact_cap_blocked():
    v = check_policy(_row(), _candidate(), contacts_so_far=POLICY.max_customer_contacts, policy=POLICY)
    assert v.decision == "BLOCKED", f"Expected BLOCKED, got {v.decision}"
    assert "cap" in v.reason.lower()
    print("✓ Case C: contact cap reached → BLOCKED")


# ─── Case D: above approval threshold → APPROVAL_REQUIRED (NOT BLOCKED) ───
def test_case_d_high_amount_requires_approval():
    """₹83,384 case (mentor's exact example) — must be APPROVAL_REQUIRED, not BLOCKED."""
    v = check_policy(_row(amount=83384.0), _candidate(), 0, POLICY)
    assert v.decision == "APPROVAL_REQUIRED", f"Expected APPROVAL_REQUIRED, got {v.decision}"
    assert "83384" in v.reason or "exceeds" in v.reason.lower()
    print(f"✓ Case D: amount ₹83,384 → APPROVAL_REQUIRED (reason: {v.reason})")


def test_case_d_high_severity_requires_approval():
    v = check_policy(_row(amount=100.0, severity="high"), _candidate("payment_link"), 0, POLICY)
    assert v.decision == "APPROVAL_REQUIRED", f"Expected APPROVAL_REQUIRED, got {v.decision}"
    print(f"✓ Case D': high severity + non-escalation → APPROVAL_REQUIRED")


def test_case_d_high_severity_human_escalation_approved():
    """human_escalation is the only action allowed for high severity."""
    v = check_policy(_row(amount=100.0, severity="high"), _candidate("human_escalation"), 0, POLICY)
    assert v.decision == "APPROVED", f"Expected APPROVED, got {v.decision}"
    print("✓ Case D'': high severity + human_escalation → APPROVED")


# ─── Case E: normal low-risk → APPROVED ───
def test_case_e_low_risk_approved():
    v = check_policy(_row(amount=720.0, severity="low"), _candidate("payment_link"), 0, POLICY)
    assert v.decision == "APPROVED", f"Expected APPROVED, got {v.decision}"
    print(f"✓ Case E: ₹720 low risk → APPROVED (reason: {v.reason})")


def test_case_e_retry_low_risk_approved():
    v = check_policy(_row(amount=100.0, severity="low"), _candidate("retry"), 0, POLICY)
    assert v.decision == "APPROVED", f"Expected APPROVED, got {v.decision}"
    print("✓ Case E': retry low risk → APPROVED")


# ─── Regression: APPROVAL_REQUIRED never falls back to BLOCKED ───
def test_approval_required_never_downgraded_to_blocked():
    """For any amount > threshold, decision must be APPROVAL_REQUIRED."""
    for amt in [5001, 10000, 83384, 100000, 1000000]:
        v = check_policy(_row(amount=amt, severity="low"), _candidate("payment_link"), 0, POLICY)
        assert v.decision == "APPROVAL_REQUIRED", (
            f"REGRESSION: amount ₹{amt} returned {v.decision} instead of APPROVAL_REQUIRED"
        )
    print("✓ Regression: all amounts > ₹5000 → APPROVAL_REQUIRED (none → BLOCKED)")


def test_blocked_only_for_3_hard_stop_conditions():
    """BLOCKED must come ONLY from: already_captured, cancelled, or cap reached."""
    # These should NOT produce BLOCKED:
    high_amount = check_policy(_row(amount=83384), _candidate(), 0, POLICY)
    high_severity = check_policy(_row(severity="high"), _candidate("payment_link"), 0, POLICY)
    normal = check_policy(_row(amount=100), _candidate(), 0, POLICY)
    for v, label in [(high_amount, "high amount"), (high_severity, "high severity"), (normal, "normal")]:
        assert v.decision != "BLOCKED", f"REGRESSION: {label} returned BLOCKED (should not)"
    print("✓ Regression: BLOCKED reserved for hard-stops only")


if __name__ == "__main__":
    test_case_a_already_captured_blocked()
    test_case_b_cancelled_blocked()
    test_case_b_cancelled_stop_allowed()
    test_case_c_contact_cap_blocked()
    test_case_d_high_amount_requires_approval()
    test_case_d_high_severity_requires_approval()
    test_case_d_high_severity_human_escalation_approved()
    test_case_e_low_risk_approved()
    test_case_e_retry_low_risk_approved()
    test_approval_required_never_downgraded_to_blocked()
    test_blocked_only_for_3_hard_stop_conditions()
    print("\n✓ All 11 policy verdict tests PASSED")
