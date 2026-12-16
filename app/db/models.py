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
            "status IN ('processing', 'completed', 'partial_submission', 'failed')",
            name="ck_runs_status",
        ),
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
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    completed_at: Mapped[datetime | None] = mapped_column(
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


class PayrollRecord(Base):
    """Validated, deduplicated employee payroll record with calculated PAYE."""

    __tablename__ = "payroll_records"
    __table_args__ = (
        UniqueConstraint("kra_pin", "period", name="uq_payroll_pin_period"),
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
