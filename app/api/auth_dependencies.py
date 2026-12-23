"""Authentication dependencies shared by protected API routers."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.api.dependencies import get_app_settings
from app.core.config import Settings
from app.core.policies import SecurityPolicy
from app.db.models import User
from app.db.session import get_db
from app.services.auth_service import decode_access_token

_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> User:
    """Require a valid access JWT and re-check account status on every request."""
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authentication required.")
    signing_key = settings.jwt_signing_key
    if not signing_key or len(signing_key.encode("utf-8")) < 32:
        raise HTTPException(status_code=503, detail="Authentication is not configured.")
    policy: SecurityPolicy = request.app.state.security_policy
    try:
        claims = decode_access_token(credentials.credentials, signing_key, policy)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid access token.") from exc
    user = session.get(User, claims["sub"])
    if user is None or not user.active:
        raise HTTPException(status_code=401, detail="Invalid or inactive account.")
    request.state.access_claims = claims
    return user


def require_normal_user(user: User = Depends(get_current_user)) -> User:
    """Block ordinary API access while the account requires a password change."""
    if user.must_change_password:
        raise HTTPException(
            status_code=403,
            detail="Change the initial password before using the API.",
        )
    return user


def require_superadmin(user: User = Depends(require_normal_user)) -> User:
    """Require an active, fully initialized superadmin account."""
    if user.role != "superadmin":
        raise HTTPException(status_code=403, detail="Superadmin access required.")
    return user
