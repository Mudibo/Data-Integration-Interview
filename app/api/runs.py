"""Run ingestion, status, exceptions, retry, and report endpoints."""

from __future__ import annotations

import csv
import hashlib
import io
import uuid
from typing import Literal

from datetime import datetime, timezone
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.api.auth_dependencies import require_normal_user
from app.api.dependencies import get_app_settings, get_gateway_http_client
from app.core.config import Settings
from app.core.config import load_tax_rules
from app.core.config import TaxRules
from app.db.models import DraftRow, Run, User
from app.db.repositories import (
    count_runs,
    get_exceptions_for_run,
    get_payroll_records_for_run,
    get_run_by_id,
    list_draft_rows,
    list_runs,
)
from app.db.session import get_db
from app.schemas import (
    CorrectionResponse,
    CorrectionPayrollRecordResponse,
    DraftRowResponse,
    DraftRowsUpdate,
    PaginatedRunsResponse,
    RunExceptionResponse,
    RunResponse,
    RunSummaryResponse,
)
from app.services.csv_cleaner import (
    REQUIRED_CSV_COLUMNS,
    RawCsvRow,
    clean_and_validate_row,
    decode_csv_bytes,
    read_csv_rows,
)
from app.services.csv_cleaner import RejectedRow
from app.services.pipeline_service import (
    execute_correction_run,
    execute_payroll_run,
    retry_run_submission,
)
from app.services.report_generator import (
    build_report_context,
    render_html_report,
    render_markdown_report,
)

router = APIRouter(
    prefix="/runs",
    tags=["runs"],
    dependencies=[Depends(require_normal_user)],
)


def _get_run_or_404(session: Session, run_id: str) -> Run:
    """Fetch a run or raise the API's standard not-found response."""
    run = get_run_by_id(session, run_id)
    if run is None or run.deleted_at is not None or run.is_demo:
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
    return run


def _run_response(session: Session, run: Run) -> RunResponse:
    response = RunResponse.model_validate(run)
    if run.status == "draft":
        response.draft_rows = [
            DraftRowResponse(
                id=row.id,
                row_order=row.row_order,
                row_data=row.row_data,
                validation_errors=row.validation_errors,
            )
            for row in list_draft_rows(session, run.id)
        ]
    return response


def _row_validation_errors(
    row_data: dict[str, str], line_number: int, rules: TaxRules
) -> list[str]:
    result = clean_and_validate_row(
        RawCsvRow(line_number=line_number, raw_data=row_data), rules
    )
    return [result.reason] if isinstance(result, RejectedRow) else []


def _draft_csv(rows: list[dict[str, str]]) -> str:
    fieldnames = list(REQUIRED_CSV_COLUMNS)
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def _store_draft_rows(
    session: Session,
    run: Run,
    rows: list[tuple[str, dict[str, str]]],
    rules: TaxRules,
) -> None:
    existing = {row.id: row for row in list_draft_rows(session, run.id)}
    retained_ids = {row_id for row_id, _ in rows}
    for row_id, old_row in existing.items():
        if row_id not in retained_ids:
            session.delete(old_row)
    for index, (row_id, _) in enumerate(rows):
        if row_id in existing:
            existing[row_id].row_order = -(index + 1)
    session.flush()
    errors_count = 0
    for index, (row_id, row_data) in enumerate(rows):
        errors = _row_validation_errors(row_data, index + 2, rules)
        errors_count += bool(errors)
        row = existing.get(row_id)
        if row is None:
            session.add(
                DraftRow(
                    id=row_id,
                    run_id=run.id,
                    row_order=index,
                    row_data=row_data,
                    validation_errors=errors,
                )
            )
        else:
            row.row_order = index
            row.row_data = row_data
            row.validation_errors = errors
    run.rows_read = len(rows)
    run.rows_rejected = errors_count
    run.file_hash = hashlib.sha256(
        _draft_csv([data for _, data in rows]).encode("utf-8")
    ).hexdigest()


@router.post("", response_model=RunResponse, status_code=status.HTTP_201_CREATED)
def create_run(
    request: Request,
    file: UploadFile = File(...),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunResponse:
    """Upload a payroll CSV, run the pipeline, and return its audit summary."""
    filename = (file.filename or "").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    if not filename:
        raise HTTPException(status_code=422, detail="A named CSV file is required.")

    content = file.file.read()
    try:
        run = execute_payroll_run(
            session,
            filename,
            content,
            settings=settings,
            http_client=get_gateway_http_client(request),
        )
    except (UnicodeError, ValueError) as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _run_response(session, run)


@router.post("/drafts", response_model=RunResponse, status_code=status.HTTP_201_CREATED)
def create_draft(
    file: UploadFile = File(...),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunResponse:
    """Persist a validated CSV preview without calculating or submitting payroll."""
    filename = (file.filename or "").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    if not filename:
        raise HTTPException(status_code=422, detail="A named CSV file is required.")
    content = file.file.read()
    try:
        csv_text = decode_csv_bytes(content)
        parsed_rows = read_csv_rows(csv_text)
    except (UnicodeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    run = Run(
        id=str(uuid.uuid4()),
        filename=filename,
        file_hash="",
        status="draft",
    )
    session.add(run)
    active_rules = load_tax_rules(settings.tax_rules_path)
    _store_draft_rows(
        session,
        run,
        [(str(uuid.uuid4()), item.raw_data) for item in parsed_rows],
        active_rules,
    )
    run.file_hash = hashlib.sha256(content).hexdigest()
    session.commit()
    return _run_response(session, run)


@router.get("", response_model=PaginatedRunsResponse)
def read_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=200),
    status_filter: Literal[
        "draft",
        "processing",
        "completed",
        "partial_submission",
        "failed",
        "correction_pending",
    ] | None = Query(default=None, alias="status"),
    session: Session = Depends(get_db),
) -> PaginatedRunsResponse:
    """Return a server-filtered page of runs, searching across stored run data."""
    normalized_search = search.strip() if search and search.strip() else None
    runs = list_runs(
        session,
        limit=limit,
        offset=offset,
        search=normalized_search,
        status=status_filter,
    )
    return PaginatedRunsResponse(
        items=[RunSummaryResponse.model_validate(run) for run in runs],
        total=count_runs(session, search=normalized_search, status=status_filter),
        limit=limit,
        offset=offset,
    )


@router.get("/{run_id}", response_model=RunResponse)
def read_run(run_id: str, session: Session = Depends(get_db)) -> RunResponse:
    """Return one run's counts, receipts, and editable rows when it is a draft."""
    run = _get_run_or_404(session, run_id)
    return _run_response(session, run)


@router.patch("/{run_id}", response_model=RunResponse)
def update_draft(
    run_id: str,
    body: DraftRowsUpdate,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunResponse:
    """Replace editable draft rows, retaining IDs for rows the client keeps."""
    run = _get_run_or_404(session, run_id)
    if run.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft runs can be edited.")
    claimed = session.execute(
        update(Run)
        .where(
            Run.id == run.id,
            Run.status == "draft",
            Run.deleted_at.is_(None),
        )
        .values(status="draft")
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        raise HTTPException(status_code=409, detail="Only draft runs can be edited.")
    previous = {row.id: row for row in list_draft_rows(session, run_id)}
    supplied_ids = [row.row_id for row in body.rows if row.row_id is not None]
    if len(supplied_ids) != len(set(supplied_ids)):
        raise HTTPException(status_code=422, detail="Draft row IDs must be unique.")
    unknown_ids = set(supplied_ids) - previous.keys()
    if unknown_ids:
        raise HTTPException(status_code=422, detail="A draft row ID does not belong to this run.")
    rows = [
        (item.row_id or str(uuid.uuid4()), item.data)
        for item in body.rows
    ]
    _store_draft_rows(session, run, rows, load_tax_rules(settings.tax_rules_path))
    session.commit()
    return _run_response(session, run)


@router.post("/{run_id}/process", response_model=RunResponse)
def process_draft(
    run_id: str,
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunResponse:
    """Process a persisted draft exactly once and safely replay gateway batches."""
    run = _get_run_or_404(session, run_id)
    if run.status in {"completed", "correction_pending"}:
        return _run_response(session, run)
    if run.status == "partial_submission":
        return _run_response(
            session,
            retry_run_submission(
                session,
                run.id,
                settings=settings,
                http_client=get_gateway_http_client(request),
            ),
        )
    if run.status == "processing":
        return _run_response(session, run)
    if run.status != "draft":
        raise HTTPException(status_code=409, detail="Run is not processable.")

    claimed = session.execute(
        update(Run)
        .where(Run.id == run.id, Run.status == "draft", Run.deleted_at.is_(None))
        .values(status="processing")
    )
    if claimed.rowcount != 1:
        session.refresh(run)
        return _run_response(session, run)
    session.commit()
    saved_rows = list_draft_rows(session, run.id)
    if not saved_rows:
        session.execute(
            update(Run)
            .where(Run.id == run.id, Run.status == "processing")
            .values(status="draft")
        )
        session.commit()
        raise HTTPException(status_code=422, detail="A draft must contain at least one payroll row.")
    csv_content = _draft_csv([row.row_data for row in saved_rows])
    try:
        processed = execute_payroll_run(
            session,
            run.filename,
            csv_content,
            settings=settings,
            http_client=get_gateway_http_client(request),
            run_id=run.id,
        )
    except (UnicodeError, ValueError) as exc:
        session.rollback()
        failed_run = get_run_by_id(session, run.id)
        if failed_run is not None and failed_run.status == "processing":
            failed_run.status = "failed"
            failed_run.completed_at = datetime.now(timezone.utc)
            session.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _run_response(session, processed)


@router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_draft(run_id: str, session: Session = Depends(get_db)) -> Response:
    """Soft-delete a draft without removing its audit data."""
    run = _get_run_or_404(session, run_id)
    if run.status != "draft":
        raise HTTPException(status_code=409, detail="Only unprocessed drafts can be discarded.")
    deleted_at = datetime.now(timezone.utc)
    claimed = session.execute(
        update(Run)
        .where(
            Run.id == run.id,
            Run.status == "draft",
            Run.deleted_at.is_(None),
        )
        .values(deleted_at=deleted_at)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        raise HTTPException(status_code=409, detail="Only unprocessed drafts can be discarded.")
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{run_id}/corrections", response_model=CorrectionResponse, status_code=201)
def create_correction(
    run_id: str,
    reason: str = Form(min_length=3, max_length=2000),
    file: UploadFile = File(...),
    actor: User = Depends(require_normal_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> CorrectionResponse:
    """Create a separate audited correction calculation without gateway submission."""
    original = _get_run_or_404(session, run_id)
    if original.status not in {"completed", "partial_submission"}:
        raise HTTPException(
            status_code=409,
            detail="Corrections require a completed or partially submitted run.",
        )
    if not reason.strip():
        raise HTTPException(status_code=422, detail="A correction reason is required.")
    filename = (file.filename or "").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    if not filename:
        raise HTTPException(status_code=422, detail="A named CSV file is required.")
    content = file.file.read()
    try:
        corrected_run, correction = execute_correction_run(
            session,
            original_run=original,
            actor_id=actor.id,
            reason=reason.strip(),
            filename=filename,
            csv_content=content,
            rules=load_tax_rules(settings.tax_rules_path),
        )
    except (UnicodeError, ValueError) as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return CorrectionResponse(
        correction_id=correction.id,
        run_id=corrected_run.id,
        original_run_id=original.id,
        status="correction_pending",
        reason=correction.reason,
        created_at=correction.created_at,
        rows_read=corrected_run.rows_read,
        rows_loaded=corrected_run.rows_loaded,
        rows_rejected=corrected_run.rows_rejected,
        records=[
            CorrectionPayrollRecordResponse.model_validate(record)
            for record in get_payroll_records_for_run(session, corrected_run.id)
        ],
    )


@router.get(
    "/{run_id}/exceptions", response_model=list[RunExceptionResponse]
)
def read_run_exceptions(
    run_id: str,
    include_duplicates: bool = True,
    session: Session = Depends(get_db),
) -> list[RunExceptionResponse]:
    """Return row exceptions, including duplicates unless filtered out."""
    _get_run_or_404(session, run_id)
    exceptions = get_exceptions_for_run(
        session, run_id, include_duplicates=include_duplicates
    )
    return [RunExceptionResponse.model_validate(item) for item in exceptions]


@router.post("/{run_id}/retry-submission", response_model=RunResponse)
def retry_submission(
    request: Request,
    run_id: str,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunResponse:
    """Retry pending or failed gateway batches using their stored idempotency keys."""
    run = _get_run_or_404(session, run_id)
    if run.status not in {"completed", "partial_submission", "failed"}:
        raise HTTPException(status_code=409, detail="Run has no retryable submissions.")
    run = retry_run_submission(
        session,
        run_id,
        settings=settings,
        http_client=get_gateway_http_client(request),
    )
    return RunResponse.model_validate(run)


@router.get("/{run_id}/report")
def read_run_report(
    run_id: str,
    format: Literal["html", "markdown"] = "markdown",
    session: Session = Depends(get_db),
) -> Response:
    """Render a persisted run report in HTML or Markdown."""
    _get_run_or_404(session, run_id)
    context = build_report_context(session, run_id)
    if format == "html":
        return HTMLResponse(render_html_report(context))
    return PlainTextResponse(
        render_markdown_report(context), media_type="text/markdown"
    )
