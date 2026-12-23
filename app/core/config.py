"""Application settings and externalized tax rules loader."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables and `.env`."""

    database_url: str = "sqlite:///./etaxfiler.db"
    demo_database_url: str | None = None
    test_database_url: str | None = None
    gateway_url: str = "http://127.0.0.1:8099"
    batch_size: int = 10
    max_gateway_retries: int = 5
    gateway_timeout_seconds: float = 10.0
    tax_rules_path: str = "config/tax_rules.json"
    processing_config_path: str = "config/processing.json"
    security_config_path: str = "config/security.json"
    bootstrap_superadmin_email: str | None = None
    bootstrap_superadmin_password: str | None = None
    jwt_signing_key: str | None = None
    otp_hmac_pepper: str | None = None
    resend_api_key: str | None = None
    resend_from: str | None = None
    app_base_url: str | None = None
    allowed_frontend_origins: str = ""
    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@dataclass(frozen=True)
class NssfRule:
    """Employee NSSF contribution parameters."""

    rate: Decimal
    cap: Decimal


@dataclass(frozen=True)
class ShifRule:
    """SHIF contribution parameters."""

    rate: Decimal
    minimum: Decimal


@dataclass(frozen=True)
class HousingLevyRule:
    """Affordable housing levy parameters."""

    rate: Decimal


@dataclass(frozen=True)
class TaxBand:
    """Single progressive PAYE tax band."""

    limit: Decimal | None
    rate: Decimal


@dataclass(frozen=True)
class TaxRules:
    """Complete externalized payroll validation and PAYE rule set."""

    currency: str
    valid_year: int
    paye_algorithm: str
    kra_pin_pattern: re.Pattern[str]
    rounding_mode: str
    decimal_places: int
    nssf: NssfRule
    shif: ShifRule
    housing_levy: HousingLevyRule
    personal_relief: Decimal
    tax_bands: tuple[TaxBand, ...]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


def resolve_project_path(raw_path: str | Path) -> Path:
    """Resolve a relative path against the repository root directory."""
    candidate = Path(raw_path)
    if candidate.is_absolute():
        return candidate
    return PROJECT_ROOT / candidate


def read_json_file(file_path: Path) -> dict[str, Any]:
    """Read and parse a JSON file from disk."""
    if not file_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {file_path}")
    with file_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def parse_tax_band(raw_band: dict[str, Any]) -> TaxBand:
    """Convert a raw tax band dictionary into a typed TaxBand."""
    raw_limit = raw_band.get("limit")
    limit = Decimal(str(raw_limit)) if raw_limit is not None else None
    rate = Decimal(str(raw_band["rate"]))
    return TaxBand(limit=limit, rate=rate)


def build_tax_rules(raw: dict[str, Any]) -> TaxRules:
    """Build a typed TaxRules object from parsed configuration JSON."""
    algorithm = str(raw.get("paye_algorithm", "progressive_v1"))
    if algorithm != "progressive_v1":
        raise ValueError(f"Unsupported PAYE algorithm: {algorithm}")
    bands = tuple(parse_tax_band(item) for item in raw["tax_bands"])
    rules = TaxRules(
        currency=str(raw["currency"]),
        valid_year=int(raw["valid_year"]),
        paye_algorithm=algorithm,
        kra_pin_pattern=re.compile(str(raw["kra_pin_pattern"])),
        rounding_mode=str(raw["rounding_mode"]),
        decimal_places=int(raw["decimal_places"]),
        nssf=NssfRule(
            rate=Decimal(str(raw["nssf"]["rate"])),
            cap=Decimal(str(raw["nssf"]["cap"])),
        ),
        shif=ShifRule(
            rate=Decimal(str(raw["shif"]["rate"])),
            minimum=Decimal(str(raw["shif"]["minimum"])),
        ),
        housing_levy=HousingLevyRule(
            rate=Decimal(str(raw["housing_levy"]["rate"])),
        ),
        personal_relief=Decimal(str(raw["personal_relief"])),
        tax_bands=bands,
    )
    amounts = [
        rules.nssf.rate,
        rules.nssf.cap,
        rules.shif.rate,
        rules.shif.minimum,
        rules.housing_levy.rate,
        rules.personal_relief,
        *(band.rate for band in rules.tax_bands),
        *(band.limit for band in rules.tax_bands if band.limit is not None),
    ]
    if not re.fullmatch(r"[A-Z]{3}", rules.currency) or not 2000 <= rules.valid_year <= 2100:
        raise ValueError("Tax currency or valid year is invalid.")
    if rules.rounding_mode not in {
        "ROUND_CEILING",
        "ROUND_DOWN",
        "ROUND_FLOOR",
        "ROUND_HALF_DOWN",
        "ROUND_HALF_EVEN",
        "ROUND_HALF_UP",
        "ROUND_UP",
        "ROUND_05UP",
    }:
        raise ValueError(f"Unsupported rounding mode: {rules.rounding_mode}")
    if not 0 <= rules.decimal_places <= 6:
        raise ValueError("Tax decimal places must be between zero and six.")
    if not rules.tax_bands or rules.tax_bands[-1].limit is not None:
        raise ValueError("PAYE tax bands must end in one unbounded band.")
    if any(band.limit is None for band in rules.tax_bands[:-1]):
        raise ValueError("Only the final PAYE band may be unbounded.")
    if any(not value.is_finite() or value < 0 for value in amounts):
        raise ValueError("Tax amounts and rates must be finite and non-negative.")
    if any(
        band.limit is not None and band.limit <= 0 for band in rules.tax_bands
    ):
        raise ValueError("Finite PAYE band limits must be positive.")
    if any(
        rate > 1
        for rate in (
            rules.nssf.rate,
            rules.shif.rate,
            rules.housing_levy.rate,
            *(band.rate for band in rules.tax_bands),
        )
    ):
        raise ValueError("Tax contribution and band rates cannot exceed one.")
    return rules


def load_tax_rules(path: str | Path | None = None) -> TaxRules:
    """Load externalized tax rules from the specified path or configured default."""
    target = path if path is not None else get_settings().tax_rules_path
    resolved = resolve_project_path(target)
    raw = read_json_file(resolved)
    return build_tax_rules(raw)
