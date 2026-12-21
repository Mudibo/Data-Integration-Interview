"""Pydantic response models for API endpoints."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

RunStatus = Literal["processing", "completed", "partial_submission", "failed"]
BatchStatus = Literal["pending", "submitted", "failed"]


class GatewayBatchReceiptResponse(BaseModel):
    """Persisted submission state and receipt for one gateway batch."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: str
    batch_index: int
    idempotency_key: str
    status: BatchStatus
    http_status: int | None
    attempts: int
    receipt: str | None
    replayed: bool
    accepted_count: int
    rejected_count: int
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class RunResponse(BaseModel):
    """Run summary with current gateway batch receipts."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    file_hash: str
    status: RunStatus
    rows_read: int
    rows_loaded: int
    rows_rejected: int
    duplicates_dropped: int
    conflicts: int
    created_at: datetime
    completed_at: datetime | None
    gateway_batches: list[GatewayBatchReceiptResponse] = Field(default_factory=list)


class RunSummaryResponse(BaseModel):
    """Run summary fields for paginated run history."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    status: RunStatus
    rows_read: int
    rows_loaded: int
    rows_rejected: int
    duplicates_dropped: int
    conflicts: int
    created_at: datetime
    completed_at: datetime | None


class PaginatedRunsResponse(BaseModel):
    """One page of run summaries and pagination metadata."""

    items: list[RunSummaryResponse]
    total: int
    limit: int
    offset: int


class RunExceptionResponse(BaseModel):
    """A validation, duplicate, or conflict row recorded for a run."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: str
    line_number: int
    exception_type: Literal["rejected", "duplicate", "conflict"]
    kra_pin: str | None
    period: str | None
    gross_salary: str | None
    reason: str
    raw_row: dict[str, Any]
    created_at: datetime


class RunExceptionsResponse(BaseModel):
    """All requested row-level exceptions for a run."""

    run_id: str
    exceptions: list[RunExceptionResponse]


class EmployeeRecordResponse(BaseModel):
    """One monthly payroll record in an employee summary."""

    model_config = ConfigDict(from_attributes=True)

    employee_id: str
    full_name: str
    period: str
    gross_salary: Decimal
    nssf: Decimal
    shif: Decimal
    housing_levy: Decimal
    taxable_pay: Decimal
    tax_before_relief: Decimal
    personal_relief: Decimal
    paye: Decimal


class EmployeeSummaryResponse(BaseModel):
    """Monthly payroll totals and detail for one KRA PIN."""

    kra_pin: str
    record_count: int
    total_gross_salary: Decimal
    total_nssf: Decimal
    total_shif: Decimal
    total_housing_levy: Decimal
    total_taxable_pay: Decimal
    total_tax_before_relief: Decimal
    total_personal_relief: Decimal
    total_paye: Decimal
    records: list[EmployeeRecordResponse]
