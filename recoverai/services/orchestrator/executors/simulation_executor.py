"""World-simulator-backed executor used by the Recovery Lab.

Owns the shared np.random.Generator so the random draw order matches the
original inline harness bit-for-bit: one duplicate-webhook draw up front
per case, then one draw sequence per simulate_action call.
"""
from __future__ import annotations
import numpy as np

from recoverai.services.simulation.world import duplicate_webhook_injected, simulate_action


class SimulationExecutor:
    def __init__(self, rng: np.random.Generator):
        self.rng = rng

    def maybe_duplicate_webhook(self) -> bool:
        return duplicate_webhook_injected(self.rng)

    def execute(self, row, action: str, fatigue_penalty: float) -> dict:
        return simulate_action(row, action, fatigue_penalty=fatigue_penalty, rng=self.rng)
