"""FastAPI application entrypoint and router registration."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Iterator
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.auth import router as auth_router
from app.api.dashboard import router as dashboard_router
from app.api.demo import router as demo_router
from app.api.employees import router as employees_router
from app.api.runs import router as runs_router
from app.core.config import Settings, get_settings, load_tax_rules
from app.core.logging import configure_logging, get_logger
from app.core.policies import load_processing_policy, load_security_policy
from app.db.session import (
    build_engine,
    database_urls_target_same_database,
    get_db,
    get_session_factory,
)

logger = get_logger(__name__)


def _validate_http_url(value: str, *, origin_only: bool = False) -> None:
    parsed = urlsplit(value)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or parsed.query
        or (origin_only and parsed.path not in {"", "/"})
    ):
        raise ValueError("Invalid HTTP(S) URL configuration.")
    if parsed.scheme != "https" and parsed.hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        raise ValueError("Non-local configured URLs must use HTTPS.")


def create_app(
    settings: Settings | None = None,
    *,
    session_factory: sessionmaker[Session] | None = None,
    demo_session_factory: sessionmaker[Session] | None = None,
    http_client: httpx.Client | None = None,
    email_http_client: httpx.Client | None = None,
) -> FastAPI:
    """Create the API app with optional settings and testable service dependencies."""
    active_settings = settings if settings is not None else get_settings()
    processing_policy = load_processing_policy(active_settings)
    security_policy = load_security_policy(active_settings)
    load_tax_rules(active_settings.tax_rules_path)
    if settings is None:
        active_settings.batch_size = processing_policy.batch_size
        active_settings.max_gateway_retries = processing_policy.max_retries
    if active_settings.app_base_url:
        _validate_http_url(active_settings.app_base_url)
    owned_engine: Engine | None = None
    owned_demo_engine: Engine | None = None
    active_session_factory = session_factory
    if active_session_factory is None and settings is not None:
        owned_engine = build_engine(active_settings.database_url)
        active_session_factory = get_session_factory(owned_engine)
    active_demo_session_factory = demo_session_factory
    if active_settings.demo_database_url:
        if database_urls_target_same_database(
            active_settings.database_url, active_settings.demo_database_url
        ):
            raise ValueError(
                "DEMO_DATABASE_URL must target a database separate from DATABASE_URL."
            )
        if active_demo_session_factory is None:
            owned_demo_engine = build_engine(active_settings.demo_database_url)
            active_demo_session_factory = get_session_factory(owned_demo_engine)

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
            if owned_demo_engine is not None:
                owned_demo_engine.dispose()

    application = FastAPI(
        title="Etaxfiler Data Integration API",
        description="Payroll ingestion, PAYE calculation, and gateway submission.",
        version="1.0.0",
        lifespan=lifespan,
    )

    @application.middleware("http")
    async def strip_trailing_slash(request: Request, call_next):
        path = request.scope["path"]
        if len(path) > 1 and path.endswith("/"):
            request.scope["path"] = path.rstrip("/")
        return await call_next(request)

    application.state.settings = active_settings
    application.state.demo_session_factory = active_demo_session_factory
    application.state.gateway_http_client = http_client
    application.state.email_http_client = email_http_client
    application.state.processing_policy = processing_policy
    application.state.security_policy = security_policy
    allowed_origins = [
        value.strip().rstrip("/")
        for value in active_settings.allowed_frontend_origins.split(",")
        if value.strip()
    ]
    for origin in allowed_origins:
        _validate_http_url(origin, origin_only=True)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    application.include_router(auth_router)
    application.include_router(demo_router)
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
