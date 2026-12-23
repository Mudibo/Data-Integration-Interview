"""Safety and idempotency tests for the synthetic demo data seed command."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.db.models import Run
from app.db.session import (
    build_engine,
    create_all_tables,
    database_urls_target_same_database,
    get_session_factory,
)
from scripts.seed_demo_data import (
    DemoSeedConfigurationError,
    _demo_schema_is_ready,
    get_demo_database_url,
    main,
    seed_demo_data,
)


def test_demo_seed_requires_explicit_distinct_database_urls() -> None:
    with pytest.raises(DemoSeedConfigurationError, match="DEMO_DATABASE_URL is required"):
        get_demo_database_url(
            Settings(_env_file=None, database_url="sqlite:///main.sqlite")
        )

    with pytest.raises(DemoSeedConfigurationError, match="same database"):
        get_demo_database_url(
            Settings(
                _env_file=None,
                database_url="sqlite:///./main.sqlite",
                demo_database_url="sqlite:///main.sqlite",
            )
        )


def test_database_target_guard_matches_direct_and_pooler_urls_for_same_supabase_project() -> None:
    direct_url = (
        "postgresql+psycopg://postgres:secret@db.project123.supabase.co:5432/postgres"
    )
    pooler_url = (
        "postgresql+psycopg://postgres.project123:secret@"
        "aws-0-us-east-1.pooler.supabase.com:6543/postgres"
    )

    assert database_urls_target_same_database(direct_url, pooler_url)


def test_demo_seed_is_deterministic_and_idempotent() -> None:
    engine = build_engine("sqlite:///:memory:")
    create_all_tables(engine)
    session_factory = get_session_factory(engine)
    with session_factory() as session:
        assert _demo_schema_is_ready(engine)
        assert seed_demo_data(session, run_count=8) == 8
    with session_factory() as session:
        assert seed_demo_data(session, run_count=8) == 0
        seeded_runs = session.query(Run).filter(Run.is_demo.is_(True)).all()

    engine.dispose()
    assert len(seeded_runs) == 8
    assert {run.id for run in seeded_runs} == {
        f"demo-run-{index:05d}" for index in range(8)
    }
    assert {run.filename for run in seeded_runs} == {
        f"synthetic-payroll-{index:05d}.csv" for index in range(8)
    }


def test_demo_seed_refuses_to_claim_an_existing_non_demo_run() -> None:
    engine = build_engine("sqlite:///:memory:")
    create_all_tables(engine)
    session_factory = get_session_factory(engine)
    with session_factory() as session:
        session.add(
            Run(
                id="demo-run-00000",
                filename="operational.csv",
                file_hash="existing",
                status="completed",
            )
        )
        session.commit()

        with pytest.raises(DemoSeedConfigurationError, match="outside the expected demo seed"):
            seed_demo_data(session, run_count=1)
    engine.dispose()


def test_seed_command_requires_explicit_confirmation() -> None:
    with pytest.raises(SystemExit) as error:
        main([])

    assert error.value.code == 2
