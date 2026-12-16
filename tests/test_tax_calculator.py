"""Unit tests for pure Decimal PAYE calculation rules."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from app.core.config import load_tax_rules
from app.services.tax_calculator import (
    calculate_housing_levy,
    calculate_nssf,
    calculate_paye,
    calculate_progressive_tax,
    calculate_shif,
    round_amount,
)


@pytest.mark.parametrize(
    ("gross", "nssf", "shif", "housing", "taxable", "tax_before_relief", "paye"),
    [
        (
            Decimal("20000.00"),
            Decimal("1200.00"),
            Decimal("550.00"),
            Decimal("300.00"),
            Decimal("17950.00"),
            Decimal("1795.00"),
            Decimal("0.00"),
        ),
        (
            Decimal("30000.00"),
            Decimal("1800.00"),
            Decimal("825.00"),
            Decimal("450.00"),
            Decimal("26925.00"),
            Decimal("3131.25"),
            Decimal("731.25"),
        ),
        (
            Decimal("85000.00"),
            Decimal("4320.00"),
            Decimal("2337.50"),
            Decimal("1275.00"),
            Decimal("77067.50"),
            Decimal("17903.60"),
            Decimal("15503.60"),
        ),
        (
            Decimal("1000000.00"),
            Decimal("4320.00"),
            Decimal("27500.00"),
            Decimal("15000.00"),
            Decimal("953180.00"),
            Decimal("295896.35"),
            Decimal("293496.35"),
        ),
    ],
)
def test_spec_examples_match_to_the_cent(
    gross: Decimal,
    nssf: Decimal,
    shif: Decimal,
    housing: Decimal,
    taxable: Decimal,
    tax_before_relief: Decimal,
    paye: Decimal,
) -> None:
    """Verify all four specification examples match exact cent-level expected results."""
    result = calculate_paye(gross)
    assert result.gross_salary == gross
    assert result.nssf == nssf
    assert result.shif == shif
    assert result.housing_levy == housing
    assert result.taxable_pay == taxable
    assert result.tax_before_relief == tax_before_relief
    assert result.paye == paye


@pytest.mark.parametrize(
    ("taxable_pay", "expected_tax"),
    [
        (Decimal("0.00"), Decimal("0.00")),
        (Decimal("24000.00"), Decimal("2400.00")),
        (Decimal("24000.01"), Decimal("2400.00")),
        (Decimal("24000.02"), Decimal("2400.01")),
        (Decimal("32333.00"), Decimal("4483.25")),
        (Decimal("32333.01"), Decimal("4483.25")),
        (Decimal("32333.02"), Decimal("4483.26")),
        (Decimal("500000.00"), Decimal("144783.35")),
        (Decimal("500000.02"), Decimal("144783.36")),
        (Decimal("800000.00"), Decimal("242283.35")),
        (Decimal("800001.00"), Decimal("242283.70")),
    ],
)
def test_progressive_tax_band_boundaries(
    taxable_pay: Decimal, expected_tax: Decimal
) -> None:
    """Verify progressive tax calculations on and immediately across band boundaries."""
    rules = load_tax_rules()
    assert calculate_progressive_tax(taxable_pay, rules) == expected_tax


def test_nssf_cap_and_shif_minimum_floors() -> None:
    """Verify NSSF ceiling at 4,320 and SHIF minimum floor at 300."""
    rules = load_tax_rules()
    assert calculate_nssf(Decimal("72000.00"), rules) == Decimal("4320.00")
    assert calculate_nssf(Decimal("120000.00"), rules) == Decimal("4320.00")
    assert calculate_shif(Decimal("10000.00"), rules) == Decimal("300.00")
    assert calculate_shif(Decimal("12000.00"), rules) == Decimal("330.00")


def test_taxable_pay_and_paye_never_below_zero() -> None:
    """Verify very small or zero salaries never produce negative taxable pay or PAYE."""
    zero_result = calculate_paye(Decimal("0.00"))
    assert zero_result.taxable_pay == Decimal("0.00")
    assert zero_result.paye == Decimal("0.00")

    tiny_result = calculate_paye(Decimal("200.00"))
    assert tiny_result.shif == Decimal("300.00")
    assert tiny_result.taxable_pay == Decimal("0.00")
    assert tiny_result.paye == Decimal("0.00")


def test_half_up_rounding() -> None:
    """Verify exact half-up rounding behavior at .xx5 boundaries."""
    rules = load_tax_rules()
    assert round_amount(Decimal("10.005"), rules) == Decimal("10.01")
    assert round_amount(Decimal("10.004"), rules) == Decimal("10.00")
    assert calculate_housing_levy(Decimal("333.00"), rules) == Decimal("5.00")


def test_rejects_float_and_negative_or_non_finite_inputs() -> None:
    """Verify floats and invalid negative/NaN inputs are rejected explicitly."""
    with pytest.raises(TypeError):
        calculate_paye(50000.0)  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        calculate_paye(Decimal("-1.00"))

    with pytest.raises(ValueError):
        calculate_paye(Decimal("NaN"))


def test_custom_tax_rules_override() -> None:
    """Verify calculation functions honor modified external TaxRules config."""
    base_rules = load_tax_rules()
    custom_rules = replace(base_rules, personal_relief=Decimal("3000.00"))
    result = calculate_paye(Decimal("30000.00"), rules=custom_rules)
    assert result.tax_before_relief == Decimal("3131.25")
    assert result.personal_relief == Decimal("3000.00")
    assert result.paye == Decimal("131.25")
