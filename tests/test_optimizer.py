"""Unit tests for the candidate generator / optimizer economics."""
import pandas as pd
import pytest

from recoverai.services.recovery.optimizer import (
    ACTIONS,
    Candidate,
    choose_best,
    friction_cost,
    generate_candidates,
)


def _row(**overrides):
    base = dict(
        case_id="case_test", amount=2000.0, failure_reason="card_declined_temporary",
        failure_severity="low", retry_count=0, cancelled=False, already_captured=False,
    )
    base.update(overrides)
    return pd.Series(base)


class _FakeModel:
    """Returns a fixed probability per action so economics are predictable."""

    def __init__(self, p=0.5):
        self.p = p

    def predict(self, row, action):
        return self.p


def test_cancelled_row_short_circuits_to_stop():
    candidates = generate_candidates(_row(cancelled=True), _FakeModel(), 0, 0)
    assert len(candidates) == 1
    assert candidates[0].action == "stop"


def test_retry_cap_filters_retry_action():
    candidates = generate_candidates(_row(retry_count=2), _FakeModel(), 0, 2)
    assert "retry" not in [c.action for c in candidates]
    candidates = generate_candidates(_row(retry_count=1), _FakeModel(), 0, 1)
    assert "retry" in [c.action for c in candidates]


def test_escalation_skipped_for_small_amounts():
    candidates = generate_candidates(_row(amount=499.99), _FakeModel(), 0, 0)
    assert "human_escalation" not in [c.action for c in candidates]
    candidates = generate_candidates(_row(amount=500.0), _FakeModel(), 0, 0)
    assert "human_escalation" in [c.action for c in candidates]


def test_stop_is_always_a_candidate():
    candidates = generate_candidates(_row(), _FakeModel(), 0, 0)
    assert "stop" in [c.action for c in candidates]


def test_all_four_actions_covered_when_no_filter_applies():
    candidates = generate_candidates(_row(retry_count=0, amount=5000.0), _FakeModel(), 0, 0)
    assert sorted(c.action for c in candidates) == sorted(ACTIONS + ["stop"])


def test_expected_net_recovery_math():
    row = _row(amount=1000.0)
    p = 0.5
    candidates = {c.action: c for c in generate_candidates(row, _FakeModel(p), 0, 0)}
    c = candidates["retry"]
    discount = round(1000 * 0.0 * p, 2)  # EXPECTED_DISCOUNT_RATE["retry"] == 0.0
    friction = friction_cost("retry", 0)
    assert c.probability == round(p, 4)
    assert c.discount_cost == discount
    assert c.friction_cost == friction
    assert c.expected_net_recovery == round(p * 1000 - c.cost - discount - friction, 2)


def test_max_retry_attempts_kwarg_threads_through():
    candidates = generate_candidates(_row(retry_count=4), _FakeModel(), 0, 4, max_retry_attempts=5)
    assert "retry" in [c.action for c in candidates]
    candidates = generate_candidates(_row(retry_count=4), _FakeModel(), 0, 4, max_retry_attempts=2)
    assert "retry" not in [c.action for c in candidates]


def test_choose_best_picks_highest_expected_net_recovery():
    candidates = [
        Candidate("retry", 0.1, 5, 0, 2, -3.0, "a"),
        Candidate("payment_link", 0.9, 20, 10, 3, 847.0, "b"),
        Candidate("stop", 0.0, 0, 0, 0, 0.0, "c"),
    ]
    assert choose_best(candidates).action == "payment_link"
