"""Integration tests for full pipeline counts, persistence, and retry recovery."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.repositories import (
    get_batches_for_run,
    get_exceptions_for_run,
    get_existing_records_by_keys,
    get_gateway_rejections_for_run,
    get_payroll_records_for_run,
)
from app.services.pipeline_service import (
    execute_payroll_run,
    retry_run_submission,
)

_PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _settings(**overrides: Any) -> Settings:
    return Settings(
        _env_file=None,
        gateway_url="https://gateway.test",
        batch_size=10,
        max_gateway_retries=0,
        **overrides,
    )


def _client(handler: Any) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_payroll_sample_pipeline_counts_batches_and_gateway_rejections(
    db_session: Session,
) -> None:
    csv_path = _PROJECT_ROOT / "payroll_sample.csv"
    csv_content = csv_path.read_bytes()
    request_keys: list[str] = []
    submitted_batches: list[list[dict[str, Any]]] = []
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        request_keys.append(request.headers["Idempotency-Key"])
        payload = json.loads(request.content)
        submitted_batches.append(payload["records"])
        rejected = (
            [{"index": 0, "reason": "test gateway rejection"}]
            if call_count == 1
            else []
        )
        return httpx.Response(
            200,
            json={
                "accepted": len(payload["records"]) - len(rejected),
                "rejected": rejected,
                "receipt": f"RCPT-{call_count:05d}",
            },
            request=request,
        )

    with _client(handler) as client:
        run = execute_payroll_run(
            db_session,
            csv_path.name,
            csv_content,
            settings=_settings(),
            http_client=client,
        )

    assert (run.rows_read, run.rows_loaded, run.rows_rejected) == (64, 47, 11)
    assert (run.duplicates_dropped, run.conflicts) == (2, 4)
    assert run.status == "completed"
    assert run.file_hash
    assert len(submitted_batches) == 5
    assert [len(batch) for batch in submitted_batches] == [10, 10, 10, 10, 7]
    assert request_keys == [
        f"run-{run.id}-batch-{index}" for index in range(5)
    ]

    persisted_batches = get_batches_for_run(db_session, run.id)
    assert [batch.status for batch in persisted_batches] == ["submitted"] * 5
    assert [batch.attempts for batch in persisted_batches] == [1] * 5
    assert [batch.receipt for batch in persisted_batches] == [
        f"RCPT-{index:05d}" for index in range(1, 6)
    ]
    assert persisted_batches[0].accepted_count == 9
    assert persisted_batches[0].rejected_count == 1
    rejection = get_gateway_rejections_for_run(db_session, run.id)[0]
    assert rejection.record_index == 0
    assert rejection.reason == "test gateway rejection"
    assert rejection.kra_pin == submitted_batches[0][0]["kra_pin"]

    run_exceptions = get_exceptions_for_run(
        db_session, run.id, include_duplicates=True
    )
    assert len(run_exceptions) == 17
    assert sum(item.exception_type == "rejected" for item in run_exceptions) == 11
    assert sum(item.exception_type == "duplicate" for item in run_exceptions) == 2
    assert sum(item.exception_type == "conflict" for item in run_exceptions) == 4
    payroll_records = get_payroll_records_for_run(db_session, run.id)
    assert len(payroll_records) == 47
    assert all(isinstance(record.paye, Decimal) for record in payroll_records)


def test_second_identical_run_loads_nothing_and_submits_nothing(
    db_session: Session,
) -> None:
    csv_content = (_PROJECT_ROOT / "payroll_sample.csv").read_bytes()
    requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.headers["Idempotency-Key"])
        records = json.loads(request.content)["records"]
        return httpx.Response(
            200,
            json={
                "accepted": len(records),
                "rejected": [],
                "receipt": f"RCPT-{len(requests):05d}",
            },
            request=request,
        )

    with _client(handler) as client:
        first = execute_payroll_run(
            db_session,
            "payroll_sample.csv",
            csv_content,
            settings=_settings(),
            http_client=client,
        )
        second = execute_payroll_run(
            db_session,
            "payroll_sample.csv",
            csv_content,
            settings=_settings(),
            http_client=client,
        )

    assert first.rows_loaded == 47
    assert second.rows_loaded == 0
    assert second.duplicates_dropped == 49
    assert second.conflicts == 4
    assert second.status == "completed"
    assert get_batches_for_run(db_session, second.id) == []
    assert len(requests) == 5


def test_cross_run_salary_conflict_preserves_existing_record(
    db_session: Session,
) -> None:
    csv_first = (
        "employee_id,full_name,kra_pin,period,gross_salary\n"
        "E100,Jane Doe,A111111111B,2026-08,50000\n"
    )
    csv_conflict = (
        "employee_id,full_name,kra_pin,period,gross_salary\n"
        "E100,Jane Doe,A111111111B,2026-08,51000\n"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        records = json.loads(request.content)["records"]
        return httpx.Response(
            200,
            json={
                "accepted": len(records),
                "rejected": [],
                "receipt": "RCPT-00001",
            },
            request=request,
        )

    with _client(handler) as client:
        first = execute_payroll_run(
            db_session,
            "first.csv",
            csv_first,
            settings=_settings(),
            http_client=client,
        )
        second = execute_payroll_run(
            db_session,
            "conflict.csv",
            csv_conflict,
            settings=_settings(),
            http_client=client,
        )

    assert first.rows_loaded == 1
    assert second.rows_loaded == 0
    assert second.conflicts == 1
    assert second.status == "completed"
    stored = get_existing_records_by_keys(
        db_session, [("A111111111B", "2026-08")]
    )
    assert stored[("A111111111B", "2026-08")].gross_salary == Decimal("50000.00")
    assert "Conflicts with existing stored salary" in get_exceptions_for_run(
        db_session, second.id
    )[0].reason


def test_failed_submission_is_durable_and_retry_reuses_key_and_payload(
    db_session: Session,
) -> None:
    csv_content = (
        "employee_id,full_name,kra_pin,period,gross_salary\n"
        "E100,Jane Doe,A111111111B,2026-08,50000\n"
    )
    failed_keys: list[str] = []

    def unavailable(request: httpx.Request) -> httpx.Response:
        failed_keys.append(request.headers["Idempotency-Key"])
        return httpx.Response(503, json={"error": "temporarily unavailable"})

    with _client(unavailable) as failed_client:
        run = execute_payroll_run(
            db_session,
            "retry.csv",
            csv_content,
            settings=_settings(),
            http_client=failed_client,
        )

    assert run.status == "partial_submission"
    assert len(get_payroll_records_for_run(db_session, run.id)) == 1
    failed_batch = get_batches_for_run(db_session, run.id)[0]
    assert failed_batch.status == "failed"
    assert failed_batch.attempts == 1
    assert failed_batch.error_message
    original_payload = failed_batch.payload
    key = failed_batch.idempotency_key

    retry_keys: list[str] = []

    def recovered(request: httpx.Request) -> httpx.Response:
        retry_keys.append(request.headers["Idempotency-Key"])
        assert json.loads(request.content) == original_payload
        return httpx.Response(
            200,
            json={"accepted": 1, "rejected": [], "receipt": "RCPT-RECOVERED"},
            headers={"X-Idempotent-Replay": "true"},
            request=request,
        )

    with _client(recovered) as retry_client:
        retried = retry_run_submission(
            db_session,
            run.id,
            settings=_settings(),
            http_client=retry_client,
        )

    assert failed_keys == [key]
    assert retry_keys == [key]
    assert retried.status == "completed"
    updated_batch = get_batches_for_run(db_session, run.id)[0]
    assert updated_batch.status == "submitted"
    assert updated_batch.attempts == 2
    assert updated_batch.replayed is True
    assert updated_batch.receipt == "RCPT-RECOVERED"


def test_unknown_run_retry_raises_value_error(db_session: Session) -> None:
    with pytest.raises(ValueError, match="Run not found"):
        retry_run_submission(db_session, "missing-run", settings=_settings())
