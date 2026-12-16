"""Tests for SQLAlchemy ORM models, session helpers, and repository functions."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.repositories import (
    create_gateway_batch,
    create_run,
    get_batches_for_run,
    get_employee_records,
    get_exceptions_for_run,
    get_existing_records_by_keys,
    get_gateway_rejections_for_run,
    get_pending_or_failed_batches,
    get_run_by_id,
    insert_exceptions,
    insert_gateway_rejections,
    insert_payroll_records,
    list_runs,
    update_gateway_batch,
    update_run_counts_and_status,
)
from app.db.session import is_sqlite_url


def test_is_sqlite_url() -> None:
    """Verify SQLite vs PostgreSQL URL detection."""
    assert is_sqlite_url("sqlite:///:memory:") is True
    assert is_sqlite_url("postgresql+psycopg://user:pw@host:5432/db") is False


def test_create_and_update_run(db_session: Session) -> None:
    """Verify run creation, count updates, and run listing."""
    run = create_run(db_session, run_id="run-001", filename="payroll.csv", file_hash="abc123")
    assert run.status == "processing"

    updated = update_run_counts_and_status(
        db_session,
        "run-001",
        status="completed",
        rows_read=64,
        rows_loaded=47,
        rows_rejected=11,
        duplicates_dropped=2,
        conflicts=4,
    )
    assert updated.rows_loaded == 47
    assert updated.completed_at is not None

    fetched = get_run_by_id(db_session, "run-001")
    assert fetched is not None
    assert fetched.filename == "payroll.csv"
    assert len(list_runs(db_session)) == 1


def test_payroll_records_unique_constraint_and_lookup(db_session: Session) -> None:
    """Verify (kra_pin, period) uniqueness and batch key lookup."""
    create_run(db_session, run_id="run-001", filename="payroll.csv", file_hash="abc123")
    sample_record = {
        "run_id": "run-001",
        "employee_id": "E113",
        "full_name": "Joseph Mwangi",
        "kra_pin": "P126478448V",
        "period": "2026-08",
        "department": "HR",
        "payment_date": "2026-08-28",
        "gross_salary": Decimal("85000.00"),
        "nssf": Decimal("4320.00"),
        "shif": Decimal("2337.50"),
        "housing_levy": Decimal("1275.00"),
        "taxable_pay": Decimal("77067.50"),
        "tax_before_relief": Decimal("17903.60"),
        "personal_relief": Decimal("2400.00"),
        "paye": Decimal("15503.60"),
    }
    insert_payroll_records(db_session, [sample_record])

    existing = get_existing_records_by_keys(
        db_session, [("P126478448V", "2026-08"), ("A000000000B", "2026-09")]
    )
    assert ("P126478448V", "2026-08") in existing
    assert existing[("P126478448V", "2026-08")].paye == Decimal("15503.60")
    assert len(get_employee_records(db_session, "P126478448V")) == 1

    with pytest.raises(IntegrityError):
        insert_payroll_records(db_session, [sample_record])
    db_session.rollback()


def test_exceptions_filtering(db_session: Session) -> None:
    """Verify exceptions query excludes duplicates by default and includes when requested."""
    create_run(db_session, run_id="run-002", filename="payroll.csv", file_hash="def456")
    insert_exceptions(
        db_session,
        [
            {
                "run_id": "run-002",
                "line_number": 4,
                "exception_type": "rejected",
                "kra_pin": "A12345678",
                "period": "2026-10",
                "gross_salary": "48000",
                "reason": "Invalid KRA PIN",
                "raw_row": {"employee_id": "E100"},
            },
            {
                "run_id": "run-002",
                "line_number": 42,
                "exception_type": "conflict",
                "kra_pin": "P126478448V",
                "period": "2026-09",
                "gross_salary": "85000",
                "reason": "Conflicting salaries in file",
                "raw_row": {"employee_id": "E113"},
            },
            {
                "run_id": "run-002",
                "line_number": 62,
                "exception_type": "duplicate",
                "kra_pin": "A258409929U",
                "period": "2026-10",
                "gross_salary": "35000",
                "reason": "Duplicate row in file",
                "raw_row": {"employee_id": "E106"},
            },
        ],
    )

    default_exceptions = get_exceptions_for_run(db_session, "run-002")
    assert [exc.exception_type for exc in default_exceptions] == ["rejected", "conflict"]

    all_exceptions = get_exceptions_for_run(db_session, "run-002", include_duplicates=True)
    assert len(all_exceptions) == 3


def test_gateway_batch_and_rejection_lifecycle(db_session: Session) -> None:
    """Verify gateway batch state transitions and per-record rejection persistence."""
    create_run(db_session, run_id="run-003", filename="payroll.csv", file_hash="ghi789")
    batch_1 = create_gateway_batch(
        db_session,
        run_id="run-003",
        batch_index=0,
        idempotency_key="run-003-batch-0",
        payload={"records": [{"kra_pin": "A347712782A", "period": "2026-08", "paye": "5000.00"}]},
        record_count=1,
    )
    batch_2 = create_gateway_batch(
        db_session,
        run_id="run-003",
        batch_index=1,
        idempotency_key="run-003-batch-1",
        payload={"records": [{"kra_pin": "P698935572H", "period": "2026-08", "paye": "100.00"}]},
        record_count=1,
    )

    update_gateway_batch(
        db_session,
        batch_1.id,
        status="submitted",
        attempts=2,
        http_status=200,
        receipt="RCPT-00001",
        replayed=False,
        accepted_count=1,
        rejected_count=0,
    )
    update_gateway_batch(
        db_session,
        batch_2.id,
        status="failed",
        attempts=5,
        http_status=503,
        error_message="Gateway unavailable",
    )
    insert_gateway_rejections(
        db_session,
        [
            {
                "batch_id": batch_1.id,
                "run_id": "run-003",
                "record_index": 0,
                "kra_pin": "A347712782A",
                "period": "2026-08",
                "reason": "test rejection",
            }
        ],
    )

    assert len(get_batches_for_run(db_session, "run-003")) == 2
    pending_or_failed = get_pending_or_failed_batches(db_session, "run-003")
    assert [b.id for b in pending_or_failed] == [batch_2.id]
    assert len(get_gateway_rejections_for_run(db_session, "run-003")) == 1
