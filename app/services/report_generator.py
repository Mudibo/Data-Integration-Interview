"""Build Markdown and HTML data-quality reports for payroll runs."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from jinja2 import Environment
from sqlalchemy.orm import Session

from app.db.repositories import (
    get_batches_for_run,
    get_exceptions_for_run,
    get_gateway_rejections_for_run,
    get_payroll_records_for_run,
    get_run_by_id,
)

_HTML_TEMPLATE = """\
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Payroll run report — {{ run.filename }}</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 1100px; padding: 0 1rem; color: #17212b; }
    h1, h2 { color: #153b50; }
    table { border-collapse: collapse; margin: 1rem 0 2rem; width: 100%; }
    th, td { border: 1px solid #ccd6dc; padding: .5rem; text-align: left; vertical-align: top; }
    th { background: #edf3f6; }
    code { overflow-wrap: anywhere; }
  </style>
</head>
<body>
  <h1>Payroll data-quality report</h1>
  <p><strong>File:</strong> {{ run.filename }}<br>
     <strong>Run ID:</strong> <code>{{ run.id }}</code><br>
     <strong>Status:</strong> {{ run.status }}<br>
     <strong>Created:</strong> {{ run.created_at }}</p>
  <h2>Audit summary</h2>
  <table>
    <tbody>
      <tr><th>Rows read</th><td>{{ run.rows_read }}</td></tr>
      <tr><th>Rows loaded</th><td>{{ run.rows_loaded }}</td></tr>
      <tr><th>Rows rejected</th><td>{{ run.rows_rejected }}</td></tr>
      <tr><th>Duplicates dropped</th><td>{{ run.duplicates_dropped }}</td></tr>
      <tr><th>Conflicts</th><td>{{ run.conflicts }}</td></tr>
      <tr><th>Gross salary total</th><td>{{ payroll.total_gross_salary }}</td></tr>
      <tr><th>PAYE total</th><td>{{ payroll.total_paye }}</td></tr>
    </tbody>
  </table>
  <h2>Row exceptions ({{ exceptions|length }})</h2>
  <table>
    <thead><tr><th>Line</th><th>Type</th><th>KRA PIN</th><th>Period</th><th>Reason</th></tr></thead>
    <tbody>
    {% for item in exceptions %}
      <tr><td>{{ item.line_number }}</td><td>{{ item.exception_type }}</td><td>{{ item.kra_pin or "" }}</td><td>{{ item.period or "" }}</td><td>{{ item.reason }}</td></tr>
    {% else %}
      <tr><td colspan="5">No row exceptions.</td></tr>
    {% endfor %}
    </tbody>
  </table>
  <h2>Gateway batches ({{ batches|length }})</h2>
  <table>
    <thead><tr><th>Batch</th><th>Status</th><th>Attempts</th><th>Accepted</th><th>Rejected</th><th>Receipt</th></tr></thead>
    <tbody>
    {% for batch in batches %}
      <tr><td>{{ batch.batch_index }}</td><td>{{ batch.status }}</td><td>{{ batch.attempts }}</td><td>{{ batch.accepted_count }}</td><td>{{ batch.rejected_count }}</td><td>{{ batch.receipt or "" }}</td></tr>
    {% else %}
      <tr><td colspan="6">No gateway batches.</td></tr>
    {% endfor %}
    </tbody>
  </table>
  <h2>Gateway record rejections ({{ gateway_rejections|length }})</h2>
  <table>
    <thead><tr><th>Batch ID</th><th>Record index</th><th>KRA PIN</th><th>Period</th><th>Reason</th></tr></thead>
    <tbody>
    {% for item in gateway_rejections %}
      <tr><td>{{ item.batch_id }}</td><td>{{ item.record_index }}</td><td>{{ item.kra_pin }}</td><td>{{ item.period }}</td><td>{{ item.reason }}</td></tr>
    {% else %}
      <tr><td colspan="5">No gateway record rejections.</td></tr>
    {% endfor %}
    </tbody>
  </table>
</body>
</html>
"""

_MARKDOWN_TEMPLATE = """\
# Payroll data-quality report

- **File:** {{ run.filename|md }}
- **Run ID:** `{{ run.id }}`
- **Status:** {{ run.status }}
- **Created:** {{ run.created_at }}

## Audit summary

| Metric | Count / amount |
| --- | ---: |
| Rows read | {{ run.rows_read }} |
| Rows loaded | {{ run.rows_loaded }} |
| Rows rejected | {{ run.rows_rejected }} |
| Duplicates dropped | {{ run.duplicates_dropped }} |
| Conflicts | {{ run.conflicts }} |
| Gross salary total | {{ payroll.total_gross_salary }} |
| PAYE total | {{ payroll.total_paye }} |

## Row exceptions ({{ exceptions|length }})

| Line | Type | KRA PIN | Period | Reason |
| ---: | --- | --- | --- | --- |
{% for item in exceptions -%}
| {{ item.line_number }} | {{ item.exception_type }} | {{ item.kra_pin or "" }} | {{ item.period or "" }} | {{ item.reason|md }} |
{% else -%}
| - | - | - | - | No row exceptions. |
{% endfor %}

## Gateway batches ({{ batches|length }})

| Batch | Status | Attempts | Accepted | Rejected | Receipt |
| ---: | --- | ---: | ---: | ---: | --- |
{% for batch in batches -%}
| {{ batch.batch_index }} | {{ batch.status }} | {{ batch.attempts }} | {{ batch.accepted_count }} | {{ batch.rejected_count }} | {{ batch.receipt or "" }} |
{% else -%}
| - | - | - | - | - | No gateway batches. |
{% endfor %}

## Gateway record rejections ({{ gateway_rejections|length }})

| Batch ID | Record index | KRA PIN | Period | Reason |
| ---: | ---: | --- | --- | --- |
{% for item in gateway_rejections -%}
| {{ item.batch_id }} | {{ item.record_index }} | {{ item.kra_pin }} | {{ item.period }} | {{ item.reason|md }} |
{% else -%}
| - | - | - | - | No gateway record rejections. |
{% endfor %}
"""


def _isoformat(value: Any) -> str | None:
    """Convert optional datetime values to stable ISO-8601 strings."""
    return value.isoformat() if value is not None else None


def _escape_markdown(value: Any) -> str:
    """Keep row data from breaking Markdown table cells."""
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _money(value: Decimal) -> str:
    """Format Decimal totals with two fractional digits."""
    return f"{value:.2f}"


def build_report_context(session: Session, run_id: str) -> dict[str, Any]:
    """Load a run, audit exceptions, payroll totals, and gateway submission details."""
    run = get_run_by_id(session, run_id)
    if run is None:
        raise ValueError(f"Run not found: {run_id}")

    payroll_records = get_payroll_records_for_run(session, run_id)
    exceptions = get_exceptions_for_run(
        session, run_id, include_duplicates=True
    )
    batches = get_batches_for_run(session, run_id)
    gateway_rejections = get_gateway_rejections_for_run(session, run_id)

    return {
        "run": {
            "id": run.id,
            "filename": run.filename,
            "file_hash": run.file_hash,
            "status": run.status,
            "rows_read": run.rows_read,
            "rows_loaded": run.rows_loaded,
            "rows_rejected": run.rows_rejected,
            "duplicates_dropped": run.duplicates_dropped,
            "conflicts": run.conflicts,
            "created_at": _isoformat(run.created_at),
            "completed_at": _isoformat(run.completed_at),
        },
        "payroll": {
            "record_count": len(payroll_records),
            "total_gross_salary": _money(
                sum(
                    (record.gross_salary for record in payroll_records),
                    Decimal("0.00"),
                )
            ),
            "total_paye": _money(
                sum((record.paye for record in payroll_records), Decimal("0.00"))
            ),
        },
        "exceptions": [
            {
                "line_number": item.line_number,
                "exception_type": item.exception_type,
                "kra_pin": item.kra_pin,
                "period": item.period,
                "gross_salary": item.gross_salary,
                "reason": item.reason,
                "raw_row": item.raw_row,
            }
            for item in exceptions
        ],
        "batches": [
            {
                "batch_id": item.id,
                "batch_index": item.batch_index,
                "status": item.status,
                "attempts": item.attempts,
                "http_status": item.http_status,
                "accepted_count": item.accepted_count,
                "rejected_count": item.rejected_count,
                "receipt": item.receipt,
                "replayed": item.replayed,
                "error_message": item.error_message,
            }
            for item in batches
        ],
        "gateway_rejections": [
            {
                "batch_id": item.batch_id,
                "record_index": item.record_index,
                "kra_pin": item.kra_pin,
                "period": item.period,
                "reason": item.reason,
            }
            for item in gateway_rejections
        ],
    }


def render_markdown_report(context: dict[str, Any]) -> str:
    """Render a report context as Markdown."""
    environment = Environment(autoescape=False, keep_trailing_newline=True)
    environment.filters["md"] = _escape_markdown
    return environment.from_string(_MARKDOWN_TEMPLATE).render(**context)


def render_html_report(context: dict[str, Any]) -> str:
    """Render an escaped HTML report from a report context."""
    environment = Environment(autoescape=True, keep_trailing_newline=True)
    return environment.from_string(_HTML_TEMPLATE).render(**context)
