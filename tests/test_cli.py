"""Tests for the run, report, and retry-submission CLI commands."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session

import app.cli as cli
from app.core.config import Settings
from app.db.models import Run
from app.db.session import get_session_factory
from app.services.pipeline_service import execute_payroll_run


def test_cli_runs_reports_and_retries_with_database_session(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Verify all CLI subcommands use the configured pipeline and report services."""
    factory = get_session_factory(db_session.get_bind())
    monkeypatch.setattr(cli, "get_session_factory", lambda: factory)

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "accepted": len(payload["records"]),
                "rejected": [],
                "receipt": "RCPT-CLI-001",
            },
            request=request,
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as gateway_client:
        def execute_with_test_gateway(
            session: Session,
            filename: str,
            content: bytes,
            *,
            settings: Settings,
        ) -> Run:
            return execute_payroll_run(
                session,
                filename,
                content,
                settings=settings,
                http_client=gateway_client,
            )

        monkeypatch.setattr(cli, "execute_payroll_run", execute_with_test_gateway)
        csv_path = tmp_path / "cli-payroll.csv"
        csv_path.write_text(
            "employee_id,full_name,kra_pin,period,gross_salary\n"
            "E100,Jane Doe,A111111111B,2026-08,50000\n",
            encoding="utf-8",
        )

        assert cli.main(["run", str(csv_path)]) == 0
        run_output = json.loads(capsys.readouterr().out)
        assert run_output["filename"] == "cli-payroll.csv"
        assert run_output["status"] == "completed"
        run_id = run_output["id"]

        report_path = tmp_path / "run-report.md"
        assert (
            cli.main(
                [
                    "report",
                    run_id,
                    "--format",
                    "markdown",
                    "--output",
                    str(report_path),
                ]
            )
            == 0
        )
        report_output = capsys.readouterr().out
        assert "Report written to" in report_output
        assert "Payroll data-quality report" in report_path.read_text(encoding="utf-8")

        assert cli.main(["retry-submission", run_id]) == 0
        retry_output = json.loads(capsys.readouterr().out)
        assert retry_output["status"] == "completed"
