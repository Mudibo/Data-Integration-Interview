"""End-to-end payroll pipeline orchestration service."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import Settings, TaxRules, get_settings, load_tax_rules
from app.db.models import GatewayBatch, Run
from app.db.repositories import (
    create_gateway_batch,
    create_run,
    get_batches_for_run,
    get_existing_records_by_keys,
    get_pending_or_failed_batches,
    get_payroll_records_for_run,
    get_run_by_id,
    insert_exceptions,
    insert_gateway_rejections,
    insert_payroll_records,
    update_gateway_batch,
)
from app.services.csv_cleaner import (
    CleanedPayrollRow,
    RejectedRow,
    clean_and_validate_csv,
    decode_csv_bytes,
)
from app.services.deduplicator import (
    ConflictRecord,
    DeduplicationResult,
    DuplicateRecord,
    partition_against_existing,
    partition_in_file_rows,
)
from app.services.gateway_client import (
    GatewaySubmissionError,
    build_gateway_payload,
    chunk_records,
    make_idempotency_key,
    send_batch_with_retries,
)
from app.services.tax_calculator import calculate_paye


def compute_file_hash(content: bytes | str) -> str:
    """Return the SHA-256 digest of the exact uploaded file content."""
    file_bytes = content.encode("utf-8") if isinstance(content, str) else content
    return hashlib.sha256(file_bytes).hexdigest()


def build_payroll_record_dicts(
    run_id: str,
    rows: Sequence[CleanedPayrollRow],
    rules: TaxRules | None = None,
) -> list[dict[str, Any]]:
    """Calculate PAYE and map cleaned rows to payroll persistence dictionaries."""
    active_rules = rules if rules is not None else load_tax_rules()
    records: list[dict[str, Any]] = []
    for row in rows:
        paye = calculate_paye(row.gross_salary, active_rules)
        records.append(
            {
                "run_id": run_id,
                "employee_id": row.employee_id,
                "full_name": row.full_name,
                "kra_pin": row.kra_pin,
                "period": row.period,
                "department": row.department,
                "payment_date": row.payment_date,
                "gross_salary": paye.gross_salary,
                "nssf": paye.nssf,
                "shif": paye.shif,
                "housing_levy": paye.housing_levy,
                "taxable_pay": paye.taxable_pay,
                "tax_before_relief": paye.tax_before_relief,
                "personal_relief": paye.personal_relief,
                "paye": paye.paye,
            }
        )
    return records


def build_exception_dicts(
    run_id: str,
    rejected_rows: Sequence[RejectedRow],
    duplicates: Sequence[DuplicateRecord],
    conflicts: Sequence[ConflictRecord],
) -> list[dict[str, Any]]:
    """Map all row-level validation, duplicate, and conflict outcomes to storage."""
    exceptions: list[dict[str, Any]] = []
    for row in rejected_rows:
        exceptions.append(
            {
                "run_id": run_id,
                "line_number": row.line_number,
                "exception_type": "rejected",
                "kra_pin": row.kra_pin,
                "period": row.period,
                "gross_salary": row.gross_salary,
                "reason": row.reason,
                "raw_row": row.raw_row,
            }
        )
    for duplicate in duplicates:
        row = duplicate.row
        exceptions.append(
            {
                "run_id": run_id,
                "line_number": row.line_number,
                "exception_type": "duplicate",
                "kra_pin": row.kra_pin,
                "period": row.period,
                "gross_salary": str(row.gross_salary),
                "reason": duplicate.reason,
                "raw_row": row.raw_row,
            }
        )
    for conflict in conflicts:
        row = conflict.row
        exceptions.append(
            {
                "run_id": run_id,
                "line_number": row.line_number,
                "exception_type": "conflict",
                "kra_pin": row.kra_pin,
                "period": row.period,
                "gross_salary": str(row.gross_salary),
                "reason": conflict.reason,
                "raw_row": row.raw_row,
            }
        )
    return exceptions


def _build_gateway_rejection_dicts(
    batch: GatewayBatch, rejected: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Map gateway rejection indexes back to the submitted batch records."""
    batch_records = batch.payload.get("records")
    if not isinstance(batch_records, list):
        raise ValueError(f"Gateway batch {batch.id} has an invalid stored payload.")

    rejection_rows: list[dict[str, Any]] = []
    for rejection in rejected:
        index = rejection["index"]
        if index >= len(batch_records):
            raise ValueError(
                f"Gateway rejection index {index} is outside batch {batch.id}."
            )
        record = batch_records[index]
        rejection_rows.append(
            {
                "batch_id": batch.id,
                "run_id": batch.run_id,
                "record_index": index,
                "kra_pin": record["kra_pin"],
                "period": record["period"],
                "reason": rejection["reason"],
            }
        )
    return rejection_rows


def _submit_pending_batches(
    session: Session,
    batches: Sequence[GatewayBatch],
    *,
    settings: Settings,
    http_client: httpx.Client,
    run_id: str,
) -> None:
    """Send pending batches and persist either their receipt or failure state."""
    for batch in batches:
        session.commit()
        try:
            response = send_batch_with_retries(
                http_client,
                settings.gateway_url,
                batch.payload,
                batch.idempotency_key,
                max_retries=settings.max_gateway_retries,
                run_id=run_id,
                batch_index=batch.batch_index,
            )
        except GatewaySubmissionError as exc:
            update_gateway_batch(
                session,
                batch.id,
                status="failed",
                attempts=batch.attempts + exc.attempts,
                http_status=exc.status_code,
                error_message=str(exc),
            )
            session.commit()
            continue

        update_gateway_batch(
            session,
            batch.id,
            status="submitted",
            attempts=batch.attempts + response.attempts,
            http_status=response.status_code,
            receipt=response.receipt,
            replayed=response.replayed,
            accepted_count=response.accepted_count,
            rejected_count=len(response.rejected),
            error_message=None,
        )
        rejections = _build_gateway_rejection_dicts(batch, response.rejected)
        insert_gateway_rejections(session, rejections)
        session.commit()


def submit_run_batches(
    session: Session,
    run_id: str,
    records: Sequence[Mapping[str, Any]],
    *,
    settings: Settings | None = None,
    http_client: httpx.Client | None = None,
) -> list[GatewayBatch]:
    """Persist and submit newly loaded payroll records in deterministic batches."""
    active_settings = settings if settings is not None else get_settings()
    batches_by_index = {
        batch.batch_index: batch for batch in get_batches_for_run(session, run_id)
    }

    for batch_index, records_chunk in enumerate(
        chunk_records(records, active_settings.batch_size)
    ):
        existing_batch = batches_by_index.get(batch_index)
        if existing_batch is not None:
            continue

        payload = build_gateway_payload(records_chunk)
        create_gateway_batch(
            session,
            run_id=run_id,
            batch_index=batch_index,
            idempotency_key=make_idempotency_key(run_id, batch_index),
            payload=payload,
            record_count=len(records_chunk),
        )
        session.commit()

    pending = get_pending_or_failed_batches(session, run_id)
    if pending:
        if http_client is None:
            with httpx.Client(timeout=active_settings.gateway_timeout_seconds) as client:
                _submit_pending_batches(
                    session,
                    pending,
                    settings=active_settings,
                    http_client=client,
                    run_id=run_id,
                )
        else:
            _submit_pending_batches(
                session,
                pending,
                settings=active_settings,
                http_client=http_client,
                run_id=run_id,
            )
    return get_batches_for_run(session, run_id)


def _finish_run_submission(session: Session, run_id: str) -> Run:
    """Set run completion status according to all persisted batch states."""
    run = get_run_by_id(session, run_id)
    if run is None:
        raise ValueError(f"Run not found: {run_id}")
    outstanding = get_pending_or_failed_batches(session, run_id)
    run.status = "partial_submission" if outstanding else "completed"
    run.completed_at = datetime.now(timezone.utc)
    session.commit()
    return run


def execute_payroll_run(
    session: Session,
    filename: str,
    csv_content: bytes | str,
    *,
    settings: Settings | None = None,
    rules: TaxRules | None = None,
    http_client: httpx.Client | None = None,
) -> Run:
    """Validate, deduplicate, persist, calculate, and submit one payroll CSV run."""
    active_settings = settings if settings is not None else get_settings()
    active_rules = rules if rules is not None else load_tax_rules()
    content = (
        decode_csv_bytes(csv_content)
        if isinstance(csv_content, bytes)
        else csv_content
    )
    run_id = str(uuid.uuid4())
    run = create_run(
        session,
        run_id=run_id,
        filename=filename,
        file_hash=compute_file_hash(csv_content),
    )

    cleaning = clean_and_validate_csv(content, active_rules)
    in_file = partition_in_file_rows(cleaning.valid_rows)
    existing_records = get_existing_records_by_keys(
        session,
        [(row.kra_pin, row.period) for row in in_file.records_to_load],
    )
    existing_salaries = {
        key: record.gross_salary for key, record in existing_records.items()
    }
    cross_run = partition_against_existing(
        in_file.records_to_load, existing_salaries
    )
    deduplication = DeduplicationResult(
        records_to_load=cross_run.records_to_load,
        duplicates=[*in_file.duplicates, *cross_run.duplicates],
        conflicts=[*in_file.conflicts, *cross_run.conflicts],
    )
    records = build_payroll_record_dicts(
        run_id, deduplication.records_to_load, active_rules
    )
    exceptions = build_exception_dicts(
        run_id,
        cleaning.rejected_rows,
        deduplication.duplicates,
        deduplication.conflicts,
    )

    rows_read = cleaning.total_read
    rows_loaded = len(records)
    rows_rejected = len(cleaning.rejected_rows)
    duplicates_dropped = len(deduplication.duplicates)
    conflicts = len(deduplication.conflicts)
    if rows_read != rows_loaded + rows_rejected + duplicates_dropped + conflicts:
        raise RuntimeError("Payroll run counts do not satisfy the count balance invariant.")

    insert_payroll_records(session, records)
    insert_exceptions(session, exceptions)
    run.rows_read = rows_read
    run.rows_loaded = rows_loaded
    run.rows_rejected = rows_rejected
    run.duplicates_dropped = duplicates_dropped
    run.conflicts = conflicts
    run.status = "processing"
    run.completed_at = None
    session.commit()

    submit_run_batches(
        session,
        run_id,
        records,
        settings=active_settings,
        http_client=http_client,
    )
    return _finish_run_submission(session, run_id)


def retry_run_submission(
    session: Session,
    run_id: str,
    *,
    settings: Settings | None = None,
    http_client: httpx.Client | None = None,
) -> Run:
    """Resume pending or failed gateway batches using their stored payloads and keys."""
    run = get_run_by_id(session, run_id)
    if run is None:
        raise ValueError(f"Run not found: {run_id}")
    records = [
        {
            "kra_pin": record.kra_pin,
            "period": record.period,
            "paye": record.paye,
        }
        for record in get_payroll_records_for_run(session, run_id)
    ]
    submit_run_batches(
        session,
        run_id,
        records,
        settings=settings,
        http_client=http_client,
    )
    return _finish_run_submission(session, run_id)
