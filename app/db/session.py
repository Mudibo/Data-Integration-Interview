"""SQLAlchemy engine and session management."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.db.models import Base


def is_sqlite_url(database_url: str) -> bool:
    """Return True when the database URL targets SQLite."""
    return database_url.strip().lower().startswith("sqlite")


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    """Enforce SQLite foreign key constraints on every new connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def build_engine(database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy Engine for PostgreSQL or SQLite."""
    target_url = database_url if database_url is not None else get_settings().database_url

    if is_sqlite_url(target_url):
        connect_args = {"check_same_thread": False}
        kwargs: dict[str, Any] = {"connect_args": connect_args}
        if target_url.endswith(":memory:"):
            kwargs["poolclass"] = StaticPool
        engine = create_engine(target_url, **kwargs)
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
        return engine

    return create_engine(target_url, pool_pre_ping=True)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return the cached default SQLAlchemy Engine."""
    return build_engine()


def get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    """Build a SQLAlchemy sessionmaker bound to the given or default engine."""
    target_engine = engine if engine is not None else get_engine()
    return sessionmaker(bind=target_engine, autocommit=False, autoflush=False, expire_on_commit=False)


def create_all_tables(engine: Engine | None = None) -> None:
    """Create ORM tables directly (intended for isolated local SQLite tests)."""
    target_engine = engine if engine is not None else get_engine()
    Base.metadata.create_all(bind=target_engine)


def get_db() -> Iterator[Session]:
    """Yield a database session for FastAPI request handling."""
    session_factory = get_session_factory()
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
