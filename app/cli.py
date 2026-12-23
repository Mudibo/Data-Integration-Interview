"""Command-line interface for running pipelines, reports, and gateway retries."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from app.core.config import get_settings
from app.core.policies import load_processing_policy
from app.db.models import Run
from app.db.session import get_session_factory
from app.services.pipeline_service import execute_payroll_run, retry_run_submission
from app.services.report_generator import (
    build_report_context,
    render_html_report,
    render_markdown_report,
)


def _build_parser() -> argparse.ArgumentParser:
    """Create the CLI parser and its run, report, and retry-submission commands."""
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="Run and inspect the Etaxfiler payroll integration pipeline.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    run_parser = commands.add_parser("run", help="ingest and submit a payroll CSV")
    run_parser.add_argument("csv_path", type=Path, help="path to the payroll CSV")

    report_parser = commands.add_parser("report", help="render a run report")
    report_parser.add_argument("run_id", help="pipeline run ID")
    report_parser.add_argument(
        "--format", choices=("html", "markdown"), default="markdown"
    )
    report_parser.add_argument(
        "--output", type=Path, help="write the report to this path instead of stdout"
    )

    retry_parser = commands.add_parser(
        "retry-submission", help="retry pending or failed gateway batches"
    )
    retry_parser.add_argument("run_id", help="pipeline run ID")
    return parser


def _serialize_run(run: Run) -> str:
    """Serialize a run's stable summary fields for CLI output."""
    return json.dumps(
        {
            "id": run.id,
            "filename": run.filename,
            "status": run.status,
            "rows_read": run.rows_read,
            "rows_loaded": run.rows_loaded,
            "rows_rejected": run.rows_rejected,
            "duplicates_dropped": run.duplicates_dropped,
            "conflicts": run.conflicts,
        },
        indent=2,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Execute one CLI command and return its process exit code."""
    args = _build_parser().parse_args(argv)
    settings = get_settings()
    processing_policy = load_processing_policy(settings)
    settings.batch_size = processing_policy.batch_size
    settings.max_gateway_retries = processing_policy.max_retries
    session_factory = get_session_factory()

    with session_factory() as session:
        if args.command == "run":
            run = execute_payroll_run(
                session,
                args.csv_path.name,
                args.csv_path.read_bytes(),
                settings=settings,
            )
            print(_serialize_run(run))
            return 0

        if args.command == "retry-submission":
            run = retry_run_submission(
                session, args.run_id, settings=settings
            )
            print(_serialize_run(run))
            return 0

        context = build_report_context(session, args.run_id)
        if args.format == "html":
            report = render_html_report(context)
        else:
            report = render_markdown_report(context)
        if args.output is None:
            print(report)
        else:
            args.output.write_text(report, encoding="utf-8")
            print(f"Report written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
