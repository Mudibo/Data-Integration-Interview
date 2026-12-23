"""Tests for the explicit, idempotent initial-superadmin seed command."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

import scripts.seed_superadmin as seed_script
from app.core.config import Settings
from app.core.policies import load_security_policy
from app.db.models import User
from app.db.session import build_engine, create_all_tables, get_session_factory
from app.services.auth_service import verify_password

_PASSWORD = "a strong bootstrap password"


@pytest.mark.parametrize(
    ("email", "password", "error"),
    [
        (None, _PASSWORD, "BOOTSTRAP_SUPERADMIN_EMAIL is required"),
        ("admin@example.test", None, "BOOTSTRAP_SUPERADMIN_PASSWORD is required"),
    ],
)
def test_bootstrap_credentials_require_both_values(
    email: str | None, password: str | None, error: str
) -> None:
    settings = Settings(
        _env_file=None,
        bootstrap_superadmin_email=email,
        bootstrap_superadmin_password=password,
    )
    with pytest.raises(ValueError, match=error):
        seed_script.get_bootstrap_credentials(settings)


def test_bootstrap_credentials_load_from_dotenv_and_normalize_email(
    tmp_path: Path,
) -> None:
    env_file = tmp_path / "seed.env"
    env_file.write_text(
        f"BOOTSTRAP_SUPERADMIN_EMAIL=  ADMIN@Example.com \n"
        f"BOOTSTRAP_SUPERADMIN_PASSWORD={_PASSWORD}\n",
        encoding="utf-8",
    )
    settings = Settings(_env_file=env_file)
    assert seed_script.get_bootstrap_credentials(settings) == (
        "admin@example.com",
        _PASSWORD,
    )


def test_seed_creates_argon2id_superadmin_and_reruns_without_overwriting(
    db_session: Session,
) -> None:
    policy = load_security_policy(Settings(_env_file=None))
    user, created = seed_script.seed_superadmin(
        db_session,
        email="ADMIN@example.test",
        password=_PASSWORD,
        policy=policy,
    )

    assert created is True
    assert user.email == "admin@example.test"
    assert user.role == "superadmin"
    assert user.active is True
    assert user.must_change_password is True
    assert user.password_hash.startswith("$argon2id$")
    assert verify_password(_PASSWORD, user.password_hash, policy)

    original_hash = user.password_hash
    user.must_change_password = False
    db_session.commit()
    existing, created_again = seed_script.seed_superadmin(
        db_session,
        email="admin@example.test",
        password="a different bootstrap password",
        policy=policy,
    )
    assert created_again is False
    assert existing.id == user.id
    assert existing.password_hash == original_hash
    assert existing.must_change_password is False
    assert len(list(db_session.scalars(select(User)))) == 1


@pytest.mark.parametrize(
    ("existing_role", "requested_email", "expected_error"),
    [
        ("payroll_admin", "same@example.test", "refusing to change its role"),
        ("superadmin", "different@example.test", "refusing to create another"),
    ],
)
def test_seed_refuses_role_escalation_or_second_superadmin(
    db_session: Session,
    existing_role: str,
    requested_email: str,
    expected_error: str,
) -> None:
    db_session.add(
        User(
            id="existing-account",
            email="same@example.test",
            password_hash="existing-hash",
            role=existing_role,
        )
    )
    db_session.commit()

    with pytest.raises(ValueError, match=expected_error):
        seed_script.seed_superadmin(
            db_session,
            email=requested_email,
            password=_PASSWORD,
            policy=load_security_policy(Settings(_env_file=None)),
        )
    assert len(list(db_session.scalars(select(User)))) == 1


def test_seed_command_requires_migrations_and_does_not_create_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database_path = tmp_path / "unmigrated.sqlite"
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{database_path}",
        bootstrap_superadmin_email="admin@example.test",
        bootstrap_superadmin_password=_PASSWORD,
    )
    monkeypatch.setattr(seed_script, "get_settings", lambda: settings)

    assert seed_script.main() == 1
    assert "Apply the database migrations" in capsys.readouterr().err
    engine = build_engine(settings.database_url)
    try:
        assert not inspect(engine).has_table("users")
    finally:
        engine.dispose()


def test_seed_command_creates_user_only_when_explicitly_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    database_path = tmp_path / "migrated.sqlite"
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{database_path}",
        bootstrap_superadmin_email="admin@example.test",
        bootstrap_superadmin_password=_PASSWORD,
    )
    initial_engine = build_engine(settings.database_url)
    create_all_tables(initial_engine)
    initial_engine.dispose()
    monkeypatch.setattr(seed_script, "get_settings", lambda: settings)

    assert seed_script.main() == 0
    first_output = capsys.readouterr().out
    assert "Created the initial superadmin account" in first_output
    assert _PASSWORD not in first_output
    assert seed_script.main() == 0
    assert "already exists; no changes made" in capsys.readouterr().out

    verification_engine = build_engine(settings.database_url)
    try:
        session_factory = get_session_factory(verification_engine)
        with session_factory() as session:
            user = session.scalar(select(User).where(User.email == "admin@example.test"))
            assert user is not None
            assert user.role == "superadmin"
            assert user.must_change_password is True
            assert verify_password(_PASSWORD, user.password_hash, load_security_policy(settings))
    finally:
        verification_engine.dispose()
