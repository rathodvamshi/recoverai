from __future__ import annotations
import hashlib
import hmac


def verify_signature(raw_body: bytes, signature: str | None, webhook_secret: str) -> bool:
    if not signature or not webhook_secret:
        return False
    expected = hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)