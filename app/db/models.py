"""SQLAlchemy ORM models aligned with Supabase PostgreSQL migrations."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


_PK_INT = BigInteger().with_variant(Integer, "sqlite")
_JSON_TYPE = JSON().with_variant(JSONB, "postgresql")
_MONEY_TYPE = Numeric(14, 2, asdecimal=True)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


class Run(Base):
    """Pipeline execution metadata and summary counts."""

    __tablename__ = "runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'processing', 'completed', 'partial_submission', 'failed', 'correction_pending')",
            name="ck_runs_status",
        ),
        Index("ix_runs_created_at", "created_at"),
        Index("ix_runs_status_created_at", "status", "created_at"),
        Index("ix_runs_is_demo_created_at", "is_demo", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    file_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="processing")
    rows_read: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_loaded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_rejected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates_dropped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conflicts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    payroll_records: Mapped[list[PayrollRecord]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    exceptions: Mapped[list[RunException]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    gateway_batches: Mapped[list[GatewayBatch]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    draft_rows: Mapped[list[DraftRow]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class PayrollRecord(Base):
    """Validated, deduplicated employee payroll record with calculated PAYE."""

    __tablename__ = "payroll_records"
    __table_args__ = (
        UniqueConstraint("run_id", "kra_pin", "period", name="uq_payroll_run_pin_period"),
    )

    id: Mapped[int] = mapped_column(_PK_INT, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    employee_id: Mapped[str] = mapped_column(String(64), nullable=False)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    kra_pin: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    period: Mapped[str] = mapped_column(String(16), nullable=False)
    department: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payment_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    gross_salary: Mapped[Decimal] = mapped_column(_MONEY_TYPE, nullable=False)
    nssf: Mapped[Decimal] = mapped_column(_MONEY_TYPE, nullable=False)
    shif: Mapped[Decimal] = mapped_column(_MONEY_TYPE, nullable=False)
    housing_levy: Mapped[Decimal] = mapped_column(_MONEY_TYPE, nullable=False)
    taxable_pay: Mapped[Decimal] = mapped_column(_MONEY_TYPE, nullable=False)
    tax_before_relief: Mapped[Decimal] = mapped_column(_MONEY_TYPE, nullable=False)
    personal_relief: Mapped[Decimal] = mapped_column(_MONEY_TYPE, nullable=False)
    paye: Mapped[Decimal] = mapped_column(_MONEY_TYPE, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    run: Mapped[Run] = relationship(back_populates="payroll_records")


class RunException(Base):
    """Row-level exception recorded during ingestion, validation, or deduplication."""

    __tablename__ = "run_exceptions"
    __table_args__ = (
        CheckConstraint(
            "exception_type IN ('rejected', 'duplicate', 'conflict')",
            name="ck_run_exceptions_type",
        ),
    )

    id: Mapped[int] = mapped_column(_PK_INT, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    exception_type: Mapped[str] = mapped_column(String(32), nullable=False)
    kra_pin: Mapped[str | None] = mapped_column(String(64), nullable=True)
    period: Mapped[str | None] = mapped_column(String(64), nullable=True)
    gross_salary: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    raw_row: Mapped[dict[str, Any]] = mapped_column(_JSON_TYPE, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    run: Mapped[Run] = relationship(back_populates="exceptions")


class GatewayBatch(Base):
    """Tax-authority gateway submission batch and receipt state."""

    __tablename__ = "gateway_batches"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'submitted', 'failed')",
            name="ck_gateway_batches_status",
        ),
    )

    id: Mapped[int] = mapped_column(_PK_INT, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batch_index: Mapped[int] = mapped_column(Integer, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(_JSON_TYPE, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    receipt: Mapped[str | None] = mapped_column(String(64), nullable=True)
    replayed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    accepted_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    run: Mapped[Run] = relationship(back_populates="gateway_batches")
    rejections: Mapped[list[GatewayRejection]] = relationship(
        back_populates="batch", cascade="all, delete-orphan"
    )


class GatewayRejection(Base):
    """Per-record rejection returned inside a gateway batch response."""

    __tablename__ = "gateway_rejections"

    id: Mapped[int] = mapped_column(_PK_INT, primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(
        _PK_INT, ForeignKey("gateway_batches.id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    record_index: Mapped[int] = mapped_column(Integer, nullable=False)
    kra_pin: Mapped[str] = mapped_column(String(32), nullable=False)
    period: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    batch: Mapped[GatewayBatch] = relationship(back_populates="rejections")


class DraftRow(Base):
    """Editable row persisted while a payroll upload remains a draft."""

    __tablename__ = "draft_rows"
    __table_args__ = (
        UniqueConstraint("run_id", "row_order", name="uq_draft_rows_run_order"),
        Index("ix_draft_rows_run_order", "run_id", "row_order"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False
    )
    row_order: Mapped[int] = mapped_column(Integer, nullable=False)
    row_data: Mapped[dict[str, Any]] = mapped_column(_JSON_TYPE, nullable=False)
    validation_errors: Mapped[list[str]] = mapped_column(_JSON_TYPE, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    run: Mapped[Run] = relationship(back_populates="draft_rows")


class Correction(Base):
    """Audit metadata linking a corrected payroll submission to its source run."""

    __tablename__ = "corrections"
    __table_args__ = (Index("ix_corrections_original_created", "original_run_id", "created_at"),)

    id: Mapped[int] = mapped_column(_PK_INT, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    original_run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("runs.id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    actor_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class User(Base):
    """Authenticated administrator account."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('superadmin', 'payroll_admin')", name="ck_users_role"),
        CheckConstraint("email = lower(email)", name="ck_users_email_normalized"),
        Index("ix_users_active_email", "active", "email"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class Invitation(Base):
    """Single-use, expiring invitation to register a payroll administrator."""

    __tablename__ = "invitations"
    __table_args__ = (Index("ix_invitations_email_expiry", "email", "expires_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    invited_by: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class LoginOtpChallenge(Base):
    """Expiring, single-use login OTP challenge."""

    __tablename__ = "login_otp_challenges"
    __table_args__ = (Index("ix_login_otp_user_expiry", "user_id", "expires_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class PasswordResetToken(Base):
    """Hashed single-use password-reset token."""

    __tablename__ = "password_reset_tokens"
    __table_args__ = (Index("ix_password_reset_user_expiry", "user_id", "expires_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class RefreshSession(Base):
    """Hashed rotating refresh token and its revocation family."""

    __tablename__ = "refresh_sessions"
    __table_args__ = (
        Index("ix_refresh_sessions_user_revoked", "user_id", "revoked_at"),
        Index("ix_refresh_sessions_family", "family_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    family_id: Mapped[str] = mapped_column(String(64), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class RateLimitEvent(Base):
    """Persisted rate-limit event with a keyed opaque subject identifier."""

    __tablename__ = "rate_limit_events"
    __table_args__ = (Index("ix_rate_limit_category_subject_time", "category", "subject_hash", "created_at"),)

    id: Mapped[int] = mapped_column(_PK_INT, primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    subject_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
