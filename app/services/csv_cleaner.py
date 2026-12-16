"""CSV row parsing, cleaning, normalization, and validation functions."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.core.config import TaxRules, load_tax_rules

REQUIRED_CSV_COLUMNS = (
    "employee_id",
    "full_name",
    "kra_pin",
    "period",
    "gross_salary",
)

_CURRENCY_PREFIX_RE = re.compile(r"^kes\s*", re.IGNORECASE)
_ISO_PERIOD_RE = re.compile(r"^(\d{4})-(\d{1,2})$")
_SLASH_PERIOD_RE = re.compile(r"^(\d{1,2})/(\d{4})$")
_CANONICAL_PERIOD_RE = re.compile(r"^(\d{4})-(\d{2})$")


@dataclass(frozen=True)
class RawCsvRow:
    """Single CSV data row with its original 1-based file line number."""

    line_number: int
    raw_data: dict[str, str]


@dataclass(frozen=True)
class CleanedPayrollRow:
    """Normalized and validated payroll row ready for deduplication and PAYE math."""

    line_number: int
    employee_id: str
    full_name: str
    kra_pin: str
    period: str
    gross_salary: Decimal
    department: str | None
    payment_date: str | None
    raw_row: dict[str, str]


@dataclass(frozen=True)
class RejectedRow:
    """Row rejected during CSV validation with line number and explicit reason."""

    line_number: int
    kra_pin: str | None
    period: str | None
    gross_salary: str | None
    reason: str
    raw_row: dict[str, str]


@dataclass(frozen=True)
class CleaningResult:
    """Summary of CSV ingestion, cleaning, and row-level validation."""

    total_read: int
    valid_rows: list[CleanedPayrollRow]
    rejected_rows: list[RejectedRow]


def decode_csv_bytes(content: bytes) -> str:
    """Decode raw CSV bytes (handling optional UTF-8 BOM) into text."""
    return content.decode("utf-8-sig")


def validate_csv_headers(fieldnames: list[str] | tuple[str, ...] | None) -> None:
    """Ensure all required payroll CSV headers are present."""
    if not fieldnames:
        raise ValueError("CSV file is empty or missing a header row.")
    normalized = {name.strip() for name in fieldnames if name}
    missing = [col for col in REQUIRED_CSV_COLUMNS if col not in normalized]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")


def read_csv_rows(csv_text: str) -> list[RawCsvRow]:
    """Parse CSV text into RawCsvRow records preserving 1-based line numbers."""
    reader = csv.DictReader(io.StringIO(csv_text))
    validate_csv_headers(reader.fieldnames)

    rows: list[RawCsvRow] = []
    for line_number, raw in enumerate(reader, start=2):
        cleaned_dict = {
            str(key).strip(): ("" if val is None else str(val))
            for key, val in raw.items()
            if key is not None
        }
        rows.append(RawCsvRow(line_number=line_number, raw_data=cleaned_dict))
    return rows


def trim_fields(raw_data: dict[str, str]) -> dict[str, str]:
    """Strip outer whitespace and collapse repeated internal spaces for every field."""
    return {key: " ".join(value.split()) for key, value in raw_data.items()}


def clean_kra_pin(raw_pin: str) -> str:
    """Normalize a KRA PIN by stripping whitespace and converting to uppercase."""
    return raw_pin.strip().upper()


def clean_gross_salary(raw_salary: str) -> Decimal | None:
    """Parse a gross salary string (removing KES prefix and commas) into Decimal."""
    text = raw_salary.strip()
    if not text:
        return None

    stripped = _CURRENCY_PREFIX_RE.sub("", text).replace(",", "").strip()
    if not stripped or any(ch in stripped.lower() for ch in ("e", "nan", "inf")):
        return None

    try:
        amount = Decimal(stripped)
    except InvalidOperation:
        return None

    return amount if amount.is_finite() else None


def normalize_period(raw_period: str) -> str | None:
    """Normalize supported period formats (YYYY-MM, MM/YYYY, Mon YYYY) to YYYY-MM."""
    text = " ".join(raw_period.strip().split())
    if not text:
        return None

    iso_match = _ISO_PERIOD_RE.match(text)
    if iso_match:
        year, month = iso_match.groups()
        return f"{year}-{int(month):02d}"

    slash_match = _SLASH_PERIOD_RE.match(text)
    if slash_match:
        month, year = slash_match.groups()
        return f"{year}-{int(month):02d}"

    for fmt in ("%b %Y", "%B %Y"):
        try:
            parsed = datetime.strptime(text, fmt)
            return f"{parsed.year:04d}-{parsed.month:02d}"
        except ValueError:
            continue

    return None


def validate_kra_pin(pin: str, rules: TaxRules) -> str | None:
    """Return an error reason if the cleaned KRA PIN is missing or invalid."""
    if not pin:
        return "Missing KRA PIN"
    if not rules.kra_pin_pattern.match(pin):
        return f"Invalid KRA PIN '{pin}' (expected A or P, 9 digits, capital letter)"
    return None


def validate_gross_salary(raw_salary: str, parsed_salary: Decimal | None) -> str | None:
    """Return an error reason if gross salary is missing, non-numeric, or <= 0."""
    if not raw_salary.strip():
        return "Missing gross salary"
    if parsed_salary is None:
        return f"Non-numeric gross salary '{raw_salary.strip()}'"
    if parsed_salary <= Decimal("0"):
        return f"Gross salary must be greater than 0 (got {parsed_salary})"
    return None


def validate_period(
    raw_period: str, normalized_period: str | None, rules: TaxRules
) -> str | None:
    """Return an error reason if period is missing, invalid, or outside the valid year."""
    if not raw_period.strip():
        return "Missing period"
    if normalized_period is None:
        return f"Unrecognized period format '{raw_period.strip()}'"

    match = _CANONICAL_PERIOD_RE.match(normalized_period)
    if not match:
        return f"Invalid period format '{normalized_period}'"

    year = int(match.group(1))
    month = int(match.group(2))
    if not 1 <= month <= 12:
        return f"Invalid month in period '{normalized_period}'"
    if year != rules.valid_year:
        return f"Period '{normalized_period}' is not in valid year {rules.valid_year}"
    return None


def clean_and_validate_row(
    raw_row: RawCsvRow, rules: TaxRules
) -> CleanedPayrollRow | RejectedRow:
    """Clean and validate a single RawCsvRow into a CleanedPayrollRow or RejectedRow."""
    trimmed = trim_fields(raw_row.raw_data)

    employee_id = trimmed.get("employee_id", "")
    full_name = trimmed.get("full_name", "")
    cleaned_pin = clean_kra_pin(trimmed.get("kra_pin", ""))
    raw_period = trimmed.get("period", "")
    normalized_period = normalize_period(raw_period)
    raw_salary = trimmed.get("gross_salary", "")
    parsed_salary = clean_gross_salary(raw_salary)

    errors: list[str] = []
    if not employee_id:
        errors.append("Missing employee_id")
    if not full_name:
        errors.append("Missing full_name")

    for err in (
        validate_kra_pin(cleaned_pin, rules),
        validate_gross_salary(raw_salary, parsed_salary),
        validate_period(raw_period, normalized_period, rules),
    ):
        if err is not None:
            errors.append(err)

    if errors:
        return RejectedRow(
            line_number=raw_row.line_number,
            kra_pin=cleaned_pin or None,
            period=normalized_period or (raw_period or None),
            gross_salary=raw_salary or None,
            reason="; ".join(errors),
            raw_row=raw_row.raw_data,
        )

    assert parsed_salary is not None
    assert normalized_period is not None

    return CleanedPayrollRow(
        line_number=raw_row.line_number,
        employee_id=employee_id,
        full_name=full_name,
        kra_pin=cleaned_pin,
        period=normalized_period,
        gross_salary=parsed_salary,
        department=trimmed.get("department") or None,
        payment_date=trimmed.get("payment_date") or None,
        raw_row=raw_row.raw_data,
    )


def clean_and_validate_csv(
    csv_text: str, rules: TaxRules | None = None
) -> CleaningResult:
    """Ingest, clean, and validate every row of a payroll CSV string."""
    active_rules = rules if rules is not None else load_tax_rules()
    raw_rows = read_csv_rows(csv_text)

    valid_rows: list[CleanedPayrollRow] = []
    rejected_rows: list[RejectedRow] = []

    for raw_row in raw_rows:
        outcome = clean_and_validate_row(raw_row, active_rules)
        if isinstance(outcome, CleanedPayrollRow):
            valid_rows.append(outcome)
        else:
            rejected_rows.append(outcome)

    return CleaningResult(
        total_read=len(raw_rows),
        valid_rows=valid_rows,
        rejected_rows=rejected_rows,
    )
