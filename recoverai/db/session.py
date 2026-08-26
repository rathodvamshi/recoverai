"""
Engine/session factory. DATABASE_URL wins over defaults; plain SQLite is the
zero-config path for local dev and demos (`sqlite:///./recoverai.db`).
Swapping to Postgres later is a URL change - nothing above this layer cares.
"""
from __future__ import annotations
import os

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

DEFAULT_DATABASE_URL = "sqlite:///./recoverai.db"


def get_engine(database_url: str | None = None) -> Engine:
    url = database_url or os.environ.get("DATABASE_URL") or DEFAULT_DATABASE_URL
    kwargs: dict = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


def get_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def init_db(engine: Engine) -> None:
    """Create all tables if they don't exist (dev/demo convenience)."""
    from recoverai.db.orm import Base  # local import: keeps metadata import cheap

    Base.metadata.create_all(engine)
    from recoverai.db.migrations import migrate
    migrate(engine)
