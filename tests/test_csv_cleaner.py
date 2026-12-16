"""Unit tests for CSV cleaning, normalization, validation, and deduplication."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from app.core.config import load_tax_rules
from app.services.csv_cleaner import (
    clean_and_validate_csv,
    clean_gross_salary,
    clean_kra_pin,
    normalize_period,
    trim_fields,
    validate_gross_salary,
    validate_kra_pin,
    validate_period,
)
from app.services.deduplicator import deduplicate_rows


def test_clean_kra_pin_and_trim_fields() -> None:
    """Verify whitespace trimming and KRA PIN uppercasing."""
    assert clean_kra_pin("  a881836553q ") == "A881836553Q"
    trimmed = trim_fields({"full_name": "  Mercy   Achieng ", "kra_pin": " P625763863X "})
    assert trimmed == {"full_name": "Mercy Achieng", "kra_pin": "P625763863X"}


@pytest.mark.parametrize(
    ("raw_salary", "expected"),
    [
        ("48000", Decimal("48000")),
        ("KES 62,000", Decimal("62000")),
        ("  kes  180,000.50 ", Decimal("180000.50")),
        ("-45000", Decimal("-45000")),
        ("0", Decimal("0")),
        ("abc", None),
        ("", None),
        ("1e5", None),
    ],
)
def test_clean_gross_salary(raw_salary: str, expected: Decimal | None) -> None:
    """Verify currency prefix/comma cleaning and non-numeric rejection."""
    assert clean_gross_salary(raw_salary) == expected


@pytest.mark.parametrize(
    ("raw_period", "expected"),
    [
        ("2026-08", "2026-08"),
        ("Aug 2026", "2026-08"),
        ("August 2026", "2026-08"),
        ("09/2026", "2026-09"),
        ("2026-13", "2026-13"),
        ("2027-01", "2027-01"),
        ("", None),
        ("invalid", None),
    ],
)
def test_normalize_period(raw_period: str, expected: str | None) -> None:
    """Verify supported period formats normalize cleanly to YYYY-MM."""
    assert normalize_period(raw_period) == expected


def test_validation_helpers_return_clear_reasons() -> None:
    """Verify PIN, salary, and period validators return descriptive errors."""
    rules = load_tax_rules()

    assert validate_kra_pin("A347712782A", rules) is None
    assert validate_kra_pin("P698935572H", rules) is None
    assert "Missing" in (validate_kra_pin("", rules) or "")
    assert "Invalid KRA PIN" in (validate_kra_pin("A12345678", rules) or "")
    assert "Invalid KRA PIN" in (validate_kra_pin("B1234567890C", rules) or "")
    assert "Invalid KRA PIN" in (validate_kra_pin("12345678901", rules) or "")

    assert validate_gross_salary("48000", Decimal("48000")) is None
    assert "Missing" in (validate_gross_salary("", None) or "")
    assert "Non-numeric" in (validate_gross_salary("abc", None) or "")
    assert "greater than 0" in (validate_gross_salary("0", Decimal("0")) or "")
    assert "greater than 0" in (validate_gross_salary("-45000", Decimal("-45000")) or "")

    assert validate_period("2026-08", "2026-08", rules) is None
    assert "Missing" in (validate_period("", None, rules) or "")
    assert "Invalid month" in (validate_period("2026-13", "2026-13", rules) or "")
    assert "2026" in (validate_period("2027-01", "2027-01", rules) or "")


def test_clean_csv_missing_required_headers_raises() -> None:
    """Verify missing required CSV header columns fail explicitly."""
    with pytest.raises(ValueError, match="missing required columns"):
        clean_and_validate_csv("employee_id,full_name\nE100,Test User\n")


def test_in_file_and_cross_run_deduplication_and_conflicts() -> None:
    """Verify duplicate dropping, in-file conflict withholding, and cross-run checks."""
    csv_text = "\n".join(
        [
            "employee_id,full_name,kra_pin,period,gross_salary,department,payment_date",
            "E100,Jane Doe,A111111111B,2026-08,50000,IT,2026-08-28",
            "E100,Jane Doe,a111111111b,Aug 2026,50000,IT,2026-08-28",
            "E101,John Doe,P222222222C,2026-09,60000,HR,2026-09-28",
            "E101,John Doe,P222222222C,09/2026,65000,HR,2026-09-28",
            "E102,Mary Ann,A333333333D,2026-10,70000,Ops,2026-10-28",
            "E103,Bob Kim,P444444444E,2026-10,80000,Ops,2026-10-28",
        ]
    )
    cleaned = clean_and_validate_csv(csv_text)
    assert cleaned.total_read == 6
    assert len(cleaned.valid_rows) == 6

    existing = {
        ("A333333333D", "2026-10"): Decimal("70000.00"),
        ("P444444444E", "2026-10"): Decimal("75000.00"),
    }
    dedup = deduplicate_rows(cleaned.valid_rows, existing_salaries=existing)

    assert [row.kra_pin for row in dedup.records_to_load] == ["A111111111B"]
    assert [dup.row.line_number for dup in dedup.duplicates] == [3, 6]
    assert [conf.row.line_number for conf in dedup.conflicts] == [4, 5, 7]


def test_payroll_sample_csv_exact_audit_counts() -> None:
    """Verify payroll_sample.csv produces exact expected clean, rejected, duplicate, and conflict counts."""
    sample_path = Path(__file__).resolve().parents[1] / "payroll_sample.csv"
    csv_text = sample_path.read_text(encoding="utf-8")

    cleaned = clean_and_validate_csv(csv_text)
    dedup = deduplicate_rows(cleaned.valid_rows)

    assert cleaned.total_read == 64
    assert len(cleaned.rejected_rows) == 11
    assert len(dedup.duplicates) == 2
    assert len(dedup.conflicts) == 4
    assert len(dedup.records_to_load) == 47

    assert [row.line_number for row in cleaned.rejected_rows] == [
        4, 7, 10, 24, 27, 32, 37, 40, 46, 49, 54
    ]
    assert [dup.row.line_number for dup in dedup.duplicates] == [62, 63]
    assert [conf.row.line_number for conf in dedup.conflicts] == [42, 64, 52, 65]

    # Verify cross-run second pass loads 0 new rows and preserves in-file conflicts
    stored = {
        (row.kra_pin, row.period): row.gross_salary for row in dedup.records_to_load
    }
    second_pass = deduplicate_rows(cleaned.valid_rows, existing_salaries=stored)
    assert len(second_pass.records_to_load) == 0
    assert len(second_pass.duplicates) == 49
    assert len(second_pass.conflicts) == 4
