"""Public demo API isolation, filtering, and output safety tests."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.api.auth_dependencies import get_current_user
from app.core.config import Settings
from app.db.models import GatewayBatch, PayrollRecord, Run, RunException, User
from app.db.session import build_engine, create_all_tables, get_session_factory
from app.main import create_app
from scripts.seed_demo_data import DEMO_RUN_COUNT, seed_demo_data


@pytest.fixture()
def demo_session_factory() -> Iterator[sessionmaker]:
    engine = build_engine("sqlite:///:memory:")
    create_all_tables(engine)
    yield get_session_factory(engine)
    engine.dispose()


def _create_demo_app(
    db_session,
    demo_factory: sessionmaker | None,
    *,
    demo_url: str | None = "sqlite:///demo.sqlite",
):
    settings = Settings(
        _env_file=None,
        database_url="sqlite:///main.sqlite",
        demo_database_url=demo_url,
    )
    return create_app(
        settings=settings,
        session_factory=get_session_factory(db_session.get_bind()),
        demo_session_factory=demo_factory,
    )


def test_public_demo_reads_only_demo_database_and_returns_sanitized_data(
    db_session, demo_session_factory: sessionmaker
) -> None:
    created_at = datetime(2026, 12, 1, tzinfo=timezone.utc)
    db_session.add(
        Run(
            id="operational-private-run",
            filename="private-payroll.csv",
            file_hash="private",
            status="completed",
        )
    )
    demo_session = demo_session_factory()
    demo_session.add(
        Run(
            id="demo-run-safe",
            filename="synthetic-payroll.csv",
            file_hash="synthetic",
            status="completed",
            rows_read=12,
            rows_loaded=9,
            rows_rejected=1,
            duplicates_dropped=1,
            conflicts=1,
            is_demo=True,
            created_at=created_at,
            completed_at=created_at,
        )
    )
    demo_session.add(
        RunException(
            run_id="demo-run-safe",
            line_number=2,
            exception_type="rejected",
            kra_pin="PRIVATE-KRA-PIN",
            period="PRIVATE-PERIOD",
            reason="PRIVATE-VALIDATION-DETAIL",
            raw_row={"full_name": "PRIVATE-EMPLOYEE-NAME"},
        )
    )
    demo_session.add(
        GatewayBatch(
            run_id="demo-run-safe",
            batch_index=0,
            idempotency_key="demo-batch-safe",
            record_count=9,
            payload={"synthetic_demo": True},
            status="submitted",
            accepted_count=9,
            rejected_count=0,
            receipt="DEMO-RECEIPT-001",
        )
    )
    demo_session.commit()
    demo_session.close()

    app = _create_demo_app(db_session, demo_session_factory)
    with TestClient(app) as client:
        overview = client.get("/demo/overview")
        page = client.get("/demo/runs")
        detail = client.get("/demo/runs/demo-run-safe")
        report = client.get("/demo/reports/sample")
        html_report = client.get("/demo/reports/sample?format=html")

        assert overview.status_code == page.status_code == 200
        assert overview.json()["total_runs"] == 1
        assert overview.json()["rows_loaded"] == 9
        assert page.json()["total"] == 1
        assert page.json()["items"][0]["id"] == "demo-run-safe"
        assert detail.status_code == 200
        detail_json = detail.json()
        assert detail_json["gateway_receipts"][0]["receipt"] == "DEMO-RECEIPT-001"
        assert len(detail_json["validation_examples"]) == 3
        assert "file_hash" not in detail_json
        assert "PRIVATE-KRA-PIN" not in detail.text
        assert "PRIVATE-PERIOD" not in detail.text
        assert "PRIVATE-VALIDATION-DETAIL" not in detail.text
        assert "PRIVATE-EMPLOYEE-NAME" not in detail.text
        assert report.status_code == 200
        assert "Synthetic payroll run report" in report.text
        assert "PRIVATE-EMPLOYEE-NAME" not in report.text
        assert html_report.status_code == 200
        assert "Demo data — read only" in html_report.text

        assert client.get("/demo/runs/operational-private-run").status_code == 404
        assert client.get("/runs").status_code == 401
        assert client.post("/runs/drafts").status_code == 401
        assert client.post("/demo/runs").status_code == 405


def test_authenticated_operational_routes_exclude_demo_marked_records(
    db_session, demo_session_factory: sessionmaker
) -> None:
    db_session.add_all(
        [
            Run(
                id="operational-run",
                filename="synthetic-operational-test.csv",
                file_hash="operational",
                status="completed",
            ),
            Run(
                id="demo-run-in-main",
                filename="synthetic-payroll.csv",
                file_hash="synthetic",
                status="completed",
                is_demo=True,
            ),
        ]
    )
    db_session.flush()
    db_session.add(
        PayrollRecord(
            run_id="demo-run-in-main",
            employee_id="synthetic-employee",
            full_name="PRIVATE-SYNTHETIC-NAME",
            kra_pin="A111111111B",
            period="2026-01",
            gross_salary=Decimal("50000"),
            nssf=Decimal("1000"),
            shif=Decimal("1000"),
            housing_levy=Decimal("750"),
            taxable_pay=Decimal("47250"),
            tax_before_relief=Decimal("8000"),
            personal_relief=Decimal("2400"),
            paye=Decimal("5600"),
        )
    )
    db_session.commit()

    app = _create_demo_app(db_session, demo_session_factory)
    test_user = User(
        id="test-user",
        email="test@example.com",
        password_hash="test-only",
        role="payroll_admin",
        active=True,
        must_change_password=False,
    )
    app.dependency_overrides[get_current_user] = lambda: test_user
    with TestClient(app) as client:
        run_page = client.get("/runs")
        hidden_run = client.get("/runs/demo-run-in-main")
        hidden_employee = client.get("/employees/A111111111B/summary")

    assert run_page.status_code == 200
    assert run_page.json()["total"] == 1
    assert run_page.json()["items"][0]["id"] == "operational-run"
    assert hidden_run.status_code == 404
    assert hidden_employee.status_code == 404


def test_demo_search_filters_and_paginates_five_thousand_seeded_runs(
    db_session, demo_session_factory: sessionmaker
) -> None:
    demo_session = demo_session_factory()
    assert DEMO_RUN_COUNT == 5000
    assert seed_demo_data(demo_session) == DEMO_RUN_COUNT
    demo_session.close()

    app = _create_demo_app(db_session, demo_session_factory)
    with TestClient(app) as client:
        first_page = client.get("/demo/runs?limit=100&status=completed")
        matching_run = client.get(
            "/demo/runs?limit=1&search=synthetic-payroll-04999.csv"
        )

    assert first_page.status_code == matching_run.status_code == 200
    assert len(first_page.json()["items"]) == 100
    assert first_page.json()["total"] == 4000
    assert matching_run.json()["total"] == 1
    assert matching_run.json()["items"][0]["id"] == "demo-run-04999"


@pytest.mark.parametrize(
    "query",
    ["limit=0", "limit=101", "offset=-1", "status=draft", "status=processing"],
)
def test_demo_run_search_rejects_invalid_filters(
    db_session, demo_session_factory: sessionmaker, query: str
) -> None:
    app = _create_demo_app(db_session, demo_session_factory)
    with TestClient(app) as client:
        response = client.get(f"/demo/runs?{query}")

    assert response.status_code == 422


def test_demo_routes_fail_closed_without_demo_database(
    db_session,
) -> None:
    app = _create_demo_app(db_session, None, demo_url=None)
    with TestClient(app) as client:
        response = client.get("/demo/overview")

    assert response.status_code == 503
    assert response.json()["detail"] == "The public demo is not configured."


def test_app_rejects_a_demo_url_that_targets_the_primary_database(
    db_session,
) -> None:
    settings = Settings(
        _env_file=None,
        database_url="sqlite:///./same.sqlite",
        demo_database_url="sqlite:///same.sqlite",
    )

    with pytest.raises(ValueError, match="separate from DATABASE_URL"):
        create_app(
            settings=settings,
            session_factory=get_session_factory(db_session.get_bind()),
            demo_session_factory=get_session_factory(db_session.get_bind()),
        )
