"""Tests for gateway batching, retries, idempotency, and response validation."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
import pytest

from app.services.gateway_client import (
    GatewaySubmissionError,
    build_gateway_payload,
    chunk_records,
    compute_backoff_seconds,
    make_idempotency_key,
    parse_retry_after,
    send_batch_with_retries,
)


def _client(handler: httpx.MockTransport) -> httpx.Client:
    return httpx.Client(transport=handler)


def _success_response(request: httpx.Request, *, replayed: bool = False) -> httpx.Response:
    count = len(json.loads(request.content)["records"])
    headers = {"X-Idempotent-Replay": "true"} if replayed else {}
    return httpx.Response(
        200,
        json={"accepted": count, "rejected": [], "receipt": "RCPT-00001"},
        headers=headers,
        request=request,
    )


def test_batching_payload_and_idempotency_key() -> None:
    records = [
        {"kra_pin": "A123456789B", "period": "2026-08", "paye": 1},
        {"kra_pin": "P123456789C", "period": "2026-09", "paye": "20.5"},
        {"kra_pin": "A234567891D", "period": "2026-10", "paye": "0.00"},
    ]

    assert [len(batch) for batch in chunk_records(records, 2)] == [2, 1]
    assert chunk_records([], 2) == []
    assert build_gateway_payload(records[:1]) == {
        "records": [
            {"kra_pin": "A123456789B", "period": "2026-08", "paye": "1.00"}
        ]
    }
    assert make_idempotency_key("abc", 2) == "run-abc-batch-2"
    with pytest.raises(ValueError, match="greater than zero"):
        chunk_records(records, 0)


def test_retry_after_parses_seconds_and_http_dates() -> None:
    now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)

    assert parse_retry_after("1.5") == 1.5
    assert parse_retry_after("Wed, 16 Dec 2026 12:00:05 GMT", now=now) == 5
    assert parse_retry_after("not a date") is None
    assert compute_backoff_seconds(1) == 1
    assert compute_backoff_seconds(3) == 4


def test_503_retries_with_same_key_and_records_replay() -> None:
    request_keys: list[str] = []
    responses = [503, 200]

    def handler(request: httpx.Request) -> httpx.Response:
        request_keys.append(request.headers["Idempotency-Key"])
        status = responses.pop(0)
        if status == 503:
            return httpx.Response(status, json={"error": "temporarily unavailable"})
        return _success_response(request, replayed=True)

    delays: list[float] = []
    with _client(httpx.MockTransport(handler)) as client:
        result = send_batch_with_retries(
            client,
            "https://gateway.test",
            {"records": [{"kra_pin": "A123456789B", "period": "2026-08", "paye": "1.00"}]},
            "run-r1-batch-0",
            max_retries=2,
            sleep=delays.append,
        )

    assert request_keys == ["run-r1-batch-0", "run-r1-batch-0"]
    assert delays == [1]
    assert result.receipt == "RCPT-00001"
    assert result.replayed is True
    assert result.attempts == 2


def test_429_honors_retry_after() -> None:
    delays: list[float] = []
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "3"})
        return _success_response(request)

    with _client(httpx.MockTransport(handler)) as client:
        result = send_batch_with_retries(
            client,
            "https://gateway.test",
            {"records": [{"kra_pin": "A123456789B", "period": "2026-08", "paye": "1.00"}]},
            "run-r2-batch-0",
            max_retries=1,
            sleep=delays.append,
        )

    assert calls == 2
    assert delays == [3.0]
    assert result.attempts == 2


def test_network_error_is_retried_and_non_retryable_http_error_is_not() -> None:
    calls = 0
    delays: list[float] = []

    def network_then_success(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ConnectError("connection refused", request=request)
        return _success_response(request)

    payload = {"records": [{"kra_pin": "A123456789B", "period": "2026-08", "paye": "1.00"}]}
    with _client(httpx.MockTransport(network_then_success)) as client:
        result = send_batch_with_retries(
            client,
            "https://gateway.test",
            payload,
            "run-r3-batch-0",
            max_retries=1,
            sleep=delays.append,
        )
    assert result.attempts == 2
    assert delays == [1.0]

    def bad_request(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "bad request"})

    with _client(httpx.MockTransport(bad_request)) as client:
        with pytest.raises(GatewaySubmissionError) as error:
            send_batch_with_retries(
                client,
                "https://gateway.test",
                payload,
                "run-r3-batch-1",
                max_retries=3,
                sleep=delays.append,
            )
    assert error.value.status_code == 400
    assert error.value.attempts == 1


def test_retry_exhaustion_reports_attempts_and_status() -> None:
    keys: list[str] = []

    def always_unavailable(request: httpx.Request) -> httpx.Response:
        keys.append(request.headers["Idempotency-Key"])
        return httpx.Response(503, json={"error": "unavailable"})

    with _client(httpx.MockTransport(always_unavailable)) as client:
        with pytest.raises(GatewaySubmissionError) as error:
            send_batch_with_retries(
                client,
                "https://gateway.test",
                {"records": [{"kra_pin": "A123456789B", "period": "2026-08", "paye": "1.00"}]},
                "run-r4-batch-0",
                max_retries=2,
                sleep=lambda _delay: None,
            )

    assert keys == ["run-r4-batch-0"] * 3
    assert error.value.status_code == 503
    assert error.value.attempts == 3


def test_invalid_gateway_record_fields_raise() -> None:
    with pytest.raises(ValueError, match="must include"):
        build_gateway_payload([{"kra_pin": "A123456789B", "period": "2026-08"}])
