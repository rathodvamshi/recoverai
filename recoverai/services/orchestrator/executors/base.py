"""Executor protocol: whatever actually performs a recovery action.

The Recovery Lab uses the world simulator; a live deployment would use the
Razorpay adapter. The per-case engine (engine.py) must not be able to tell
the difference — both return the same outcome-dict shape:
    dict(recovered: bool, recovered_amount: float, cost: float,
         discount_cost: float, exception: str | None, ...)
"""
from __future__ import annotations
from typing import Protocol


class Executor(Protocol):
    def maybe_duplicate_webhook(self) -> bool:
        """Drawn once per case, before any action (matches the original harness)."""
        ...

    def execute(self, row, action: str, fatigue_penalty: float) -> dict:
        """Perform `action` on `row`; returns the world-outcome dict."""
        ...
