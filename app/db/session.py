"""SQLAlchemy engine and session management."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request, status
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.db.models import Base


def is_sqlite_url(database_url: str) -> bool:
    """Return True when the database URL targets SQLite."""
    return database_url.strip().lower().startswith("sqlite")


def database_urls_target_same_database(first_url: str, second_url: str) -> bool:
    """Compare database targets without considering credentials or URL options."""
    first = make_url(first_url)
    second = make_url(second_url)
    if first.get_backend_name() != second.get_backend_name():
        return False

    first_project_ref = _supabase_project_ref(first)
    second_project_ref = _supabase_project_ref(second)
    if first_project_ref is not None and second_project_ref is not None:
        return first_project_ref == second_project_ref

    if first.get_backend_name() == "sqlite":
        first_path = first.database
        second_path = second.database
        if first_path in (None, ":memory:") or second_path in (None, ":memory:"):
            return first_path == second_path and first_url == second_url
        return Path(first_path).resolve() == Path(second_path).resolve()

    return (
        first.host,
        first.username,
        first.database,
    ) == (
        second.host,
        second.username,
        second.database,
    )


def _supabase_project_ref(database_url: URL) -> str | None:
    """Extract a Supabase project reference from a direct or pooler URL."""
    host = (database_url.host or "").lower()
    if host.startswith("db.") and host.endswith(".supabase.co"):
        return host[3 : -len(".supabase.co")]
    username = database_url.username or ""
    if host.endswith(".pooler.supabase.com") and username.startswith("postgres."):
        return username.partition(".")[2]
    return None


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


def get_demo_db(request: Request) -> Iterator[Session]:
    """Yield a session for the explicitly configured synthetic demo database."""
    session_factory: sessionmaker[Session] | None = getattr(
        request.app.state, "demo_session_factory", None
    )
    if session_factory is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The public demo is not configured.",
        )

    session = session_factory()
    try:
        yield session
    finally:
        session.close()
