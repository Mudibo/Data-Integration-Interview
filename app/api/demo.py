"""Public, read-only endpoints backed only by the synthetic demo database."""

from __future__ import annotations

from html import escape
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db.models import GatewayBatch, Run
from app.db.session import get_demo_db
from app.schemas import (
    DemoGatewayReceiptResponse,
    DemoOverviewResponse,
    DemoPaginatedRunsResponse,
    DemoProcessingVolumeResponse,
    DemoRunDetailResponse,
    DemoRunStatus,
    DemoRunSummaryResponse,
)

router = APIRouter(prefix="/demo", tags=["public demo"])

_DEMO_STATUSES: tuple[DemoRunStatus, ...] = (
    "completed",
    "partial_submission",
    "failed",
)
_VALIDATION_MESSAGES = {
    "rejected": "A synthetic payroll row did not meet validation rules.",
    "duplicate": "A repeated synthetic employee-period row was detected.",
    "conflict": "Synthetic rows conflicted for the same employee-period.",
}


def _demo_run_filters(
    search: str | None, status_filter: DemoRunStatus | None
) -> list[object]:
    filters: list[object] = [
        Run.is_demo.is_(True),
        Run.deleted_at.is_(None),
        Run.status.in_(_DEMO_STATUSES),
    ]
    if status_filter is not None:
        filters.append(Run.status == status_filter)
    if search:
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        filters.append(
            or_(
                Run.id.ilike(pattern, escape="\\"),
                Run.filename.ilike(pattern, escape="\\"),
                Run.status.ilike(pattern, escape="\\"),
            )
        )
    return filters


def _get_demo_run(session: Session, run_id: str) -> Run:
    run = session.get(Run, run_id)
    if (
        run is None
        or not run.is_demo
        or run.deleted_at is not None
        or run.status not in _DEMO_STATUSES
    ):
        raise HTTPException(status_code=404, detail=f"Demo run not found: {run_id}")
    return run


def _run_summary(run: Run) -> DemoRunSummaryResponse:
    return DemoRunSummaryResponse(
        id=run.id,
        filename=run.filename,
        status=run.status,
        rows_read=run.rows_read,
        rows_loaded=run.rows_loaded,
        rows_rejected=run.rows_rejected,
        duplicates_dropped=run.duplicates_dropped,
        conflicts=run.conflicts,
        created_at=run.created_at,
        completed_at=run.completed_at,
    )


def _validation_examples(run: Run) -> list[str]:
    examples: list[str] = []
    if run.rows_rejected:
        examples.append(_VALIDATION_MESSAGES["rejected"])
    if run.duplicates_dropped:
        examples.append(_VALIDATION_MESSAGES["duplicate"])
    if run.conflicts:
        examples.append(_VALIDATION_MESSAGES["conflict"])
    return examples


def _run_detail(session: Session, run: Run) -> DemoRunDetailResponse:
    batches = session.scalars(
        select(GatewayBatch)
        .where(GatewayBatch.run_id == run.id)
        .order_by(GatewayBatch.batch_index.asc())
    )
    return DemoRunDetailResponse(
        **_run_summary(run).model_dump(),
        validation_examples=_validation_examples(run),
        gateway_receipts=[
            DemoGatewayReceiptResponse(
                batch_index=batch.batch_index,
                status=batch.status,
                accepted_count=batch.accepted_count,
                rejected_count=batch.rejected_count,
                receipt=batch.receipt,
            )
            for batch in batches
        ],
    )


@router.get("/overview", response_model=DemoOverviewResponse)
def read_demo_overview(
    session: Session = Depends(get_demo_db),
) -> DemoOverviewResponse:
    """Return aggregate metrics and daily volume from synthetic runs only."""
    status_rows = session.execute(
        select(
            Run.status,
            func.count(),
            func.coalesce(func.sum(Run.rows_read), 0),
            func.coalesce(func.sum(Run.rows_loaded), 0),
            func.coalesce(func.sum(Run.rows_rejected), 0),
        )
        .where(
            Run.is_demo.is_(True),
            Run.deleted_at.is_(None),
            Run.status.in_(_DEMO_STATUSES),
        )
        .group_by(Run.status)
    ).all()

    counts = {run_status: 0 for run_status in _DEMO_STATUSES}
    total_runs = rows_read = rows_loaded = rows_rejected = 0
    for run_status, count, read_count, loaded_count, rejected_count in status_rows:
        counts[run_status] = count
        total_runs += count
        rows_read += read_count
        rows_loaded += loaded_count
        rows_rejected += rejected_count

    volume_rows = session.execute(
        select(
            func.date(Run.created_at),
            func.count(),
            func.coalesce(func.sum(Run.rows_loaded), 0),
        )
        .where(
            Run.is_demo.is_(True),
            Run.deleted_at.is_(None),
            Run.status.in_(_DEMO_STATUSES),
        )
        .group_by(func.date(Run.created_at))
        .order_by(func.date(Run.created_at).desc())
        .limit(30)
    ).all()

    return DemoOverviewResponse(
        total_runs=total_runs,
        completed_runs=counts["completed"],
        partial_submission_runs=counts["partial_submission"],
        failed_runs=counts["failed"],
        rows_read=rows_read,
        rows_loaded=rows_loaded,
        rows_rejected=rows_rejected,
        processing_volume=[
            DemoProcessingVolumeResponse(
                date=str(volume_date),
                runs=count,
                rows_loaded=loaded_count,
            )
            for volume_date, count, loaded_count in reversed(volume_rows)
        ],
    )


@router.get("/runs", response_model=DemoPaginatedRunsResponse)
def read_demo_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=200),
    status_filter: DemoRunStatus | None = Query(default=None, alias="status"),
    session: Session = Depends(get_demo_db),
) -> DemoPaginatedRunsResponse:
    """Return a paginated, searchable synthetic run history."""
    normalized_search = search.strip() if search and search.strip() else None
    filters = _demo_run_filters(normalized_search, status_filter)
    items = session.scalars(
        select(Run)
        .where(*filters)
        .order_by(Run.created_at.desc(), Run.id.desc())
        .limit(limit)
        .offset(offset)
    )
    total = session.scalar(select(func.count()).select_from(Run).where(*filters)) or 0
    return DemoPaginatedRunsResponse(
        items=[_run_summary(run) for run in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/runs/{run_id}", response_model=DemoRunDetailResponse)
def read_demo_run(
    run_id: str,
    session: Session = Depends(get_demo_db),
) -> DemoRunDetailResponse:
    """Return sanitized counts, generic validation examples, and mock receipts."""
    return _run_detail(session, _get_demo_run(session, run_id))


def _markdown_cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _render_markdown_report(detail: DemoRunDetailResponse) -> str:
    lines = [
        "# Synthetic payroll run report",
        "",
        "> Demo data — read only. All records and receipts are synthetic.",
        "",
        f"- **Run:** `{_markdown_cell(detail.id)}`",
        f"- **File:** {_markdown_cell(detail.filename)}",
        f"- **Status:** {detail.status}",
        f"- **Created:** {detail.created_at.isoformat()}",
        "",
        "## Summary",
        "",
        "| Metric | Count |",
        "| --- | ---: |",
        f"| Rows read | {detail.rows_read} |",
        f"| Rows loaded | {detail.rows_loaded} |",
        f"| Rows rejected | {detail.rows_rejected} |",
        f"| Duplicates | {detail.duplicates_dropped} |",
        f"| Conflicts | {detail.conflicts} |",
        "",
        "## Validation examples",
        "",
    ]
    lines.extend(
        f"- {_markdown_cell(message)}" for message in detail.validation_examples
    )
    if not detail.validation_examples:
        lines.append("- No validation examples for this run.")
    lines.extend(["", "## Mock gateway receipts", ""])
    if detail.gateway_receipts:
        lines.extend(
            [
                "| Batch | Status | Accepted | Rejected | Receipt |",
                "| ---: | --- | ---: | ---: | --- |",
            ]
        )
        lines.extend(
            f"| {batch.batch_index} | {batch.status} | {batch.accepted_count} | "
            f"{batch.rejected_count} | {_markdown_cell(batch.receipt or '')} |"
            for batch in detail.gateway_receipts
        )
    else:
        lines.append("No mock gateway receipts are available.")
    return "\n".join(lines) + "\n"


def _render_html_report(detail: DemoRunDetailResponse) -> str:
    examples = "".join(
        f"<li>{escape(message)}</li>" for message in detail.validation_examples
    ) or "<li>No validation examples for this run.</li>"
    receipt_rows = "".join(
        "<tr>"
        f"<td>{batch.batch_index}</td><td>{escape(batch.status)}</td>"
        f"<td>{batch.accepted_count}</td><td>{batch.rejected_count}</td>"
        f"<td>{escape(batch.receipt or '')}</td></tr>"
        for batch in detail.gateway_receipts
    ) or '<tr><td colspan="5">No mock gateway receipts are available.</td></tr>'
    return (
        "<!doctype html><html lang=\"en\"><meta charset=\"utf-8\">"
        "<title>Synthetic payroll run report</title>"
        "<body><h1>Synthetic payroll run report</h1>"
        "<p><strong>Demo data — read only.</strong> All records and receipts "
        "are synthetic.</p>"
        f"<p>Run: <code>{escape(detail.id)}</code><br>"
        f"File: {escape(detail.filename)}<br>Status: {escape(detail.status)}<br>"
        f"Created: {escape(detail.created_at.isoformat())}</p>"
        "<h2>Summary</h2><table><tbody>"
        f"<tr><th>Rows read</th><td>{detail.rows_read}</td></tr>"
        f"<tr><th>Rows loaded</th><td>{detail.rows_loaded}</td></tr>"
        f"<tr><th>Rows rejected</th><td>{detail.rows_rejected}</td></tr>"
        f"<tr><th>Duplicates</th><td>{detail.duplicates_dropped}</td></tr>"
        f"<tr><th>Conflicts</th><td>{detail.conflicts}</td></tr>"
        "</tbody></table><h2>Validation examples</h2>"
        f"<ul>{examples}</ul><h2>Mock gateway receipts</h2>"
        "<table><thead><tr><th>Batch</th><th>Status</th><th>Accepted</th>"
        f"<th>Rejected</th><th>Receipt</th></tr></thead><tbody>{receipt_rows}"
        "</tbody></table></body></html>"
    )


@router.get("/reports/sample")
def read_demo_sample_report(
    format: Literal["markdown", "html"] = Query(default="markdown"),
    session: Session = Depends(get_demo_db),
) -> Response:
    """Render a sample report using only safe fields from the latest demo run."""
    run = session.scalar(
        select(Run)
        .where(
            Run.is_demo.is_(True),
            Run.deleted_at.is_(None),
            Run.status.in_(_DEMO_STATUSES),
        )
        .order_by(Run.created_at.desc(), Run.id.desc())
        .limit(1)
    )
    if run is None:
        raise HTTPException(
            status_code=404, detail="No synthetic demo runs have been seeded."
        )

    detail = _run_detail(session, run)
    if format == "html":
        return HTMLResponse(_render_html_report(detail))
    return PlainTextResponse(
        _render_markdown_report(detail), media_type="text/markdown"
    )
