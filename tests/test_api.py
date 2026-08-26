"""
API suite: isolated per-test SQLite + tiny trained artifact.

Covers the judging-bar flow (queue -> diagnose -> candidates -> policy-bound
execute -> measure -> audit) plus the true_affinity leakage guarantee across
every response, token auth, and the checked-in OpenAPI contract.
"""
import json

import pytest
from fastapi.testclient import TestClient

from apps.api.config import Settings
from apps.api.main import create_app
from recoverai.services.recovery.model_store import load_model
from recoverai.services.recovery.optimizer import generate_candidates
from recoverai.services.recovery.training import split_dataset
from recoverai.services.simulation.dataset_generator import FAILURE_REASONS, generate_dataset


@pytest.fixture(scope="module")
def tiny_artifact(tmp_path_factory):
    from scripts.train_model import train_and_save

    out = tmp_path_factory.mktemp("artifacts")
    train_and_save(n_cases=120, seed=7, out_dir=out)
    return out


def _make_client(tmp_path, artifact_dir, **settings_kwargs):
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'api.db').as_posix()}",
        artifact_dir=artifact_dir,
        _env_file=None,
        **settings_kwargs,
    )
    return TestClient(create_app(settings))


@pytest.fixture()
def client(tiny_artifact, tmp_path):
    with _make_client(tmp_path, tiny_artifact) as c:
        c.post("/api/admin/seed", json={"n": 30, "seed": 5})
        yield c


# ---------------------------------------------------------------- health ----

def test_health_reports_loaded_model(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["model_loaded"] is True
    assert body["database"] == "ok"


def test_health_flags_missing_artifact(tiny_artifact, tmp_path):
    empty = tmp_path / "no-artifacts"
    empty.mkdir()
    with _make_client(tmp_path, empty) as c:
        body = c.get("/api/health").json()
    assert body["model_loaded"] is False
    assert body["status"] == "ok"  # degraded model != broken service


def test_candidates_return_503_without_model(tiny_artifact, tmp_path):
    empty = tmp_path / "no-artifacts-2"
    empty.mkdir()
    with _make_client(tmp_path, empty) as c:
        c.post("/api/admin/seed", json={"n": 5, "seed": 1})
        case_id = c.get("/api/cases?limit=1").json()["items"][0]["case_id"]
        assert c.get(f"/api/cases/{case_id}/candidates").status_code == 503
        assert c.post(f"/api/cases/{case_id}/execute", json={}).status_code == 503


# ----------------------------------------------------------------- seed -----

def test_seed_then_duplicate_conflicts(client):
    r = client.post("/api/admin/seed", json={"n": 30, "seed": 5})
    assert r.status_code == 409  # same (n, seed) -> same case ids already present


# ---------------------------------------------------------------- queue -----

def test_queue_stats_match_generated_data(client):
    df = generate_dataset(30, seed=5)
    body = client.get("/api/queue/stats").json()

    assert body["total_cases"] == 30
    assert body["by_status"] == {"DETECTED": 30}
    assert body["amount_at_risk_total"] == pytest.approx(float(df["amount"].sum()), rel=1e-6)
    assert body["recovered_total"] == 0.0
    reason_names = {r["reason"] for r in body["top_reasons"]}
    valid = {name for name, _sev in FAILURE_REASONS}
    assert reason_names <= valid


def test_financial_aggregates_obey_recovery_bounds(client):
    body = client.get("/api/queue/stats").json()
    assert body["recovered_total"] <= body["amount_at_risk_total"]
    assert body["net_recovery_total"] <= body["recovered_total"]


def test_cors_preflight_is_allowed_for_dashboard(client):
    response = client.options(
        "/api/queue/stats",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"

    loopback_response = client.options(
        "/api/queue/stats",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert loopback_response.status_code == 200
    assert loopback_response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"


# ---------------------------------------------------------------- cases -----

def test_case_list_filters_and_pagination(client):
    full = client.get("/api/cases?limit=200").json()
    assert full["total"] == 30 and len(full["items"]) == 30

    paged = client.get("/api/cases?limit=5&offset=0").json()
    assert len(paged["items"]) == 5 and paged["total"] == 30

    amounts = [i["amount_at_risk"] for i in client.get("/api/cases?limit=200").json()["items"]]
    biggest = max(amounts)
    filtered = client.get(f"/api/cases?min_amount={biggest + 1}").json()
    assert filtered["total"] == 0


def test_case_detail_shape_before_execution(client):
    case_id = client.get("/api/cases?limit=1").json()["items"][0]["case_id"]
    body = client.get(f"/api/cases/{case_id}").json()

    assert set(body) >= {"case_id", "status", "amount_at_risk", "customer",
                         "payment", "audit_trail"}
    assert body["customer"]["customer_id"].startswith("cust_")
    assert isinstance(body["customer"]["is_cold_start"], bool)
    assert body["payment"]["amount"] == body["amount_at_risk"]
    assert body["audit_trail"] == []


def test_unknown_case_404(client):
    assert client.get("/api/cases/case_does_not_exist").status_code == 404


# ------------------------------------------------------------ candidates ----

def test_candidates_preview_matches_decision_core(client, tiny_artifact):
    item = min(client.get("/api/cases?limit=200").json()["items"],
               key=lambda i: i["amount_at_risk"])
    case_id = item["case_id"]

    api_body = client.get(f"/api/cases/{case_id}/candidates").json()
    assert api_body["chosen_action"] in {c["action"] for c in api_body["candidates"]}
    assert any(c["action"] == "stop" for c in api_body["candidates"])

    # cross-check economics against the untouched decision core directly
    model = load_model(artifact_dir=tiny_artifact)
    detail = client.get(f"/api/cases/{case_id}").json()
    cust, pay = detail["customer"], detail["payment"]
    row = {
        "case_id": detail["case_id"], "customer_id": cust["customer_id"],
        "tenure_days": cust["tenure_days"], "is_cold_start": cust["is_cold_start"],
        "prior_success_rate": cust["prior_success_rate"],
        "prior_failure_rate": cust["prior_failure_rate"],
        "lifetime_value": cust["lifetime_value"],
        "amount": pay["amount"], "method": pay["method"],
        "failure_reason": pay["failure_reason"],
        "failure_severity": pay["failure_severity"],
        "retry_count": pay["retry_count"],
        "recent_contact_count": cust["recent_contact_count"],
        "recent_complaints": cust["recent_complaints"],
        "cancelled": cust["cancelled"], "already_captured": pay["already_captured"],
    }
    core = {(c.action): c.expected_net_recovery for c in generate_candidates(row, model, 0, pay["retry_count"])}
    api = {c["action"]: c["expected_net_recovery"] for c in api_body["candidates"]}
    assert core.keys() == api.keys()
    for action, net in core.items():
        assert api[action] == pytest.approx(net)


# --------------------------------------------------------------- execute ----

def test_execute_persists_aggregates_audit_and_run_boundary(client):
    case_id = client.get("/api/cases?limit=1").json()["items"][0]["case_id"]
    before = client.get("/api/queue/stats").json()["by_status"]["DETECTED"]

    r = client.post(f"/api/cases/{case_id}/execute", json={"rng_seed": 42})
    assert r.status_code == 200
    result = r.json()
    assert result["run_id"] and len(result["run_id"]) == 12
    assert result["status"] in {"RECOVERED", "STOPPED", "BLOCKED"}
    assert len(result["audit_trail"]) >= 2

    detail = client.get(f"/api/cases/{case_id}").json()
    assert detail["status"] == result["status"]
    assert detail["net_recovery"] == result["net_recovery"]
    assert len(detail["audit_trail"]) == len(result["audit_trail"])
    assert all(e["timestamp"] for e in detail["audit_trail"])

    stats = client.get("/api/queue/stats").json()
    assert stats["by_status"]["DETECTED"] == before - 1
    assert stats["by_status"].get(result["status"], 0) >= 1


# ---------------------------------------------------------------- policy ----

def test_policy_roundtrip_defaults(client):
    body = client.get("/api/policy").json()
    assert body["max_retry_attempts"] == 2
    assert body["approval_threshold"] == 5000.0


def test_policy_update_affects_live_candidates(client):
    case_id = next(
        i["case_id"] for i in client.get("/api/cases?limit=200").json()["items"]
    )
    detail = client.get(f"/api/cases/{case_id}").json()
    if detail["payment"]["retry_count"] > 0:
        pytest.skip("picked a case that already exhausted retries")

    put = client.put("/api/policy", json={
        "active": True,
        "auto_recovery_max_amount": 5000.0,
        "max_retry_attempts": 0,
        "max_customer_contacts": 2,
        "approval_threshold": 5000.0,
        "high_risk_severities": ["high"],
        "min_cooldown_hours": 6.0,
    })
    assert put.status_code == 200 and put.json()["max_retry_attempts"] == 0

    actions = {c["action"] for c in
               client.get(f"/api/cases/{case_id}/candidates").json()["candidates"]}
    assert "retry" not in actions  # cap flows into the optimizer via the threaded kwarg

    invalid = client.put("/api/policy", json={
        "active": True, "auto_recovery_max_amount": -1.0, "max_retry_attempts": 0,
        "max_customer_contacts": 2, "approval_threshold": 5000.0,
        "high_risk_severities": ["high"], "min_cooldown_hours": 6.0,
    })
    assert invalid.status_code == 422


# ------------------------------------------------------------------- lab ----

def test_lab_latest_serves_committed_report(client):
    body = client.get("/api/lab/latest").json()
    assert body["dataset_version"] == "synthetic-v1"
    assert set(body["strategy_results"]) >= {"ai_optimizer", "baseline_static"}
    assert "uplift_ai_vs_best_baseline" in body


# ------------------------------------------------------- leakage & auth -----

def test_no_true_affinity_in_any_response(client):
    endpoints = [
        ("GET", "/api/health"), ("GET", "/api/queue/stats"),
        ("GET", "/api/lab/latest"), ("GET", "/api/policy"),
        ("GET", "/api/cases?limit=200"),
    ]
    case_id = client.get("/api/cases?limit=1").json()["items"][0]["case_id"]
    endpoints += [
        ("GET", f"/api/cases/{case_id}"),
        ("GET", f"/api/cases/{case_id}/candidates"),
        ("POST", f"/api/cases/{case_id}/execute"),
    ]
    for method, url in endpoints:
        r = client.request(method, url, json={} if method == "POST" else None)
        assert r.status_code == 200, f"{method} {url} -> {r.status_code}"
        assert "true_affinity" not in r.text.lower(), f"leak via {url}"


def test_token_auth_enforced_when_configured(tmp_path, tiny_artifact):
    with _make_client(tmp_path, tiny_artifact, api_token="s3cret") as c:
        c.post("/api/admin/seed", json={"n": 5, "seed": 1})

        assert c.get("/api/health").status_code == 200            # open on purpose
        assert c.get("/api/queue/stats").status_code == 401       # no token
        assert c.get("/api/queue/stats",
                     headers={"X-API-Token": "wrong"}).status_code == 401
        assert c.get("/api/queue/stats",
                     headers={"X-API-Token": "s3cret"}).status_code == 200


# ------------------------------------------------------ openapi contract ----

def test_checked_in_openapi_matches_app():
    from pathlib import Path

    spec_path = Path(__file__).resolve().parents[1] / "apps" / "api" / "openapi.json"
    assert spec_path.exists(), "run python -m scripts.export_openapi"
    committed = json.loads(spec_path.read_text(encoding="utf-8"))
    app = create_app(Settings(_env_file=None))
    fresh = app.openapi()
    assert committed["paths"] == fresh["paths"]
    assert committed["info"] == fresh["info"]
