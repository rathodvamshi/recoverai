import hashlib
import hmac

from recoverai.providers.razorpay.signatures import verify_signature


def test_signature_verification_uses_raw_body():
    body = b'{"event":"payment.failed"}'
    secret = "test-webhook-secret"
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_signature(body, signature, secret)
    assert not verify_signature(body + b" ", signature, secret)
    assert not verify_signature(body, None, secret)