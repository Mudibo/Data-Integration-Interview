"""Pydantic response models for API endpoints."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

RunStatus = Literal[
    "draft", "processing", "completed", "partial_submission", "failed", "correction_pending"
]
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
    deleted_at: datetime | None = None
    draft_rows: list[DraftRowResponse] = Field(default_factory=list)


class DraftRowInput(BaseModel):
    """One editable row sent while replacing draft data."""

    row_id: str | None = None
    data: dict[str, str]


class DraftRowsUpdate(BaseModel):
    """Replacement set of rows for a draft payroll run."""

    rows: list[DraftRowInput] = Field(max_length=5000)


class DraftRowResponse(BaseModel):
    """Persisted editable row with stable identifier and validation feedback."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    row_order: int
    row_data: dict[str, str]
    validation_errors: list[str]


class CorrectionResponse(BaseModel):
    """Created correction run and its audit linkage."""

    correction_id: int
    run_id: str
    original_run_id: str
    status: Literal["correction_pending"]
    reason: str
    created_at: datetime
    rows_read: int
    rows_loaded: int
    rows_rejected: int
    records: list[CorrectionPayrollRecordResponse] = Field(default_factory=list)


class CorrectionPayrollRecordResponse(BaseModel):
    """Calculated replacement payroll row returned for correction review."""

    model_config = ConfigDict(from_attributes=True)

    employee_id: str
    full_name: str
    kra_pin: str
    period: str
    department: str | None
    payment_date: str | None
    gross_salary: Decimal
    nssf: Decimal
    shif: Decimal
    housing_levy: Decimal
    taxable_pay: Decimal
    tax_before_relief: Decimal
    personal_relief: Decimal
    paye: Decimal


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)


class OtpVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    challenge_id: str = Field(min_length=1, max_length=64)
    otp: str = Field(min_length=6, max_length=10)


class OtpResendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    challenge_id: str = Field(min_length=1, max_length=64)


class OtpChallengeResponse(BaseModel):
    challenge_id: str
    masked_destination: str
    expires_in_seconds: int


class AccessTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class CurrentUserResponse(BaseModel):
    id: str
    email: str
    role: Literal["superadmin", "payroll_admin"]
    active: bool
    must_change_password: bool


class InvitationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)


class InvitationResponse(BaseModel):
    id: str
    email: str
    expires_at: datetime
    status: Literal["pending", "expired", "revoked"]


class RegistrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=20, max_length=256)
    password: str = Field(min_length=12, max_length=1024)


class AdminResponse(BaseModel):
    id: str
    email: str
    role: Literal["superadmin", "payroll_admin"]
    active: bool
    must_change_password: bool
    created_at: datetime


class AdminStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active: bool


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)


class PasswordResetConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=20, max_length=256)
    new_password: str = Field(min_length=12, max_length=1024)


class PasswordChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str | None = Field(default=None, max_length=1024)
    new_password: str = Field(min_length=12, max_length=1024)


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


DemoRunStatus = Literal["completed", "partial_submission", "failed"]


class DemoProcessingVolumeResponse(BaseModel):
    """Daily synthetic processing totals shown in the public demo."""

    date: str
    runs: int
    rows_loaded: int


class DemoOverviewResponse(BaseModel):
    """Aggregate counts for the isolated synthetic dataset."""

    total_runs: int
    completed_runs: int
    partial_submission_runs: int
    failed_runs: int
    rows_read: int
    rows_loaded: int
    rows_rejected: int
    processing_volume: list[DemoProcessingVolumeResponse]


class DemoRunSummaryResponse(BaseModel):
    """Non-identifying summary of one synthetic payroll run."""

    id: str
    filename: str
    status: DemoRunStatus
    rows_read: int
    rows_loaded: int
    rows_rejected: int
    duplicates_dropped: int
    conflicts: int
    created_at: datetime
    completed_at: datetime | None


class DemoPaginatedRunsResponse(BaseModel):
    """One filtered page of synthetic demo run summaries."""

    items: list[DemoRunSummaryResponse]
    total: int
    limit: int
    offset: int


class DemoGatewayReceiptResponse(BaseModel):
    """Sanitized mock gateway result for a synthetic run."""

    batch_index: int
    status: BatchStatus
    accepted_count: int
    rejected_count: int
    receipt: str | None


class DemoRunDetailResponse(DemoRunSummaryResponse):
    """Synthetic run summary with safe validation examples and mock receipts."""

    validation_examples: list[str]
    gateway_receipts: list[DemoGatewayReceiptResponse]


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
