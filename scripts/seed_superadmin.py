"""Create the first superadmin account after database migrations are applied."""

from __future__ import annotations

import re
import sys
import uuid

from sqlalchemy import inspect, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.policies import SecurityPolicy, load_security_policy
from app.db.models import User
from app.db.session import build_engine, get_session_factory
from app.services.auth_service import hash_password

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_MIN_PASSWORD_LENGTH = 12
_MAX_PASSWORD_LENGTH = 1024


class SeedConfigurationError(ValueError):
    """Bootstrap credentials or existing administrator state is invalid."""


def get_bootstrap_credentials(settings: Settings) -> tuple[str, str]:
    """Read and validate bootstrap credentials without exposing their values."""
    email = (settings.bootstrap_superadmin_email or "").strip().lower()
    password = settings.bootstrap_superadmin_password or ""
    if not email:
        raise SeedConfigurationError(
            "BOOTSTRAP_SUPERADMIN_EMAIL is required in the environment or .env."
        )
    if not _EMAIL_RE.fullmatch(email):
        raise SeedConfigurationError(
            "BOOTSTRAP_SUPERADMIN_EMAIL must be a valid email address."
        )
    if not password or password.isspace():
        raise SeedConfigurationError(
            "BOOTSTRAP_SUPERADMIN_PASSWORD is required in the environment or .env."
        )
    if not _MIN_PASSWORD_LENGTH <= len(password) <= _MAX_PASSWORD_LENGTH:
        raise SeedConfigurationError(
            "BOOTSTRAP_SUPERADMIN_PASSWORD must be between 12 and 1024 characters."
        )
    return email, password


def seed_superadmin(
    session: Session,
    *,
    email: str,
    password: str,
    policy: SecurityPolicy,
) -> tuple[User, bool]:
    """Create one forced-password-change superadmin, or safely no-op on reruns."""
    normalized_email = email.strip().lower()
    if not _EMAIL_RE.fullmatch(normalized_email):
        raise SeedConfigurationError("Bootstrap email must be a valid email address.")
    if (
        not password
        or password.isspace()
        or not _MIN_PASSWORD_LENGTH <= len(password) <= _MAX_PASSWORD_LENGTH
    ):
        raise SeedConfigurationError(
            "Bootstrap password must be between 12 and 1024 characters."
        )

    with session.begin():
        existing = session.scalar(select(User).where(User.email == normalized_email))
        if existing is not None:
            if existing.role != "superadmin":
                raise SeedConfigurationError(
                    "The bootstrap email already belongs to a non-superadmin account; "
                    "refusing to change its role."
                )
            return existing, False

        another_superadmin = session.scalar(
            select(User.id).where(User.role == "superadmin").limit(1)
        )
        if another_superadmin is not None:
            raise SeedConfigurationError(
                "A superadmin account already exists with a different email; "
                "refusing to create another."
            )

        user = User(
            id=str(uuid.uuid4()),
            email=normalized_email,
            password_hash=hash_password(password, policy),
            role="superadmin",
            active=True,
            must_change_password=True,
        )
        session.add(user)
        session.flush()
    return user, True


def _users_table_exists(engine: Engine) -> bool:
    """Check that the auth migration has created users without creating any tables."""
    inspector = inspect(engine)
    schema = "public" if engine.dialect.name == "postgresql" else None
    return inspector.has_table("users", schema=schema)


def main() -> int:
    """Run the one-off seed command using settings from the environment or `.env`."""
    try:
        settings = get_settings()
        email, password = get_bootstrap_credentials(settings)
        policy = load_security_policy(settings)
    except (SeedConfigurationError, FileNotFoundError, ValueError) as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    engine = build_engine(settings.database_url)
    try:
        if not _users_table_exists(engine):
            print(
                "The users table is missing. Apply the database migrations before "
                "running this seed script.",
                file=sys.stderr,
            )
            return 1

        session_factory = get_session_factory(engine)
        with session_factory() as session:
            user, created = seed_superadmin(
                session,
                email=email,
                password=password,
                policy=policy,
            )
        if created:
            print(
                f"Created the initial superadmin account ({user.email}). "
                "A password change is required before normal API access."
            )
        else:
            print(
                f"Superadmin account ({user.email}) already exists; no changes made."
            )
        return 0
    except OperationalError:
        print(
            "Could not connect to the configured database. Check DATABASE_URL, "
            "database availability, and network access.",
            file=sys.stderr,
        )
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
