"""API, dashboard, report, and employee-summary endpoint tests."""

from __future__ import annotations

import json
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import get_session_factory
from app.main import create_app
from app.api.auth_dependencies import get_current_user
from app.db.models import Correction, Run, User

_PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _create_test_app(
    db_session: Session, handler: Any
) -> tuple[FastAPI, httpx.Client]:
    """Create an app bound to the fixture database and supplied gateway mock."""
    settings = Settings(
        _env_file=None,
        gateway_url="https://gateway.test",
        batch_size=10,
        max_gateway_retries=0,
        gateway_timeout_seconds=0.1,
    )
    gateway_client = httpx.Client(transport=httpx.MockTransport(handler))
    app = create_app(
        settings=settings,
        session_factory=get_session_factory(db_session.get_bind()),
        http_client=gateway_client,
    )
    test_user = User(
        id="test-payroll-admin",
        email="test@example.com",
        password_hash="test-only",
        role="payroll_admin",
        active=True,
    )
    db_session.add(test_user)
    db_session.commit()
    app.dependency_overrides[get_current_user] = lambda: test_user
    return app, gateway_client


@pytest.fixture()
def api_client(db_session: Session) -> Iterator[TestClient]:
    """Provide an API client using an isolated DB and accepting mock gateway."""
    def handler(request: httpx.Request) -> httpx.Response:
        records = json.loads(request.content)["records"]
        return httpx.Response(
            200,
            json={
                "accepted": len(records),
                "rejected": [],
                "receipt": "RCPT-API-001",
            },
            request=request,
        )

    app, gateway_client = _create_test_app(db_session, handler)
    with TestClient(app) as client:
        yield client
    gateway_client.close()


def _upload_sample(client: TestClient) -> dict[str, Any]:
    """Upload the complete sample CSV and return its run response."""
    response = client.post(
        "/runs",
        files={
            "file": (
                "payroll_sample.csv",
                (_PROJECT_ROOT / "payroll_sample.csv").read_bytes(),
                "text/csv",
            )
        },
    )
    assert response.status_code == 201
    return response.json()


def test_upload_run_returns_audit_counts_and_gateway_receipts(
    api_client: TestClient,
) -> None:
    run = _upload_sample(api_client)

    assert run["status"] == "completed"
    assert (
        run["rows_read"],
        run["rows_loaded"],
        run["rows_rejected"],
        run["duplicates_dropped"],
        run["conflicts"],
    ) == (64, 47, 11, 2, 4)
    assert len(run["gateway_batches"]) == 5
    assert all(batch["status"] == "submitted" for batch in run["gateway_batches"])
    assert all(batch["receipt"] == "RCPT-API-001" for batch in run["gateway_batches"])

    detail = api_client.get(f"/runs/{run['id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == run["id"]
    assert len(detail.json()["gateway_batches"]) == 5


def test_list_runs_returns_paginated_summaries(api_client: TestClient) -> None:
    empty_page = api_client.get("/runs")
    assert empty_page.status_code == 200
    assert empty_page.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}

    run_ids = {_upload_sample(api_client)["id"] for _ in range(3)}
    first_page = api_client.get("/runs?limit=2")
    second_page = api_client.get("/runs?limit=2&offset=2")

    assert first_page.status_code == second_page.status_code == 200
    first_body = first_page.json()
    second_body = second_page.json()
    assert first_body["total"] == second_body["total"] == 3
    assert first_body["limit"] == second_body["limit"] == 2
    assert first_body["offset"] == 0
    assert second_body["offset"] == 2
    assert len(first_body["items"]) == 2
    assert len(second_body["items"]) == 1
    assert {run["id"] for run in first_body["items"] + second_body["items"]} == run_ids
    assert "file_hash" not in first_body["items"][0]
    assert "gateway_batches" not in first_body["items"][0]


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_list_runs_rejects_invalid_pagination(
    api_client: TestClient, query: str
) -> None:
    response = api_client.get(f"/runs?{query}")

    assert response.status_code == 422


def test_exceptions_and_markdown_html_reports(api_client: TestClient) -> None:
    run = _upload_sample(api_client)

    exceptions_response = api_client.get(f"/runs/{run['id']}/exceptions")
    assert exceptions_response.status_code == 200
    exceptions = exceptions_response.json()
    assert len(exceptions) == 17
    assert sum(row["exception_type"] == "rejected" for row in exceptions) == 11
    without_duplicates = api_client.get(
        f"/runs/{run['id']}/exceptions?include_duplicates=false"
    )
    assert len(without_duplicates.json()) == 15

    markdown = api_client.get(f"/runs/{run['id']}/report")
    assert markdown.status_code == 200
    assert markdown.headers["content-type"].startswith("text/markdown")
    assert "Payroll data-quality report" in markdown.text
    assert "Rows loaded | 47" in markdown.text
    assert "Gateway batches (5)" in markdown.text

    html = api_client.get(f"/runs/{run['id']}/report?format=html")
    assert html.status_code == 200
    assert html.headers["content-type"].startswith("text/html")
    assert "<table>" in html.text


def test_invalid_csv_and_unknown_run_errors(api_client: TestClient) -> None:
    invalid = api_client.post(
        "/runs",
        files={"file": ("invalid.csv", b"not,a,payroll\n1,2,3\n", "text/csv")},
    )
    assert invalid.status_code == 422
    assert "missing required columns" in invalid.json()["detail"]

    assert api_client.get("/runs/missing-run").status_code == 404
    assert api_client.get("/runs/missing-run/exceptions").status_code == 404
    assert api_client.post("/runs/missing-run/retry-submission").status_code == 404
    assert api_client.get("/runs/missing-run/report").status_code == 404
    assert api_client.get("/runs/missing-run/report?format=pdf").status_code == 422


def test_employee_summary_totals_validation_and_not_found(
    api_client: TestClient,
) -> None:
    csv_content = (
        "employee_id,full_name,kra_pin,period,gross_salary\n"
        "E100,Jane Doe,A111111111B,2026-08,50000\n"
        "E100,Jane Doe,A111111111B,2026-09,60000\n"
    )
    response = api_client.post(
        "/runs",
        files={"file": ("employee.csv", csv_content, "text/csv")},
    )
    assert response.status_code == 201

    summary = api_client.get("/employees/a111111111b/summary")
    assert summary.status_code == 200
    body = summary.json()
    assert body["kra_pin"] == "A111111111B"
    assert body["record_count"] == 2
    assert body["total_gross_salary"] == str(Decimal("110000.00"))
    assert len(body["records"]) == 2
    assert [item["period"] for item in body["records"]] == ["2026-08", "2026-09"]
    assert all("nssf" in item and "taxable_pay" in item for item in body["records"])
    assert body["total_paye"] == str(
        sum(Decimal(item["paye"]) for item in body["records"])
    )

    assert api_client.get("/employees/invalid-pin/summary").status_code == 422
    assert api_client.get("/employees/P111111111Z/summary").status_code == 404


def test_dashboard_renders_run_counts_exceptions_and_receipts(
    api_client: TestClient,
) -> None:
    _upload_sample(api_client)

    response = api_client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "Etaxfiler payroll dashboard" in response.text
    assert "payroll_sample.csv" in response.text
    assert "RCPT-API-001" in response.text
    assert "Row exceptions" in response.text


def test_retry_submission_endpoint_recovers_failed_run(
    db_session: Session,
) -> None:
    keys: list[str] = []
    responses = [503, 200]

    def handler(request: httpx.Request) -> httpx.Response:
        keys.append(request.headers["Idempotency-Key"])
        status = responses.pop(0)
        if status == 503:
            return httpx.Response(status, json={"error": "temporarily unavailable"})
        return httpx.Response(
            status,
            json={
                "accepted": 1,
                "rejected": [],
                "receipt": "RCPT-RETRIED",
            },
            headers={"X-Idempotent-Replay": "true"},
            request=request,
        )

    app, gateway_client = _create_test_app(db_session, handler)
    with TestClient(app) as client:
        csv_content = (
            "employee_id,full_name,kra_pin,period,gross_salary\n"
            "E100,Jane Doe,A111111111B,2026-08,50000\n"
        )
        uploaded = client.post(
            "/runs",
            files={"file": ("retry.csv", csv_content, "text/csv")},
        )
        assert uploaded.status_code == 201
        run = uploaded.json()
        assert run["status"] == "partial_submission"
        batch_key = run["gateway_batches"][0]["idempotency_key"]

        retried = client.post(f"/runs/{run['id']}/retry-submission")

    gateway_client.close()
    assert retried.status_code == 200
    assert retried.json()["status"] == "completed"
    assert retried.json()["gateway_batches"][0]["replayed"] is True
    assert keys == [batch_key, batch_key]


def test_html_report_escapes_uploaded_filename(api_client: TestClient) -> None:
    response = api_client.post(
        "/runs",
        files={
            "file": (
                "<img src=x onerror=alert(1)>.csv",
                "employee_id,full_name,kra_pin,period,gross_salary\n"
                "E100,Jane Doe,A111111111B,2026-08,50000\n",
                "text/csv",
            )
        },
    )
    assert response.status_code == 201
    report = api_client.get(f"/runs/{response.json()['id']}/report?format=html")
    assert report.status_code == 200
    assert "<img src=x" not in report.text
    assert "&lt;img" in report.text


def test_draft_lifecycle_revalidates_preserves_ids_and_processes_once(
    db_session: Session,
) -> None:
    gateway_calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        gateway_calls.append(request.headers["Idempotency-Key"])
        count = len(json.loads(request.content)["records"])
        return httpx.Response(
            200,
            json={"accepted": count, "rejected": [], "receipt": "RCPT-DRAFT"},
            request=request,
        )

    app, gateway_client = _create_test_app(db_session, handler)
    csv_content = (
        "employee_id,full_name,kra_pin,period,gross_salary\n"
        "E100,Jane Doe,invalid,2026-08,50000\n"
    )
    with TestClient(app) as client:
        created = client.post(
            "/runs/drafts",
            files={"file": ("editable.csv", csv_content, "text/csv")},
        )
        assert created.status_code == 201
        draft = created.json()
        assert draft["status"] == "draft"
        assert draft["rows_loaded"] == 0
        assert draft["gateway_batches"] == []
        first_row = draft["draft_rows"][0]
        assert first_row["validation_errors"]
        assert gateway_calls == []

        updated = client.patch(
            f"/runs/{draft['id']}",
            json={
                "rows": [
                    {
                        "row_id": first_row["id"],
                        "data": {
                            "employee_id": "E100",
                            "full_name": "Jane Doe",
                            "kra_pin": "A111111111B",
                            "period": "2026-08",
                            "gross_salary": "50000",
                        },
                    }
                ]
            },
        )
        assert updated.status_code == 200
        assert updated.json()["draft_rows"][0]["id"] == first_row["id"]
        assert updated.json()["draft_rows"][0]["validation_errors"] == []

        processed = client.post(f"/runs/{draft['id']}/process")
        replayed = client.post(f"/runs/{draft['id']}/process")

    gateway_client.close()
    assert processed.status_code == replayed.status_code == 200
    assert processed.json()["status"] == replayed.json()["status"] == "completed"
    assert processed.json()["rows_loaded"] == 1
    assert len(gateway_calls) == 1


def test_draft_soft_delete_hides_it_from_reads_and_search(api_client: TestClient) -> None:
    created = api_client.post(
        "/runs/drafts",
        files={
            "file": (
                "discard-me.csv",
                "employee_id,full_name,kra_pin,period,gross_salary\n",
                "text/csv",
            )
        },
    )
    assert created.status_code == 201
    run_id = created.json()["id"]

    deleted = api_client.delete(f"/runs/{run_id}")
    assert deleted.status_code == 204
    assert api_client.get(f"/runs/{run_id}").status_code == 404
    assert api_client.get("/runs?search=discard-me.csv").json()["total"] == 0


def test_run_search_filters_across_dataset_and_status(api_client: TestClient) -> None:
    for filename in ("first.csv", "target-record.csv", "last.csv"):
        response = api_client.post(
            "/runs/drafts",
            files={
                "file": (
                    filename,
                    "employee_id,full_name,kra_pin,period,gross_salary\n",
                    "text/csv",
                )
            },
        )
        assert response.status_code == 201

    result = api_client.get("/runs?limit=1&search=target-record.csv&status=draft")
    assert result.status_code == 200
    assert result.json()["total"] == 1
    assert result.json()["items"][0]["filename"] == "target-record.csv"


def test_run_search_remains_paginated_with_five_thousand_runs(
    api_client: TestClient, db_session: Session
) -> None:
    db_session.add_all(
        [
            Run(
                id=f"synthetic-run-{index:04d}",
                filename=f"synthetic-{index:04d}.csv",
                file_hash="synthetic",
                status="completed",
            )
            for index in range(5000)
        ]
    )
    db_session.commit()

    page = api_client.get("/runs?limit=100&status=completed")
    match = api_client.get("/runs?limit=1&search=synthetic-4999")

    assert page.status_code == match.status_code == 200
    assert len(page.json()["items"]) == 100
    assert page.json()["total"] == 5000
    assert match.json()["total"] == 1
    assert match.json()["items"][0]["filename"] == "synthetic-4999.csv"


def test_correction_is_a_separate_audit_run_and_is_not_submitted(
    api_client: TestClient, db_session: Session
) -> None:
    original_csv = (
        "employee_id,full_name,kra_pin,period,gross_salary\n"
        "E100,Jane Doe,A111111111B,2026-08,50000\n"
    )
    uploaded = api_client.post(
        "/runs",
        files={"file": ("original.csv", original_csv, "text/csv")},
    )
    assert uploaded.status_code == 201
    original = uploaded.json()

    corrected_csv = (
        "employee_id,full_name,kra_pin,period,gross_salary\n"
        "E100,Jane Doe,A111111111B,2026-08,60000\n"
    )
    response = api_client.post(
        f"/runs/{original['id']}/corrections",
        data={"reason": "Corrected gross salary"},
        files={"file": ("replacement.csv", corrected_csv, "text/csv")},
    )
    assert response.status_code == 201
    correction = response.json()
    assert correction["original_run_id"] == original["id"]
    assert correction["status"] == "correction_pending"
    assert correction["run_id"] != original["id"]
    assert correction["records"][0]["gross_salary"] == "60000.00"
    audit_record = db_session.get(Correction, correction["correction_id"])
    assert audit_record is not None
    assert audit_record.run_id == correction["run_id"]
    assert audit_record.original_run_id == original["id"]
    assert audit_record.actor_id == "test-payroll-admin"

    source_after = api_client.get(f"/runs/{original['id']}").json()
    correction_run = api_client.get(f"/runs/{correction['run_id']}").json()
    assert source_after["status"] == "completed"
    assert correction_run["status"] == "correction_pending"
    assert correction_run["gateway_batches"] == []
    search_results = api_client.get("/runs?limit=1&search=E100")
    assert search_results.status_code == 200
    assert search_results.json()["total"] == 2
    assert api_client.post(
        f"/runs/{correction['run_id']}/retry-submission"
    ).status_code == 409

    employee = api_client.get("/employees/A111111111B/summary").json()
    assert employee["record_count"] == 1
    assert employee["records"][0]["gross_salary"] == "50000.00"
