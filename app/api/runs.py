"""Run ingestion, status, exceptions, retry, and report endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from sqlalchemy.orm import Session

from app.api.dependencies import get_app_settings, get_gateway_http_client
from app.core.config import Settings
from app.db.models import Run
from app.db.repositories import (
    count_runs,
    get_exceptions_for_run,
    get_run_by_id,
    list_runs,
)
from app.db.session import get_db
from app.schemas import (
    PaginatedRunsResponse,
    RunExceptionResponse,
    RunResponse,
    RunSummaryResponse,
)
from app.services.pipeline_service import execute_payroll_run, retry_run_submission
from app.services.report_generator import (
    build_report_context,
    render_html_report,
    render_markdown_report,
)

router = APIRouter(prefix="/runs", tags=["runs"])


def _get_run_or_404(session: Session, run_id: str) -> Run:
    """Fetch a run or raise the API's standard not-found response."""
    run = get_run_by_id(session, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
    return run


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
    return RunResponse.model_validate(run)


@router.get("", response_model=PaginatedRunsResponse)
def read_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_db),
) -> PaginatedRunsResponse:
    """Return a page of recent run summaries for dashboard history."""
    runs = list_runs(session, limit=limit, offset=offset)
    return PaginatedRunsResponse(
        items=[RunSummaryResponse.model_validate(run) for run in runs],
        total=count_runs(session),
        limit=limit,
        offset=offset,
    )


@router.get("/{run_id}", response_model=RunResponse)
def read_run(run_id: str, session: Session = Depends(get_db)) -> RunResponse:
    """Return one run's counts and persisted gateway batch receipts."""
    run = _get_run_or_404(session, run_id)
    return RunResponse.model_validate(run)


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
    _get_run_or_404(session, run_id)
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
