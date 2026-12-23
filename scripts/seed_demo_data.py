"""Seed deterministic, non-identifying public demo run summaries."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from typing import Sequence

from sqlalchemy import inspect, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import GatewayBatch, Run
from app.db.session import (
    build_engine,
    database_urls_target_same_database,
    get_session_factory,
)

DEMO_RUN_COUNT = 5000
_START_DATE = datetime(2026, 1, 1, tzinfo=timezone.utc)


class DemoSeedConfigurationError(ValueError):
    """The demo target or existing demo seed state is invalid."""


def get_demo_database_url(settings: Settings) -> str:
    """Return the configured demo database URL, refusing operational targets."""
    demo_database_url = (settings.demo_database_url or "").strip()
    if not demo_database_url:
        raise DemoSeedConfigurationError(
            "DEMO_DATABASE_URL is required; refusing to use DATABASE_URL."
        )
    if database_urls_target_same_database(
        settings.database_url, demo_database_url
    ):
        raise DemoSeedConfigurationError(
            "DEMO_DATABASE_URL points to the same database as DATABASE_URL."
        )
    return demo_database_url


def _demo_run(index: int) -> Run:
    status = (
        "failed"
        if index % 20 == 19
        else "partial_submission"
        if index % 20 in {16, 17, 18}
        else "completed"
    )
    rows_read = 80 + index % 120
    rows_rejected = index % 7
    duplicates_dropped = index % 3
    conflicts = index % 2
    rows_loaded = rows_read - rows_rejected - duplicates_dropped - conflicts
    created_at = _START_DATE + timedelta(
        days=index % 365,
        hours=index % 24,
    )
    return Run(
        id=f"demo-run-{index:05d}",
        filename=f"synthetic-payroll-{index:05d}.csv",
        file_hash=f"synthetic-demo-{index:05d}",
        status=status,
        rows_read=rows_read,
        rows_loaded=rows_loaded,
        rows_rejected=rows_rejected,
        duplicates_dropped=duplicates_dropped,
        conflicts=conflicts,
        is_demo=True,
        created_at=created_at,
        completed_at=created_at + timedelta(minutes=2),
    )


def seed_demo_data(session: Session, *, run_count: int = DEMO_RUN_COUNT) -> int:
    """Insert missing deterministic demo rows without changing existing records."""
    if run_count < 1:
        raise ValueError("run_count must be positive.")

    expected_runs = [_demo_run(index) for index in range(run_count)]
    expected_by_id = {run.id: run for run in expected_runs}
    existing_rows = session.scalars(
        select(Run).where(Run.id.in_(expected_by_id))
    )
    existing_by_id = {run.id: run for run in existing_rows}

    for run_id, existing in existing_by_id.items():
        expected = expected_by_id[run_id]
        if not existing.is_demo or existing.filename != expected.filename:
            raise DemoSeedConfigurationError(
                f"Run ID {run_id} already exists outside the expected demo seed."
            )

    missing_runs = [
        run for run in expected_runs if run.id not in existing_by_id
    ]
    for run in missing_runs:
        index = int(run.id.rsplit("-", 1)[1])
        receipt_status = "failed" if run.status == "failed" else "submitted"
        rejected_count = 2 if run.status == "partial_submission" else 0
        accepted_count = (
            0 if run.status == "failed" else run.rows_loaded - rejected_count
        )
        session.add(run)
        session.add(
            GatewayBatch(
                run_id=run.id,
                batch_index=0,
                idempotency_key=f"synthetic-demo-batch-{index:05d}",
                record_count=run.rows_loaded,
                payload={"synthetic_demo": True, "record_count": run.rows_loaded},
                status=receipt_status,
                http_status=503 if receipt_status == "failed" else 200,
                attempts=2 if receipt_status == "failed" else 1,
                receipt=(
                    None
                    if receipt_status == "failed"
                    else f"DEMO-RECEIPT-{index:05d}"
                ),
                accepted_count=accepted_count,
                rejected_count=rejected_count,
                error_message=(
                    "Synthetic gateway failure for demo."
                    if receipt_status == "failed"
                    else None
                ),
                created_at=run.created_at,
                updated_at=run.completed_at,
            )
        )

    if missing_runs:
        session.commit()
    return len(missing_runs)


def _demo_schema_is_ready(engine: Engine) -> bool:
    """Check that the demo migrations exist without creating or changing schema."""
    inspector = inspect(engine)
    schema = "public" if engine.dialect.name == "postgresql" else None
    if not inspector.has_table("runs", schema=schema):
        return False
    if not inspector.has_table("gateway_batches", schema=schema):
        return False
    columns = {column["name"] for column in inspector.get_columns("runs", schema=schema)}
    return "is_demo" in columns


def main(argv: Sequence[str] | None = None) -> int:
    """Seed the explicitly configured demo project after its migrations."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--confirm-demo-target",
        action="store_true",
        required=True,
        help="confirm that DEMO_DATABASE_URL points to the isolated demo database",
    )
    parser.parse_args(argv)

    try:
        settings = get_settings()
        demo_database_url = get_demo_database_url(settings)
    except (DemoSeedConfigurationError, ValueError) as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    engine = build_engine(demo_database_url)
    try:
        if not _demo_schema_is_ready(engine):
            print(
                "The demo schema is not ready. Apply all database migrations to "
                "the demo project before seeding it.",
                file=sys.stderr,
            )
            return 1
        with get_session_factory(engine)() as session:
            inserted = seed_demo_data(session)
        if inserted:
            print(f"Seeded {inserted} deterministic synthetic demo runs.")
        else:
            print("The deterministic synthetic demo dataset is already seeded.")
        return 0
    except (DemoSeedConfigurationError, OperationalError) as exc:
        print(f"Demo seed failed: {exc}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
