from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from apps.api.deps import get_session
from apps.api.schemas import SeedOut, SeedRequest
from recoverai.db.converter import persist_dataframe, persist_policy_defaults
from recoverai.services.simulation.dataset_generator import generate_dataset

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/seed", response_model=SeedOut)
def seed(body: SeedRequest, session: Session = Depends(get_session)) -> SeedOut:
    """Load synthetic cases into the database (demo/dev convenience).

    Deterministic per (n, seed), so seeding the same pair twice collides on
    case_id -> 409 rather than silently duplicating.
    """
    persist_policy_defaults(session)
    try:
        count = persist_dataframe(session, generate_dataset(body.n, seed=body.seed))
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="cases with these ids already exist - seed a different seed or reset the database",
        ) from exc
    return SeedOut(seeded=count, message=f"persisted {count} cases (seed={body.seed})")
