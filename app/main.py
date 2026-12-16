"""FastAPI application entrypoint and router registration."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Iterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.dashboard import router as dashboard_router
from app.api.employees import router as employees_router
from app.api.runs import router as runs_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import build_engine, get_db, get_session_factory

logger = get_logger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    session_factory: sessionmaker[Session] | None = None,
    http_client: httpx.Client | None = None,
) -> FastAPI:
    """Create the API app with optional settings and testable service dependencies."""
    active_settings = settings if settings is not None else get_settings()
    owned_engine: Engine | None = None
    active_session_factory = session_factory
    if active_session_factory is None and settings is not None:
        owned_engine = build_engine(active_settings.database_url)
        active_session_factory = get_session_factory(owned_engine)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
        configure_logging(active_settings.log_level)
        logger.info("Application starting", extra={"application": application.title})
        try:
            yield
        finally:
            logger.info("Application stopping")
            if owned_engine is not None:
                owned_engine.dispose()

    application = FastAPI(
        title="Etaxfiler Data Integration API",
        description="Payroll ingestion, PAYE calculation, and gateway submission.",
        version="1.0.0",
        lifespan=lifespan,
    )
    application.state.settings = active_settings
    application.state.gateway_http_client = http_client
    application.include_router(runs_router)
    application.include_router(employees_router)
    application.include_router(dashboard_router)

    if active_session_factory is not None:
        def override_get_db() -> Iterator[Session]:
            session = active_session_factory()
            try:
                yield session
            finally:
                session.close()

        application.dependency_overrides[get_db] = override_get_db

    return application


app = create_app()
