"""Shared fixtures: an initialized in-memory database per test."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from recoverai.db.session import get_session_factory, init_db


@pytest.fixture()
def memory_db():
    """(engine, session_factory) on a fresh in-memory SQLite with tables created."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    init_db(engine)
    yield engine, get_session_factory(engine)
