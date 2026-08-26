from __future__ import annotations
from typing import Any

from recoverai.providers.base import NormalizedProviderEvent


SUPPORTED_EVENTS = {
    "payment.failed",
    "payment.captured",
    "order.paid",
    "payment_link.paid",
}


def normalize_event(event_id: str, event_type: str, payload: dict[str, Any]) -> NormalizedProviderEvent:
    entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
    order = payload.get("payload", {}).get("order", {}).get("entity", {})
    notes = dict(entity.get("notes") or order.get("notes") or {})
    return NormalizedProviderEvent(
        provider_event_id=event_id,
        event_type=event_type,
        provider_payment_id=entity.get("id"),
        provider_order_id=entity.get("order_id") or order.get("id"),
        amount=(entity.get("amount") or order.get("amount")) / 100 if (entity.get("amount") or order.get("amount")) is not None else None,
        currency=entity.get("currency") or order.get("currency"),
        status=entity.get("status") or "failed",
        failure_reason=entity.get("error_description") or entity.get("error_reason"),
        metadata=notes,
    )