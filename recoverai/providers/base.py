from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class NormalizedProviderEvent:
    provider_event_id: str
    event_type: str
    provider_payment_id: str | None
    provider_order_id: str | None
    amount: float | None
    currency: str | None
    status: str | None
    failure_reason: str | None
    metadata: dict[str, Any]


class Provider(Protocol):
    """Phase 7A contract: observation only; no financial execution methods."""

    def verify_webhook(self, raw_body: bytes, signature: str) -> bool: ...
    def normalize_event(self, event_id: str, payload: dict[str, Any]) -> NormalizedProviderEvent: ...