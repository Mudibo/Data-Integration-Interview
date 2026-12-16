"""Pure Decimal PAYE and statutory deduction calculation functions."""

from __future__ import annotations

import decimal
from dataclasses import dataclass
from decimal import Decimal

from app.core.config import TaxBand, TaxRules, load_tax_rules

_ZERO = Decimal("0.00")


@dataclass(frozen=True)
class PayeBreakdown:
    """Monthly statutory deductions, taxable pay, and PAYE summary."""

    gross_salary: Decimal
    nssf: Decimal
    shif: Decimal
    housing_levy: Decimal
    taxable_pay: Decimal
    tax_before_relief: Decimal
    personal_relief: Decimal
    paye: Decimal


def to_decimal_amount(value: Decimal | int | str) -> Decimal:
    """Convert an integer, string, or Decimal to Decimal while rejecting floats."""
    if isinstance(value, float):
        raise TypeError("Floating-point inputs are not permitted; pass Decimal, int, or str.")
    amount = value if isinstance(value, Decimal) else Decimal(str(value))
    if not amount.is_finite():
        raise ValueError(f"Gross salary must be a finite number: {value}")
    if amount < Decimal("0"):
        raise ValueError(f"Gross salary must be non-negative: {value}")
    return amount


def round_amount(value: Decimal, rules: TaxRules) -> Decimal:
    """Round a Decimal amount using the configured decimal places and rounding mode."""
    quantizer = Decimal(10) ** -rules.decimal_places
    rounding = getattr(decimal, rules.rounding_mode)
    return value.quantize(quantizer, rounding=rounding)


def calculate_nssf(gross_salary: Decimal, rules: TaxRules) -> Decimal:
    """Calculate monthly employee NSSF deduction, capped at the configured ceiling."""
    raw = round_amount(gross_salary * rules.nssf.rate, rules)
    return min(raw, round_amount(rules.nssf.cap, rules))


def calculate_shif(gross_salary: Decimal, rules: TaxRules) -> Decimal:
    """Calculate monthly SHIF deduction, respecting the configured minimum floor."""
    raw = round_amount(gross_salary * rules.shif.rate, rules)
    return max(raw, round_amount(rules.shif.minimum, rules))


def calculate_housing_levy(gross_salary: Decimal, rules: TaxRules) -> Decimal:
    """Calculate monthly affordable housing levy deduction."""
    return round_amount(gross_salary * rules.housing_levy.rate, rules)


def calculate_taxable_pay(
    gross_salary: Decimal,
    nssf: Decimal,
    shif: Decimal,
    housing_levy: Decimal,
    rules: TaxRules,
) -> Decimal:
    """Calculate monthly taxable pay after statutory deductions, floored at zero."""
    net = gross_salary - nssf - shif - housing_levy
    if net <= Decimal("0"):
        return round_amount(_ZERO, rules)
    return round_amount(net, rules)


def calculate_band_tax(remaining_taxable: Decimal, band: TaxBand) -> tuple[Decimal, Decimal]:
    """Compute tax for one progressive band and return (band_tax, remaining_taxable)."""
    if remaining_taxable <= Decimal("0"):
        return Decimal("0"), Decimal("0")

    if band.limit is None:
        taxable_in_band = remaining_taxable
    else:
        taxable_in_band = min(remaining_taxable, band.limit)

    band_tax = taxable_in_band * band.rate
    next_remaining = remaining_taxable - taxable_in_band
    return band_tax, next_remaining


def calculate_progressive_tax(taxable_pay: Decimal, rules: TaxRules) -> Decimal:
    """Compute total monthly tax before personal relief across all configured bands."""
    remaining = taxable_pay
    total_tax = Decimal("0")

    for band in rules.tax_bands:
        if remaining <= Decimal("0"):
            break
        band_tax, remaining = calculate_band_tax(remaining, band)
        total_tax += band_tax

    return round_amount(total_tax, rules)


def apply_personal_relief(tax_before_relief: Decimal, rules: TaxRules) -> Decimal:
    """Subtract monthly personal relief from gross tax, flooring PAYE at zero."""
    net_tax = tax_before_relief - round_amount(rules.personal_relief, rules)
    if net_tax <= Decimal("0"):
        return round_amount(_ZERO, rules)
    return round_amount(net_tax, rules)


def calculate_paye(
    gross_salary: Decimal | int | str,
    rules: TaxRules | None = None,
) -> PayeBreakdown:
    """Calculate the full monthly deduction and PAYE breakdown for a gross salary."""
    active_rules = rules if rules is not None else load_tax_rules()
    gross = round_amount(to_decimal_amount(gross_salary), active_rules)

    nssf = calculate_nssf(gross, active_rules)
    shif = calculate_shif(gross, active_rules)
    housing_levy = calculate_housing_levy(gross, active_rules)
    taxable_pay = calculate_taxable_pay(gross, nssf, shif, housing_levy, active_rules)
    tax_before_relief = calculate_progressive_tax(taxable_pay, active_rules)
    relief = round_amount(active_rules.personal_relief, active_rules)
    paye = apply_personal_relief(tax_before_relief, active_rules)

    return PayeBreakdown(
        gross_salary=gross,
        nssf=nssf,
        shif=shif,
        housing_levy=housing_levy,
        taxable_pay=taxable_pay,
        tax_before_relief=tax_before_relief,
        personal_relief=relief,
        paye=paye,
    )
