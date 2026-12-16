"""Shared pytest fixtures for isolated DB and FastAPI TestClient."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy.orm import Session

from app.db.models import Base
from app.db.session import build_engine, create_all_tables, get_session_factory


@pytest.fixture()
def db_session() -> Iterator[Session]:
    """Provide an isolated database session (in-memory SQLite by default)."""
    db_url = os.getenv("TEST_DATABASE_URL", "sqlite:///:memory:")
    engine = build_engine(db_url)
    create_all_tables(engine)
    session_factory = get_session_factory(engine)
    session = session_factory()
    try:
        yield session
        session.commit()
    finally:
        session.close()
        if os.getenv("TEST_DATABASE_URL"):
            Base.metadata.drop_all(bind=engine)
        engine.dispose()
