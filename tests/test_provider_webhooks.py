import hashlib
import hmac
import json
from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.config import Settings
from apps.api.main import create_app
from recoverai.db.orm import CaseStatus, Payment, RecoveryCase, ProviderEvent
from recoverai.db.session import get_engine, get_session_factory


def _signed(body: bytes, secret: str):
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _client(tmp_path):
    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir()
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'provider.db').as_posix()}",
        artifact_dir=artifact_dir, razorpay_webhook_secret="test-webhook-secret", _env_file=None,
    )
    return create_app(settings), settings


def test_payment_failed_creates_one_case_and_duplicates_are_ignored(tmp_path):
    app, settings = _client(tmp_path)
    with TestClient(app) as client:
        engine = get_engine(settings.database_url)
        session = get_session_factory(engine)()
        from recoverai.services.simulation.dataset_generator import generate_dataset
        from recoverai.db.converter import add_dataset_row
        row = generate_dataset(1, seed=91).iloc[0]
        row["case_id"] = "case_provider_001"
        add_dataset_row(session, row)
        payment = session.query(Payment).one()
        payment.provider_payment_id = "pay_test_001"
        payment.provider_order_id = "order_test_001"
        session.commit()
        session.close()
        engine.dispose()

        body = Path(__file__).parent.joinpath("fixtures/razorpay_payment_failed.json").read_bytes()
        headers = {
            "x-razorpay-signature": _signed(body, settings.razorpay_webhook_secret),
            "x-razorpay-event-id": "evt_test_001",
        }
        first = client.post("/api/webhooks/razorpay", content=body, headers=headers)
        duplicate = client.post("/api/webhooks/razorpay", content=body, headers=headers)
        assert first.status_code == duplicate.status_code == 200
        assert first.json()["status"] == "processed"
        assert duplicate.json()["status"] == "duplicate"

        with get_session_factory(get_engine(settings.database_url))() as check:
            assert check.query(RecoveryCase).count() == 1
            assert check.query(ProviderEvent).count() == 1


def test_invalid_and_malformed_webhooks_are_rejected_before_processing(tmp_path):
    app, settings = _client(tmp_path)
    with TestClient(app) as client:
        body = b"not-json"
        headers = {"x-razorpay-signature": _signed(body, settings.razorpay_webhook_secret), "x-razorpay-event-id": "evt_bad"}
        assert client.post("/api/webhooks/razorpay", content=body, headers=headers).status_code == 400
        assert client.post("/api/webhooks/razorpay", content=b"{}", headers={"x-razorpay-signature": "bad", "x-razorpay-event-id": "evt_bad2"}).status_code == 401


def test_unmatched_payment_failed_is_recorded_without_case(tmp_path):
    app, settings = _client(tmp_path)
    with TestClient(app) as client:
        body = json.dumps({"event": "payment.failed", "payload": {"payment": {"entity": {"id": "unknown"}}}}).encode()
        response = client.post("/api/webhooks/razorpay", content=body, headers={"x-razorpay-signature": _signed(body, settings.razorpay_webhook_secret), "x-razorpay-event-id": "evt_unknown"})
        assert response.status_code == 200
        assert response.json()["status"] == "unmatched"

def test_payment_captured_reconciles_case_once(tmp_path):
    """Regression: payment.captured must recover exactly once; duplicate -> ignored."""
    from recoverai.db.orm import RecoveryCase, CaseStatus, Payment
    from tests.test_provider_webhooks import _client, get_engine, get_session_factory
    app, settings = _client(tmp_path)
    with TestClient(app) as client:
        engine = get_engine(settings.database_url)
        session = get_session_factory(engine)()
        session.add(RecoveryCase(case_id="recon_1", payment_id="pay_1", customer_id="c1",
            amount_at_risk=100.0, cause="failed", status=CaseStatus.DETECTED, provider="razorpay",
            provider_payment_id="pay_1"))
        session.add(Payment(payment_id="pay_1", customer_id="c1", amount=100.0, currency="INR",
            method="card", status="failed", provider="razorpay", provider_payment_id="pay_1"))
        session.commit()

        # First captured webhook
        body = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {"id":"pay_1","amount":10000,"currency":"INR","status":"captured","notes":{"recoverai_case_id":"recon_1"}}}}})
        sig = hmac.new(b"test-webhook-secret", body.encode(), hashlib.sha256).hexdigest()
        resp = client.post("/api/webhooks/razorpay", content=body, headers={
            "x-razorpay-signature": sig, "x-razorpay-event-id": "evt_cap_1"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "reconciled"

        # Second captured webhook (duplicate)
        resp2 = client.post("/api/webhooks/razorpay", content=body, headers={
            "x-razorpay-signature": sig, "x-razorpay-event-id": "evt_cap_2"
        })
        assert resp2.status_code == 200
        data2 = resp2.json()
        assert data2["status"] == "duplicate"

        # Verify exactly one audit/recovered
        case = session.query(RecoveryCase).filter(RecoveryCase.case_id == "recon_1").first()
        assert case.recovered_amount == 100.0
        assert case.status == CaseStatus.RECOVERED
        session.commit()
