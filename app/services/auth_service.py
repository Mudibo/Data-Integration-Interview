"""Authentication primitives, email delivery, and persisted rate limits."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.policies import SecurityPolicy
from app.db.models import RateLimitEvent


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def password_hasher(policy: SecurityPolicy) -> PasswordHasher:
    """Build the configured Argon2id password hasher."""
    return PasswordHasher(
        time_cost=policy.password_time_cost,
        memory_cost=policy.password_memory_cost,
        parallelism=policy.password_parallelism,
        type=Type.ID,
    )


def hash_password(password: str, policy: SecurityPolicy) -> str:
    """Hash a password with the configured Argon2id work factors."""
    return password_hasher(policy).hash(password)


def verify_password(password: str, stored_hash: str, policy: SecurityPolicy) -> bool:
    """Verify a password without exposing malformed-hash details."""
    try:
        return password_hasher(policy).verify(stored_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def hash_opaque_token(value: str, pepper: str) -> str:
    """HMAC an opaque token so database disclosure does not expose credentials."""
    return hmac.new(pepper.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def create_otp(length: int) -> str:
    """Generate a cryptographically random, fixed-width numeric OTP."""
    return f"{secrets.randbelow(10 ** length):0{length}d}"


def create_access_token(
    user_id: str, must_change_password: bool, key: str, policy: SecurityPolicy
) -> str:
    """Create a short-lived HS256 access token with required identity claims."""
    now = int(datetime.now(timezone.utc).timestamp())
    header = {"alg": policy.jwt_algorithm, "typ": "JWT"}
    payload = {
        "iss": policy.jwt_issuer,
        "aud": policy.jwt_audience,
        "sub": user_id,
        "iat": now,
        "exp": now + policy.jwt_access_lifetime_seconds,
        "jti": secrets.token_urlsafe(16),
        "pwd_change_only": must_change_password,
    }
    encoded_header = _b64encode(json.dumps(header, separators=(",", ":")).encode())
    encoded_payload = _b64encode(json.dumps(payload, separators=(",", ":")).encode())
    signing_input = f"{encoded_header}.{encoded_payload}".encode("ascii")
    signature = hmac.new(key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{encoded_header}.{encoded_payload}.{_b64encode(signature)}"


def decode_access_token(
    token: str, key: str, policy: SecurityPolicy
) -> dict[str, Any]:
    """Verify an HS256 JWT signature, required claims, issuer, audience, and expiry."""
    try:
        encoded_header, encoded_payload, encoded_signature = token.split(".")
        header = json.loads(_b64decode(encoded_header))
        payload = json.loads(_b64decode(encoded_payload))
        signature = _b64decode(encoded_signature)
    except (ValueError, TypeError, binascii.Error, UnicodeDecodeError) as exc:
        raise ValueError("Invalid access token.") from exc
    if not isinstance(header, dict) or header.get("alg") != policy.jwt_algorithm:
        raise ValueError("Invalid access token.")
    expected = hmac.new(
        key.encode("utf-8"),
        f"{encoded_header}.{encoded_payload}".encode("ascii"),
        hashlib.sha256,
    ).digest()
    if not hmac.compare_digest(signature, expected):
        raise ValueError("Invalid access token.")
    now = int(datetime.now(timezone.utc).timestamp())
    if (
        not isinstance(payload, dict)
        or payload.get("iss") != policy.jwt_issuer
        or payload.get("aud") != policy.jwt_audience
        or not isinstance(payload.get("sub"), str)
        or isinstance(payload.get("exp"), bool)
        or not isinstance(payload.get("exp"), int)
        or payload["exp"] <= now
        or isinstance(payload.get("iat"), bool)
        or not isinstance(payload.get("iat"), int)
        or payload["iat"] > now
        or not isinstance(payload.get("jti"), str)
        or not isinstance(payload.get("pwd_change_only"), bool)
    ):
        raise ValueError("Invalid access token.")
    return payload


def utc_now() -> datetime:
    """Return the current timezone-aware UTC time."""
    return datetime.now(timezone.utc)


def is_expired(value: datetime) -> bool:
    """Compare a database timestamp consistently across SQLite and PostgreSQL."""
    normalized = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    return normalized <= utc_now()


def enforce_rate_limit(
    session: Session,
    *,
    category: str,
    subject: str,
    limit: int,
    window_seconds: int,
    pepper: str,
) -> None:
    """Persist an auth rate-limit event and reject subjects over their configured limit."""
    now = utc_now()
    subject_hash = hash_opaque_token(subject, pepper)
    cutoff = now - timedelta(seconds=window_seconds)
    count = session.scalar(
        select(func.count())
        .select_from(RateLimitEvent)
        .where(
            RateLimitEvent.category == category,
            RateLimitEvent.subject_hash == subject_hash,
            RateLimitEvent.created_at >= cutoff,
        )
    ) or 0
    session.add(
        RateLimitEvent(
            category=category,
            subject_hash=subject_hash,
            created_at=now,
        )
    )
    session.commit()
    if count >= limit:
        raise PermissionError("Rate limit exceeded.")


def send_transactional_email(
    *,
    settings: Settings,
    client: httpx.Client | None,
    to: str,
    subject: str,
    text: str,
) -> None:
    """Send one message using Resend without logging credentials or message content."""
    if not settings.resend_api_key or not settings.resend_from:
        raise RuntimeError("Email delivery is not configured.")
    if client is None:
        with httpx.Client(timeout=10.0) as owned_client:
            _post_email(owned_client, settings, to, subject, text)
        return
    _post_email(client, settings, to, subject, text)


def _post_email(
    client: httpx.Client, settings: Settings, to: str, subject: str, text: str
) -> None:
    response = client.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {settings.resend_api_key}"},
        json={"from": settings.resend_from, "to": [to], "subject": subject, "text": text},
    )
    response.raise_for_status()
