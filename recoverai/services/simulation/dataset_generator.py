"""
Synthetic dataset generator (PRD section 13).

Generates realistic-ish failed-payment cases with a HIDDEN ground-truth
recovery affinity per customer. This hidden value is never given to the
model or the policy engine — it only drives the "world simulator" that
decides real outcomes, the same way a real customer's true willingness to
pay is invisible to the merchant. This is what lets us train a model on
one split and honestly evaluate it (and the baselines) on a held-out split.

Includes the PRD's required "difficult cases": cold-start customers,
conflicting signals, high-value cases, already-paid cases, repeated
failures, cancellations, missing data, and outliers.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

FAILURE_REASONS = [
    ("insufficient_funds", "medium"),
    ("card_declined_temporary", "low"),
    ("card_expired", "high"),
    ("bank_server_error", "low"),
    ("risk_block", "high"),
    ("customer_cancelled", "terminal"),
]
METHODS = ["card", "upi", "netbanking", "wallet"]


def generate_dataset(n: int, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []

    for i in range(n):
        cust_id = f"cust_{i:06d}"
        tenure_days = int(rng.gamma(2.0, 180))  # skewed: many newer, long tail
        is_cold_start = tenure_days < 14

        prior_success_rate = float(np.clip(rng.beta(5, 2) if not is_cold_start else rng.beta(1, 1), 0, 1))
        prior_failure_rate = float(np.clip(1 - prior_success_rate + rng.normal(0, 0.05), 0, 1))
        ltv = float(max(0, rng.lognormal(mean=8.5, sigma=1.1)))  # rupees, long tail

        reason, severity = FAILURE_REASONS[rng.integers(0, len(FAILURE_REASONS))]
        cancelled = reason == "customer_cancelled"

        amount = float(max(49, rng.lognormal(mean=7.2, sigma=1.0)))
        # outliers: occasional very high value case
        if rng.random() < 0.02:
            amount *= rng.uniform(8, 25)

        retry_count = int(rng.poisson(0.4))
        recent_contact_count = int(rng.poisson(0.6))
        recent_complaints = int(rng.random() < 0.03)
        method = METHODS[rng.integers(0, len(METHODS))]

        # missing data injection
        if rng.random() < 0.05:
            prior_success_rate = np.nan
        if rng.random() < 0.03:
            ltv = np.nan

        # already-paid / stale-state race case
        already_captured = rng.random() < 0.03

        # hidden ground-truth "true affinity" the world simulator uses.
        # Built from signals a real customer's true behavior would correlate
        # with, but this exact number is NEVER exposed to model/policy code.
        base = 0.15
        if not np.isnan(prior_success_rate):
            base += 0.45 * prior_success_rate
        base += 0.10 * min(1.0, ltv / 5000 if not np.isnan(ltv) else 0)
        base -= 0.25 if severity == "high" else 0
        base -= 0.6 if severity == "terminal" else 0
        base -= 0.05 * recent_contact_count
        base -= 0.15 * recent_complaints
        base += rng.normal(0, 0.08)  # noise / conflicting signals
        true_affinity = float(np.clip(base, 0.01, 0.98))
        if cancelled:
            true_affinity = 0.0

        rows.append(dict(
            # derived from the seeded generator so a frozen seed reproduces
            # the exact same case identities run-to-run (was unseeded uuid4)
            case_id=f"case_{rng.bytes(5).hex()}",
            customer_id=cust_id,
            tenure_days=tenure_days,
            is_cold_start=is_cold_start,
            prior_success_rate=prior_success_rate,
            prior_failure_rate=prior_failure_rate,
            lifetime_value=ltv,
            amount=round(amount, 2),
            method=method,
            failure_reason=reason,
            failure_severity=severity,
            retry_count=retry_count,
            recent_contact_count=recent_contact_count,
            recent_complaints=recent_complaints,
            cancelled=cancelled,
            already_captured=already_captured,
            true_affinity=true_affinity,  # HIDDEN — evaluation/world use only
        ))

    return pd.DataFrame(rows)


if __name__ == "__main__":
    df = generate_dataset(2000)
    print(df.head())
    print(df.shape)
