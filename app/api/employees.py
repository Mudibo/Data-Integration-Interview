"""Employee monthly PAYE summary endpoints."""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException

from app.api.auth_dependencies import require_normal_user
from sqlalchemy.orm import Session

from app.api.dependencies import get_app_settings
from app.core.config import Settings, load_tax_rules
from app.db.repositories import get_employee_records
from app.db.session import get_db
from app.schemas import EmployeeRecordResponse, EmployeeSummaryResponse
from app.services.csv_cleaner import validate_kra_pin

router = APIRouter(
    prefix="/employees",
    tags=["employees"],
    dependencies=[Depends(require_normal_user)],
)


@router.get("/{pin}/summary", response_model=EmployeeSummaryResponse)
def employee_summary(
    pin: str,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> EmployeeSummaryResponse:
    """Return stored monthly deductions and aggregate totals for a valid KRA PIN."""
    kra_pin = pin.strip().upper()
    rules = load_tax_rules(settings.tax_rules_path)
    pin_error = validate_kra_pin(kra_pin, rules)
    if pin_error is not None:
        raise HTTPException(status_code=422, detail=pin_error)

    records = get_employee_records(session, kra_pin)
    if not records:
        raise HTTPException(
            status_code=404, detail=f"No payroll records found for KRA PIN {kra_pin}."
        )

    return EmployeeSummaryResponse(
        kra_pin=kra_pin,
        record_count=len(records),
        total_gross_salary=sum(
            (record.gross_salary for record in records), Decimal("0.00")
        ),
        total_nssf=sum((record.nssf for record in records), Decimal("0.00")),
        total_shif=sum((record.shif for record in records), Decimal("0.00")),
        total_housing_levy=sum(
            (record.housing_levy for record in records), Decimal("0.00")
        ),
        total_taxable_pay=sum(
            (record.taxable_pay for record in records), Decimal("0.00")
        ),
        total_tax_before_relief=sum(
            (record.tax_before_relief for record in records), Decimal("0.00")
        ),
        total_personal_relief=sum(
            (record.personal_relief for record in records), Decimal("0.00")
        ),
        total_paye=sum((record.paye for record in records), Decimal("0.00")),
        records=[
            EmployeeRecordResponse.model_validate(record) for record in records
        ],
    )
