"""
Seed a local database with synthetic recovery cases.

Usage (from the project root):
    python -m scripts.seed_db [--n 200] [--seed 7] [--db sqlite:///./recoverai.db]

Creates tables if missing, seeds the singleton policies row from Policy()
defaults, persists n dataset rows as customer+payment+case (+hidden secret),
and prints sanity counts including a join check.
"""
from __future__ import annotations
import argparse

from recoverai.db.converter import persist_dataframe, persist_policy_defaults
from recoverai.db.orm import Customer, Payment, RecoveryCase, SimulationSecret
from recoverai.db.session import get_engine, get_session_factory, init_db
from recoverai.services.simulation.dataset_generator import generate_dataset


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=200)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--db", type=str, default=None,
                        help="database URL; defaults to DATABASE_URL env or sqlite:///./recoverai.db")
    args = parser.parse_args()

    engine = get_engine(args.db)
    init_db(engine)
    factory = get_session_factory(engine)

    df = generate_dataset(args.n, seed=args.seed)
    with factory() as session:
        persist_policy_defaults(session)
        persist_dataframe(session, df)

        cases = session.query(RecoveryCase).count()
        payments = session.query(Payment).count()
        customers = session.query(Customer).count()
        secrets = session.query(SimulationSecret).count()
        joined = (
            session.query(RecoveryCase)
            .join(Payment, RecoveryCase.payment_id == Payment.payment_id)
            .join(Customer, RecoveryCase.customer_id == Customer.customer_id)
            .filter(Payment.amount == RecoveryCase.amount_at_risk)
            .count()
        )
        print(f"seeded: {cases} cases / {payments} payments / {customers} customers "
              f"/ {secrets} hidden-affinity rows")
        print(f"join check (case<->payment<->customer, amount consistent): {joined}/{cases}")


if __name__ == "__main__":
    main()
