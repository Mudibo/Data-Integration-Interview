"""Single-purpose database repository functions."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.orm import Session

from app.db.models import (
    GatewayBatch,
    GatewayRejection,
    DraftRow,
    PayrollRecord,
    Run,
    RunException,
    utc_now,
)


def create_run(session: Session, run_id: str, filename: str, file_hash: str) -> Run:
    """Persist a new pipeline run in processing state."""
    run = Run(
        id=run_id,
        filename=filename,
        file_hash=file_hash,
        status="processing",
    )
    session.add(run)
    session.flush()
    return run


def update_run_counts_and_status(
    session: Session,
    run_id: str,
    *,
    status: str,
    rows_read: int,
    rows_loaded: int,
    rows_rejected: int,
    duplicates_dropped: int,
    conflicts: int,
    completed_at: datetime | None = None,
) -> Run:
    """Update run summary counts and completion status."""
    run = get_run_by_id(session, run_id)
    if run is None:
        raise ValueError(f"Run not found: {run_id}")

    run.status = status
    run.rows_read = rows_read
    run.rows_loaded = rows_loaded
    run.rows_rejected = rows_rejected
    run.duplicates_dropped = duplicates_dropped
    run.conflicts = conflicts
    run.completed_at = completed_at or utc_now()
    session.flush()
    return run


def get_run_by_id(session: Session, run_id: str) -> Run | None:
    """Fetch a single run by its primary identifier."""
    return session.get(Run, run_id)


def _run_filters(search: str | None, status: str | None) -> list[Any]:
    filters: list[Any] = [Run.deleted_at.is_(None), Run.is_demo.is_(False)]
    if status is not None:
        filters.append(Run.status == status)
    if search:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        matching_record = (
            select(PayrollRecord.id)
            .where(
                PayrollRecord.run_id == Run.id,
                or_(
                    PayrollRecord.employee_id.ilike(pattern, escape="\\"),
                    PayrollRecord.full_name.ilike(pattern, escape="\\"),
                    PayrollRecord.kra_pin.ilike(pattern, escape="\\"),
                    PayrollRecord.period.ilike(pattern, escape="\\"),
                ),
            )
            .exists()
        )
        filters.append(
            or_(
                Run.filename.ilike(pattern, escape="\\"),
                Run.id.ilike(pattern, escape="\\"),
                Run.status.ilike(pattern, escape="\\"),
                matching_record,
            )
        )
    return filters


def list_runs(
    session: Session,
    limit: int = 50,
    offset: int = 0,
    *,
    search: str | None = None,
    status: str | None = None,
) -> list[Run]:
    """Return a filtered page of recent pipeline runs ordered newest first."""
    stmt = (
        select(Run)
        .where(*_run_filters(search, status))
        .order_by(Run.created_at.desc(), Run.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(session.scalars(stmt))


def count_runs(
    session: Session, *, search: str | None = None, status: str | None = None
) -> int:
    """Count all non-deleted runs matching the same filters as the page query."""
    stmt = select(func.count()).select_from(Run).where(*_run_filters(search, status))
    return session.scalar(stmt) or 0


def list_draft_rows(session: Session, run_id: str) -> list[DraftRow]:
    """Return persisted editable rows in their stable display order."""
    stmt = (
        select(DraftRow)
        .where(DraftRow.run_id == run_id)
        .order_by(DraftRow.row_order.asc())
    )
    return list(session.scalars(stmt))


def get_existing_records_by_keys(
    session: Session, keys: Sequence[tuple[str, str]]
) -> dict[tuple[str, str], PayrollRecord]:
    """Look up existing payroll records keyed by (kra_pin, period)."""
    unique_keys = list(dict.fromkeys(keys))
    if not unique_keys:
        return {}

    records_by_key: dict[tuple[str, str], PayrollRecord] = {}
    chunk_size = 400
    for start in range(0, len(unique_keys), chunk_size):
        chunk = unique_keys[start : start + chunk_size]
        stmt = (
            select(PayrollRecord)
            .join(Run, Run.id == PayrollRecord.run_id)
            .where(
                tuple_(PayrollRecord.kra_pin, PayrollRecord.period).in_(chunk),
                Run.is_demo.is_(False),
                Run.status != "correction_pending",
            )
            .order_by(Run.created_at.asc(), PayrollRecord.id.asc())
        )
        for record in session.scalars(stmt):
            records_by_key[(record.kra_pin, record.period)] = record
    return records_by_key


def insert_payroll_records(
    session: Session, records: Sequence[dict[str, Any]]
) -> list[PayrollRecord]:
    """Insert newly validated payroll records and return the ORM instances."""
    if not records:
        return []
    orm_rows = [PayrollRecord(**item) for item in records]
    session.add_all(orm_rows)
    session.flush()
    return orm_rows


def insert_exceptions(
    session: Session, exceptions: Sequence[dict[str, Any]]
) -> list[RunException]:
    """Insert rejected, duplicate, or conflicting row records for a run."""
    if not exceptions:
        return []
    orm_rows = [RunException(**item) for item in exceptions]
    session.add_all(orm_rows)
    session.flush()
    return orm_rows


def get_exceptions_for_run(
    session: Session, run_id: str, include_duplicates: bool = False
) -> list[RunException]:
    """Fetch run exceptions ordered by CSV line number."""
    allowed_types = ("rejected", "conflict", "duplicate") if include_duplicates else ("rejected", "conflict")
    stmt = (
        select(RunException)
        .where(
            RunException.run_id == run_id,
            RunException.exception_type.in_(allowed_types),
        )
        .order_by(RunException.line_number.asc(), RunException.id.asc())
    )
    return list(session.scalars(stmt))


def get_employee_records(session: Session, kra_pin: str) -> list[PayrollRecord]:
    """Fetch all clean payroll records for an employee ordered by period."""
    stmt = (
        select(PayrollRecord)
        .join(Run, Run.id == PayrollRecord.run_id)
        .where(PayrollRecord.kra_pin == kra_pin)
        .where(Run.is_demo.is_(False))
        .where(Run.status != "correction_pending")
        .order_by(PayrollRecord.period.asc())
    )
    return list(session.scalars(stmt))


def get_payroll_records_for_run(session: Session, run_id: str) -> list[PayrollRecord]:
    """Fetch payroll records for a run in their original insertion order."""
    stmt = (
        select(PayrollRecord)
        .join(Run, Run.id == PayrollRecord.run_id)
        .where(PayrollRecord.run_id == run_id)
        .where(Run.is_demo.is_(False))
        .order_by(PayrollRecord.id.asc())
    )
    return list(session.scalars(stmt))


def create_gateway_batch(
    session: Session,
    *,
    run_id: str,
    batch_index: int,
    idempotency_key: str,
    payload: dict[str, Any],
    record_count: int,
) -> GatewayBatch:
    """Create a pending gateway batch record before attempting HTTP submission."""
    batch = GatewayBatch(
        run_id=run_id,
        batch_index=batch_index,
        idempotency_key=idempotency_key,
        payload=payload,
        record_count=record_count,
        status="pending",
    )
    session.add(batch)
    session.flush()
    return batch


def update_gateway_batch(
    session: Session,
    batch_id: int,
    *,
    status: str,
    attempts: int,
    http_status: int | None = None,
    receipt: str | None = None,
    replayed: bool = False,
    accepted_count: int = 0,
    rejected_count: int = 0,
    error_message: str | None = None,
) -> GatewayBatch:
    """Update a gateway batch with attempt count, status, receipt, and errors."""
    batch = session.get(GatewayBatch, batch_id)
    if batch is None:
        raise ValueError(f"GatewayBatch not found: {batch_id}")

    batch.status = status
    batch.attempts = attempts
    batch.http_status = http_status
    batch.receipt = receipt
    batch.replayed = replayed
    batch.accepted_count = accepted_count
    batch.rejected_count = rejected_count
    batch.error_message = error_message
    batch.updated_at = utc_now()
    session.flush()
    return batch


def get_batches_for_run(session: Session, run_id: str) -> list[GatewayBatch]:
    """Fetch all gateway batches for a run ordered by batch index."""
    stmt = (
        select(GatewayBatch)
        .where(GatewayBatch.run_id == run_id)
        .order_by(GatewayBatch.batch_index.asc())
    )
    return list(session.scalars(stmt))


def get_pending_or_failed_batches(session: Session, run_id: str) -> list[GatewayBatch]:
    """Fetch batches for a run that still require gateway submission."""
    stmt = (
        select(GatewayBatch)
        .where(
            GatewayBatch.run_id == run_id,
            GatewayBatch.status.in_(("pending", "failed")),
        )
        .order_by(GatewayBatch.batch_index.asc())
    )
    return list(session.scalars(stmt))


def insert_gateway_rejections(
    session: Session, rejections: Sequence[dict[str, Any]]
) -> list[GatewayRejection]:
    """Persist per-record rejections returned by the tax-authority gateway."""
    if not rejections:
        return []
    orm_rows = [GatewayRejection(**item) for item in rejections]
    session.add_all(orm_rows)
    session.flush()
    return orm_rows


def get_gateway_rejections_for_run(
    session: Session, run_id: str
) -> list[GatewayRejection]:
    """Fetch all per-record gateway rejections associated with a run."""
    stmt = (
        select(GatewayRejection)
        .where(GatewayRejection.run_id == run_id)
        .order_by(GatewayRejection.batch_id.asc(), GatewayRejection.record_index.asc())
    )
    return list(session.scalars(stmt))
