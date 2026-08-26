from __future__ import annotations
from fastapi import APIRouter, Depends, Request
from sqlalchemy import text

from apps.api.deps import get_session
from apps.api.schemas import HealthOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
def health(request: Request, session: Session = Depends(get_session)) -> HealthOut:
    db_ok = session.execute(text("SELECT 1")).scalar() == 1
    return HealthOut(
        status="ok" if db_ok else "degraded",
        model_loaded=request.app.state.model is not None,
        database="ok" if db_ok else "error",
    )
