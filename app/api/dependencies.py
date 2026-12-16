"""Shared request dependencies for application settings and gateway client."""

from __future__ import annotations

import httpx
from fastapi import Request

from app.core.config import Settings


def get_app_settings(request: Request) -> Settings:
    """Return settings configured on the FastAPI application."""
    return request.app.state.settings


def get_gateway_http_client(request: Request) -> httpx.Client | None:
    """Return the optional injected gateway client used for requests."""
    return request.app.state.gateway_http_client
