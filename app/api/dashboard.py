"""Lightweight HTML dashboard route."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.api.auth_dependencies import require_normal_user
from app.core.config import PROJECT_ROOT
from app.db.repositories import (
    get_batches_for_run,
    get_exceptions_for_run,
    get_gateway_rejections_for_run,
    list_runs,
)
from app.db.session import get_db

router = APIRouter(tags=["dashboard"], dependencies=[Depends(require_normal_user)])
templates = Jinja2Templates(directory=str(PROJECT_ROOT / "app" / "templates"))


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request, session: Session = Depends(get_db)) -> HTMLResponse:
    """Render recent payroll runs, audit exceptions, and gateway receipts."""
    dashboard_runs = []
    for run in list_runs(session, limit=50):
        exceptions = get_exceptions_for_run(
            session, run.id, include_duplicates=True
        )
        batches = get_batches_for_run(session, run.id)
        gateway_rejections = get_gateway_rejections_for_run(session, run.id)
        dashboard_runs.append(
            {
                "run": run,
                "exceptions": exceptions[:3],
                "exception_count": len(exceptions),
                "batches": batches,
                "gateway_rejection_count": len(gateway_rejections),
            }
        )
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"runs": dashboard_runs},
    )
