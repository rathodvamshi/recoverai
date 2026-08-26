"""Behavioral unit tests for the per-case engine (decision-path properties)."""
import pandas as pd

from recoverai.services.orchestrator.engine import run_case
from recoverai.services.orchestrator.executors.base import Executor
from recoverai.services.policy.policy_engine import Policy


class _FakeModel:
    def __init__(self, p=0.0, by_action=None):
        self.p = p
        self.by_action = by_action or {}

    def predict(self, row, action):
        return self.by_action.get(action, self.p)


class ScriptedExecutor(Executor):
    """Returns queued outcomes in order and records every call."""

    def __init__(self, outcomes, duplicate=False):
        self.outcomes = list(outcomes)
        self.calls = []
        self.duplicate = duplicate

    def maybe_duplicate_webhook(self):
        return self.duplicate

    def execute(self, row, action, fatigue_penalty):
        self.calls.append((action, fatigue_penalty))
        return self.outcomes.pop(0)


def _outcome(recovered=False, cost=5.0, exception=None):
    return dict(recovered=recovered, recovered_amount=1000.0 if recovered else 0.0,
                cost=cost, discount_cost=0.0, exception=exception)


def _row(**overrides):
    base = dict(
        case_id="case_x", amount=1000.0, failure_reason="insufficient_funds",
        failure_severity="medium", retry_count=0, cancelled=False, already_captured=False,
    )
    base.update(overrides)
    return pd.Series(base)


def _actions_in(trail):
    return [e["action"] for e in trail]


def test_stops_when_all_actions_have_negative_economics():
    executor = ScriptedExecutor([])  # nothing should ever execute
    result = run_case(_row(), "ai_optimizer", _FakeModel(p=0.0), Policy(), executor)
    assert result["status"] == "STOPPED"
    assert "STOP" in _actions_in(result["audit_trail"])
    assert executor.calls == []
    assert result["net_recovery"] == 0.0


def test_already_captured_short_circuits_before_any_execution():
    executor = ScriptedExecutor([])
    result = run_case(_row(already_captured=True), "baseline_retry", None, Policy(), executor)
    assert result["status"] == "STOPPED"
    assert "STATE_RECHECK" in _actions_in(result["audit_trail"])
    assert executor.calls == []


def test_exception_continues_to_next_attempt_then_recovers():
    executor = ScriptedExecutor([
        _outcome(exception="api_timeout", cost=0.5),
        _outcome(recovered=True, cost=5.0),
    ])
    model = _FakeModel(by_action={"retry": 1.0})
    result = run_case(_row(), "ai_optimizer", model, Policy(), executor)
    assert result["status"] == "RECOVERED"
    assert result["attempts"] == 2
    assert result["exceptions"] == ["api_timeout"]
    assert result["recovered_amount"] == 1000.0


def test_max_attempts_exhaustion_sets_stopped():
    # retry wins attempts 1-2 (cap hits at retry_count=2), then payment_link
    # is still affordable on attempt 3 -> three real executions, then exhaustion
    executor = ScriptedExecutor([_outcome(exception="api_timeout")] * 3)
    model = _FakeModel(by_action={"retry": 1.0, "payment_link": 0.9})
    result = run_case(_row(), "ai_optimizer", model, Policy(), executor)
    assert result["status"] == "STOPPED"
    assert result["attempts"] == 3
    assert [a for a, _ in executor.calls] == ["retry", "retry", "payment_link"]
    assert "MAX_ATTEMPTS_REACHED" in _actions_in(result["audit_trail"])


def test_fatigue_penalty_uses_prior_contacts_not_self():
    # payment_link chosen twice: penalty must be 0.0 then 0.1 (not 0.1/0.2)
    outcomes = [_outcome(cost=20.0), _outcome(cost=20.0)]
    executor = ScriptedExecutor(outcomes)
    model = _FakeModel(by_action={"payment_link": 0.9})
    result = run_case(_row(), "ai_optimizer", model, Policy(), executor)
    assert [penalty for _, penalty in executor.calls] == [0.0, 0.1]
    assert result["contacts"] == 2


def test_policy_block_terminates_as_blocked():
    executor = ScriptedExecutor([])
    result = run_case(_row(), "baseline_payment_link", None, Policy(max_customer_contacts=0), executor)
    assert result["status"] == "BLOCKED"
    assert executor.calls == []


def test_on_event_sink_receives_every_audit_event():
    executor = ScriptedExecutor([_outcome(recovered=True)])
    events = []
    result = run_case(_row(failure_severity="high"), "ai_optimizer",
                      _FakeModel(by_action={"human_escalation": 0.9}), Policy(), executor,
                      on_event=events.append)
    assert len(events) == len(result["audit_trail"])
    assert events[0]["action"] == "DETECTED"


def test_duplicate_webhook_recorded_once_when_injected():
    executor = ScriptedExecutor([_outcome(recovered=True)])
    model = _FakeModel(by_action={"reminder": 0.9})
    result = run_case(_row(), "ai_optimizer", model, Policy(), executor)
    assert not any(e["action"] == "DUPLICATE_WEBHOOK_RECEIVED" for e in result["audit_trail"])

    executor = ScriptedExecutor([_outcome(recovered=True)], duplicate=True)
    result = run_case(_row(), "ai_optimizer", model, Policy(), executor)
    assert sum(e["action"] == "DUPLICATE_WEBHOOK_RECEIVED" for e in result["audit_trail"]) == 1
