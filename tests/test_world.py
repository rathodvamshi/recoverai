"""Unit tests for the world simulator, using a stubbed rng for determinism."""
import pytest

from recoverai.services.simulation.world import (
    ACTION_BASE_COST,
    duplicate_webhook_injected,
    simulate_action,
)


class StubRng:
    """Feeds predetermined values to rng.random()/rng.uniform() calls in order."""

    def __init__(self, randoms, uniforms=None):
        self.randoms = list(randoms)
        self.uniforms = list(uniforms or [])
        self._ri = 0
        self._ui = 0

    def random(self):
        v = self.randoms[self._ri]
        self._ri += 1
        return v

    def uniform(self, a, b):
        v = self.uniforms[self._ui]
        self._ui += 1
        return v


def _row(**overrides):
    base = dict(
        amount=1000.0, failure_reason="card_declined_temporary", true_affinity=1.0,
        cancelled=False, already_captured=False,
    )
    base.update(overrides)
    return base


def test_already_captured_race_returns_flagged_no_money():
    outcome = simulate_action(_row(already_captured=True), "retry", fatigue_penalty=0.0,
                              rng=StubRng([0.99]))
    assert outcome["recovered"] is True          # recovered elsewhere...
    assert outcome["recovered_amount"] == 0.0    # ...but we add zero new money
    assert outcome["cost"] == 0.0
    assert outcome["exception"] == "already_paid_race_detected"
    assert outcome["blocked_duplicate"] is True


def test_stop_costs_nothing_and_recovers_nothing():
    # stop touches no provider: even an injection-triggering draw must be ignored
    outcome = simulate_action(_row(), "stop", fatigue_penalty=0.0, rng=StubRng([0.001]))
    assert outcome == dict(recovered=False, recovered_amount=0.0, cost=0.0,
                           discount_cost=0.0, exception=None)


def test_cancelled_case_charges_cost_never_recovers():
    outcome = simulate_action(_row(cancelled=True), "retry", fatigue_penalty=0.0,
                              rng=StubRng([0.99]))
    assert outcome["recovered"] is False
    assert outcome["cost"] == ACTION_BASE_COST["retry"]
    assert outcome["exception"] is None


def test_unknown_failure_reason_gets_default_effectiveness():
    # default effectiveness 0.4 x affinity 1.0 x (1 - 0 fatigue) -> p = 0.4
    miss = simulate_action(_row(failure_reason="something_new"), "reminder",
                           fatigue_penalty=0.0, rng=StubRng([0.5, 0.5]))
    assert miss["recovered"] is False
    hit = simulate_action(_row(failure_reason="something_new"), "reminder",
                          fatigue_penalty=0.0, rng=StubRng([0.5, 0.3]))
    assert hit["recovered"] is True
    assert hit["recovered_amount"] == 1000.0


def test_payment_link_discount_draw():
    # draws: [injection check, discount chance (<0.12 triggers it), recovery roll]
    outcome = simulate_action(_row(), "payment_link", fatigue_penalty=0.0,
                              rng=StubRng([0.5, 0.05, 0.9], uniforms=[0.05]))
    assert outcome["discount_cost"] == round(1000.0 * 0.05, 2)
    no_discount = simulate_action(_row(), "payment_link", fatigue_penalty=0.0,
                                  rng=StubRng([0.5, 0.5, 0.9]))
    assert no_discount["discount_cost"] == 0.0


def test_duplicate_webhook_injection_threshold():
    assert duplicate_webhook_injected(StubRng([0.01])) is True
    assert duplicate_webhook_injected(StubRng([0.5])) is False
