"""Tax-authority gateway client with batching, idempotency, and retry handling."""

from __future__ import annotations

import time
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from math import isfinite
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.policies import load_processing_policy
from app.core.logging import get_logger

_GATEWAY_BATCH_PATH = "/v1/returns/batch"
_RETRYABLE_STATUSES = frozenset({429, 503})
logger = get_logger(__name__)


@dataclass(frozen=True)
class GatewayResponse:
    """Validated response from a successfully submitted gateway batch."""

    accepted_count: int
    rejected: list[dict[str, Any]]
    receipt: str
    replayed: bool
    status_code: int
    attempts: int


class GatewaySubmissionError(RuntimeError):
    """Gateway submission failed after its retry policy was applied."""

    def __init__(
        self,
        message: str,
        *,
        attempts: int,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.attempts = attempts
        self.status_code = status_code


def chunk_records(
    records: Sequence[Mapping[str, Any]], batch_size: int | None = None
) -> list[list[Mapping[str, Any]]]:
    """Split records into ordered, non-empty batches."""
    size = (
        batch_size
        if batch_size is not None
        else load_processing_policy(get_settings()).batch_size
    )
    if size < 1:
        raise ValueError("Batch size must be greater than zero.")
    return [list(records[start : start + size]) for start in range(0, len(records), size)]


def build_gateway_payload(
    records: Sequence[Mapping[str, Any]],
) -> dict[str, list[dict[str, str]]]:
    """Build the minimal string-valued record payload accepted by the gateway."""
    payload_records: list[dict[str, str]] = []
    for record in records:
        try:
            paye = record["paye"]
            payload_records.append(
                {
                    "kra_pin": str(record["kra_pin"]),
                    "period": str(record["period"]),
                    "paye": f"{paye:.2f}",
                }
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                "Each gateway record must include kra_pin, period, and numeric paye."
            ) from exc
    if not payload_records:
        raise ValueError("A gateway payload must contain at least one record.")
    return {"records": payload_records}


def make_idempotency_key(run_id: str, batch_index: int) -> str:
    """Create the stable zero-based idempotency key for one run batch."""
    if not run_id:
        raise ValueError("Run ID must not be empty.")
    if batch_index < 0:
        raise ValueError("Batch index must be non-negative.")
    return f"run-{run_id}-batch-{batch_index}"


def parse_retry_after(
    value: str | None, *, now: datetime | None = None
) -> float | None:
    """Parse Retry-After as delay seconds or an HTTP date."""
    if value is None:
        return None
    try:
        delay = float(value.strip())
        return max(0.0, delay) if isfinite(delay) else None
    except ValueError:
        pass

    try:
        retry_at = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if retry_at.tzinfo is None:
        retry_at = retry_at.replace(tzinfo=timezone.utc)
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    return max(0.0, (retry_at - current_time).total_seconds())


def compute_backoff_seconds(
    retry_number: int,
    *,
    base_seconds: float = 1.0,
    cap_seconds: float = 60.0,
) -> float:
    """Return capped exponential backoff for a 1-based retry number."""
    if retry_number < 1:
        raise ValueError("Retry number must be at least one.")
    return min(cap_seconds, base_seconds * 2 ** (retry_number - 1))


def _apply_jitter(delay: float, jitter: float, cap_seconds: float) -> float:
    """Apply bounded proportional jitter without exceeding the configured cap."""
    if jitter == 0:
        return min(delay, cap_seconds)
    return random.uniform(
        max(0.0, delay * (1 - jitter)),
        min(cap_seconds, delay * (1 + jitter)),
    )


def post_batch_once(
    client: httpx.Client,
    gateway_url: str,
    payload: Mapping[str, Any],
    idempotency_key: str,
) -> httpx.Response:
    """Send exactly one batch request without interpreting or retrying its response."""
    return client.post(
        f"{gateway_url.rstrip('/')}{_GATEWAY_BATCH_PATH}",
        json=payload,
        headers={"Idempotency-Key": idempotency_key},
    )


def _parse_success_response(response: httpx.Response, attempts: int) -> GatewayResponse:
    try:
        body = response.json()
    except ValueError as exc:
        raise GatewaySubmissionError(
            "Gateway returned invalid JSON.",
            attempts=attempts,
            status_code=response.status_code,
        ) from exc

    if not isinstance(body, dict):
        raise GatewaySubmissionError(
            "Gateway response must be a JSON object.",
            attempts=attempts,
            status_code=response.status_code,
        )

    accepted = body.get("accepted")
    rejected = body.get("rejected")
    receipt = body.get("receipt")
    if isinstance(accepted, bool) or not isinstance(accepted, int) or accepted < 0:
        raise GatewaySubmissionError(
            "Gateway response has an invalid accepted count.",
            attempts=attempts,
            status_code=response.status_code,
        )
    if not isinstance(rejected, list) or not all(
        isinstance(item, dict) for item in rejected
    ):
        raise GatewaySubmissionError(
            "Gateway response has an invalid rejected-record list.",
            attempts=attempts,
            status_code=response.status_code,
        )
    if not isinstance(receipt, str) or not receipt:
        raise GatewaySubmissionError(
            "Gateway response is missing its receipt.",
            attempts=attempts,
            status_code=response.status_code,
        )

    for item in rejected:
        record_index = item.get("index")
        reason = item.get("reason")
        if (
            isinstance(record_index, bool)
            or not isinstance(record_index, int)
            or record_index < 0
            or not isinstance(reason, str)
            or not reason
        ):
            raise GatewaySubmissionError(
                "Gateway response contains an invalid record rejection.",
                attempts=attempts,
                status_code=response.status_code,
            )

    return GatewayResponse(
        accepted_count=accepted,
        rejected=rejected,
        receipt=receipt,
        replayed=response.headers.get("X-Idempotent-Replay", "").lower() == "true",
        status_code=response.status_code,
        attempts=attempts,
    )


def send_batch_with_retries(
    client: httpx.Client,
    gateway_url: str,
    payload: Mapping[str, Any],
    idempotency_key: str,
    *,
    max_retries: int | None = None,
    sleep: Callable[[float], None] = time.sleep,
    run_id: str | None = None,
    batch_index: int | None = None,
    retry_base_seconds: float = 1.0,
    retry_cap_seconds: float = 60.0,
    retry_jitter: float = 0.0,
) -> GatewayResponse:
    """Submit one batch, retrying transient failures with the same idempotency key."""
    retries = (
        max_retries
        if max_retries is not None
        else load_processing_policy(get_settings()).max_retries
    )
    if retries < 0:
        raise ValueError("Maximum gateway retries must be non-negative.")
    if retry_base_seconds <= 0 or retry_cap_seconds < retry_base_seconds:
        raise ValueError("Invalid exponential backoff parameters.")
    if not 0 <= retry_jitter <= 1:
        raise ValueError("Retry jitter must be between zero and one.")

    retry_number = 0
    attempts = 0
    while True:
        attempts += 1
        log_fields = {
            "run_id": run_id,
            "batch_index": batch_index,
            "idempotency_key": idempotency_key,
            "attempt": attempts,
        }
        try:
            response = post_batch_once(
                client, gateway_url, payload, idempotency_key
            )
        except httpx.RequestError as exc:
            logger.warning(
                "Gateway request failed",
                extra={**log_fields, "status_code": None, "error": str(exc)},
            )
            if retry_number >= retries:
                raise GatewaySubmissionError(
                    f"Gateway request failed after {attempts} attempts: {exc}",
                    attempts=attempts,
                ) from exc
            retry_number += 1
            delay = compute_backoff_seconds(
                retry_number,
                base_seconds=retry_base_seconds,
                cap_seconds=retry_cap_seconds,
            )
            sleep(_apply_jitter(delay, retry_jitter, retry_cap_seconds))
            continue

        logger.info(
            "Gateway batch response received",
            extra={**log_fields, "status_code": response.status_code},
        )
        if response.status_code in _RETRYABLE_STATUSES:
            if retry_number >= retries:
                raise GatewaySubmissionError(
                    f"Gateway returned HTTP {response.status_code} after "
                    f"{attempts} attempts.",
                    attempts=attempts,
                    status_code=response.status_code,
                )
            retry_number += 1
            retry_after = parse_retry_after(response.headers.get("Retry-After"))
            delay = (
                retry_after
                if retry_after is not None
                else compute_backoff_seconds(
                    retry_number,
                    base_seconds=retry_base_seconds,
                    cap_seconds=retry_cap_seconds,
                )
            )
            delay = _apply_jitter(min(delay, retry_cap_seconds), retry_jitter, retry_cap_seconds)
            logger.warning(
                "Retrying gateway batch",
                extra={
                    **log_fields,
                    "status_code": response.status_code,
                    "retry_after_seconds": delay,
                },
            )
            sleep(delay)
            continue

        if not 200 <= response.status_code < 300:
            raise GatewaySubmissionError(
                f"Gateway returned HTTP {response.status_code}: "
                f"{response.text[:500]}",
                attempts=attempts,
                status_code=response.status_code,
            )
        return _parse_success_response(response, attempts)
