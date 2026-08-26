"""Unit tests for baselines A/B/C."""
from recoverai.evaluation.baselines import (
    baseline_always_payment_link,
    baseline_always_retry,
    baseline_static_rules,
)


def _row(**overrides):
    base = dict(amount=1000.0, failure_reason="insufficient_funds",
                cancelled=False, already_captured=False)
    base.update(overrides)
    return base


def test_baseline_a_stops_on_cancelled_captured_or_retry_cap():
    assert baseline_always_retry(_row(cancelled=True), 0, 0) == "stop"
    assert baseline_always_retry(_row(already_captured=True), 0, 0) == "stop"
    assert baseline_always_retry(_row(), 0, 2) == "stop"
    assert baseline_always_retry(_row(), 3, 1) == "retry"  # ignores contact count


def test_baseline_b_stops_on_cancelled_captured_or_contact_cap():
    assert baseline_always_payment_link(_row(cancelled=True), 0, 0) == "stop"
    assert baseline_always_payment_link(_row(already_captured=True), 0, 0) == "stop"
    assert baseline_always_payment_link(_row(), 2, 0) == "stop"
    assert baseline_always_payment_link(_row(), 1, 9) == "payment_link"  # ignores retries


def test_baseline_c_routes_by_reason():
    assert baseline_static_rules(_row(failure_reason="bank_server_error"), 0, 0) == "retry"
    assert baseline_static_rules(_row(failure_reason="card_declined_temporary"), 0, 2) == "stop"
    assert baseline_static_rules(_row(failure_reason="insufficient_funds"), 1, 0) == "payment_link"
    assert baseline_static_rules(_row(failure_reason="card_expired"), 2, 0) == "stop"
    assert baseline_static_rules(_row(failure_reason="risk_block", amount=600.0), 0, 0) == "human_escalation"
    assert baseline_static_rules(_row(failure_reason="risk_block", amount=100.0), 0, 0) == "stop"


def test_baseline_c_stops_on_terminal_states():
    assert baseline_static_rules(_row(cancelled=True), 0, 0) == "stop"
    assert baseline_static_rules(_row(already_captured=True), 0, 0) == "stop"
