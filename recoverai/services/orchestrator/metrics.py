"""Batch metrics for a set of per-case results (moved verbatim from the harness)."""
from __future__ import annotations
import pandas as pd


def summarize(results: list[dict], eligible_amount: float) -> dict:
    df = pd.DataFrame(results)
    gross = df["recovered_amount"].sum()
    net = df["net_recovery"].sum()
    n_recovered = (df["status"] == "RECOVERED").sum()
    n_stopped = (df["status"] == "STOPPED").sum()
    n_exceptions = df["exceptions"].apply(len).gt(0).sum()
    return dict(
        cases=len(df),
        gross_recovered=round(float(gross), 2),
        net_recovered=round(float(net), 2),
        recovery_rate=round(float(n_recovered / len(df)), 4),
        monetary_recall=round(float(gross / eligible_amount), 4) if eligible_amount else None,
        avg_contacts_per_case=round(float(df["contacts"].mean()), 2),
        avg_attempts_per_case=round(float(df["attempts"].mean()), 2),
        total_cost=round(float(df["cost"].sum()), 2),
        total_discount=round(float(df["discount"].sum()), 2),
        cost_per_recovered_rupee=round(float(df["cost"].sum() / gross), 4) if gross else None,
        cases_stopped=int(n_stopped),
        cases_with_exceptions=int(n_exceptions),
        approvals_required=int(df["approvals_required"].sum()),
        policy_violations=int(df["policy_violation"].sum()),
    )
