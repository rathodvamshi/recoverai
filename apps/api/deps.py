"""FastAPI dependencies: request-scoped sessions, model, policy, token gate."""
from __future__ import annotations
import secrets as _secrets

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from recoverai.db.converter import persist_policy_defaults
from recoverai.db.orm import Policy as PolicyRow
from recoverai.services.policy.policy_engine import Policy


def get_session(request: Request):
    session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


def get_model(request: Request):
    return request.app.state.model


def load_policy(session: Session) -> Policy:
    """Policies row -> the decision core's Policy dataclass (no duplication:
    the engine keeps consuming its own type)."""
    row = session.get(PolicyRow, 1)
    if row is None:
        persist_policy_defaults(session)
        row = session.get(PolicyRow, 1)
    return Policy(
        auto_recovery_max_amount=row.auto_recovery_max_amount,
        max_retry_attempts=row.max_retry_attempts,
        max_customer_contacts=row.max_customer_contacts,
        approval_threshold=row.approval_threshold,
        high_risk_severities=tuple(row.high_risk_severities or ()),
        min_cooldown_hours=row.min_cooldown_hours,
    )


def require_token(request: Request, x_api_token: str | None = Header(default=None)) -> None:
    """Active only when RECOVERAI_API_TOKEN is configured."""
    token = request.app.state.settings.api_token
    if token and (x_api_token is None or not _secrets.compare_digest(x_api_token, token)):
        raise HTTPException(status_code=401, detail="invalid or missing X-API-Token")
