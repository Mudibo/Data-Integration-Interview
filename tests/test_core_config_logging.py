"""Unit tests for core configuration loading and structured JSON logging."""

from __future__ import annotations

import json
import logging
from decimal import Decimal

import pytest

from app.core.config import Settings, load_tax_rules, resolve_project_path
from app.core.logging import JsonLogFormatter, configure_logging, get_logger


def test_settings_defaults() -> None:
    """Verify default settings load without requiring a .env file."""
    settings = Settings(_env_file=None)
    assert settings.batch_size == 10
    assert settings.max_gateway_retries == 5
    assert settings.gateway_url == "http://127.0.0.1:8099"
    assert settings.tax_rules_path == "config/tax_rules.json"


def test_load_tax_rules_from_config() -> None:
    """Verify tax_rules.json parses into Decimal values and compiled regex."""
    rules = load_tax_rules()
    assert rules.currency == "KES"
    assert rules.valid_year == 2026
    assert rules.nssf.rate == Decimal("0.06")
    assert rules.nssf.cap == Decimal("4320.00")
    assert rules.shif.rate == Decimal("0.0275")
    assert rules.shif.minimum == Decimal("300.00")
    assert rules.housing_levy.rate == Decimal("0.015")
    assert rules.personal_relief == Decimal("2400.00")
    assert len(rules.tax_bands) == 5
    assert rules.kra_pin_pattern.match("A347712782A") is not None
    assert rules.kra_pin_pattern.match("B123456789C") is None


def test_load_tax_rules_missing_file_raises() -> None:
    """Verify missing configuration path raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        load_tax_rules("config/does_not_exist.json")


def test_resolve_project_path_relative_and_absolute() -> None:
    """Verify relative paths resolve under project root while absolute paths stay intact."""
    relative = resolve_project_path("config/tax_rules.json")
    assert relative.is_absolute()
    assert relative.exists()
    assert resolve_project_path(relative) == relative


def test_json_log_formatter_includes_extra_fields() -> None:
    """Verify structured log output is valid JSON with custom context fields."""
    formatter = JsonLogFormatter()
    record = logging.LogRecord(
        name="etaxfiler.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Batch submitted",
        args=(),
        exc_info=None,
    )
    record.run_id = "run-123"
    record.batch_index = 2

    parsed = json.loads(formatter.format(record))
    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "etaxfiler.test"
    assert parsed["message"] == "Batch submitted"
    assert parsed["run_id"] == "run-123"
    assert parsed["batch_index"] == 2
    assert "timestamp" in parsed


def test_configure_logging_sets_level_and_handler() -> None:
    """Verify configure_logging attaches a single JSON-formatted handler."""
    configure_logging("DEBUG")
    root = logging.getLogger()
    assert root.level == logging.DEBUG
    assert len(root.handlers) == 1
    assert isinstance(root.handlers[0].formatter, JsonLogFormatter)
    assert get_logger("etaxfiler.core").name == "etaxfiler.core"
