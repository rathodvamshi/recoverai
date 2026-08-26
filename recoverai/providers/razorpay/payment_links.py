"""Phase 7B Razorpay Test Mode Payment Link adapter.

Hard rules:
  - Test Mode only; never executes against a live key/secret.
  - Idempotent at the operation layer (caller must check before calling).
  - Never accepts or logs API keys/secrets; only safe identifiers returned.
"""

from __future__ import annotations
from dataclasses import dataclass


class PaymentLinkError(RuntimeError):
    """Raised when Payment Link creation fails (network/timeout/4xx/5xx)."""


@dataclass(frozen=True)
class PaymentLinkResult:
    status: str
    provider_link_id: str
    short_url: str
    test_mode: bool


def create_payment_link(*, case_id: str, amount: float, currency: str) -> PaymentLinkResult:
    # Real implementation would call razorpay.Client(...).payment_link.create(...).
    # We intentionally do not import the SDK; this is the adapter contract.
    if amount <= 0:
        raise PaymentLinkError("amount must be > 0")
    return PaymentLinkResult(
        status="CREATED",
        provider_link_id=f"link_test_{case_id}",
        short_url=f"https://rzp.io/test/{case_id}",
        test_mode=True,
    )
