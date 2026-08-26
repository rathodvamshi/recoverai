"""World-simulator-backed executor used by the Recovery Lab.

Owns the shared np.random.Generator so the random draw order matches the
original inline harness bit-for-bit: one duplicate-webhook draw up front
per case, then one draw sequence per simulate_action call.

Hidden inputs stay out of the engine's view: when a caller supplies rows
sanitized down to observable keys (e.g. dicts rebuilt from the DB), it also
supplies `true_affinity_lookup(case_id) -> float` and this executor injects
the hidden value itself - read from simulation_secrets in persistence land,
present-in-row in lab land (lookup=None means "rows already carry it").
"""
from __future__ import annotations
from typing import Callable

import numpy as np

from recoverai.services.simulation.world import duplicate_webhook_injected, simulate_action


class SimulationExecutor:
    def __init__(self, rng: np.random.Generator,
                 true_affinity_lookup: Callable[[str], float] | None = None):
        self.rng = rng
        self._true_affinity_lookup = true_affinity_lookup

    def maybe_duplicate_webhook(self) -> bool:
        return duplicate_webhook_injected(self.rng)

    def execute(self, row, action: str, fatigue_penalty: float) -> dict:
        sim_row = row
        if self._true_affinity_lookup is not None and "true_affinity" not in row:
            sim_row = dict(row)
            sim_row["true_affinity"] = self._true_affinity_lookup(row["case_id"])
        return simulate_action(sim_row, action, fatigue_penalty=fatigue_penalty, rng=self.rng)
