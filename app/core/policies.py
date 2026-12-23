"""Validated allowlisted processing and security policy configuration."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any

from app.core.config import Settings, read_json_file, resolve_project_path


@dataclass(frozen=True)
class ProcessingPolicy:
    """Allowlisted processing strategies and their bounded parameters."""

    deduplication_algorithm: str
    search_strategy: str
    retry_strategy: str
    retry_base_seconds: float
    retry_cap_seconds: float
    retry_jitter: float
    batch_size: int
    max_retries: int


@dataclass(frozen=True)
class SecurityPolicy:
    """Allowlisted cryptographic algorithms and authentication limits."""

    password_algorithm: str
    password_time_cost: int
    password_memory_cost: int
    password_parallelism: int
    otp_algorithm: str
    otp_length: int
    otp_lifetime_seconds: int
    otp_max_attempts: int
    otp_resend_cooldown_seconds: int
    jwt_algorithm: str
    jwt_issuer: str
    jwt_audience: str
    jwt_access_lifetime_seconds: int
    jwt_refresh_lifetime_seconds: int
    invitation_lifetime_seconds: int
    reset_lifetime_seconds: int
    rate_limit_window_seconds: int
    login_rate_limit: int
    otp_rate_limit: int
    invitation_rate_limit: int
    reset_rate_limit: int


def _required(raw: dict[str, Any], key: str) -> Any:
    if key not in raw:
        raise ValueError(f"Missing configuration value: {key}")
    return raw[key]


def _config_int(raw: dict[str, Any], key: str) -> int:
    value = _required(raw, key)
    if type(value) is not int:
        raise ValueError(f"Configuration value {key} must be an integer.")
    return value


def _config_string(raw: dict[str, Any], key: str) -> str:
    value = _required(raw, key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Configuration value {key} must be a non-empty string.")
    return value


def _section(raw: dict[str, Any], key: str) -> dict[str, Any]:
    value = _required(raw, key)
    if not isinstance(value, dict):
        raise ValueError(f"Configuration section {key} must be an object.")
    return value


def _allowlist(
    raw: dict[str, Any], key: str, selected: str, description: str
) -> None:
    values = _required(raw, key)
    if not isinstance(values, list) or any(not isinstance(item, str) for item in values):
        raise ValueError(f"Configuration value {key} must be a list of identifiers.")
    if selected not in values:
        raise ValueError(f"Unsupported {description}: {selected}")


def load_processing_policy(settings: Settings) -> ProcessingPolicy:
    """Load processing settings and reject unsupported algorithms or parameters."""
    raw = read_json_file(resolve_project_path(settings.processing_config_path))
    dedupe = _config_string(raw, "deduplication_algorithm")
    search = _config_string(raw, "search_strategy")
    retry = _config_string(raw, "retry_strategy")
    _allowlist(raw, "supported_deduplication_algorithms", dedupe, "deduplication algorithm")
    _allowlist(raw, "supported_search_strategies", search, "search strategy")
    _allowlist(raw, "supported_retry_strategies", retry, "gateway retry strategy")
    if dedupe != "pin_period_salary_v1" or search != "portable_ilike" or retry != "exponential_backoff":
        raise ValueError("Configured algorithm has no reviewed implementation.")

    retry_parameters = _section(raw, "retry_parameters")
    numeric = {
        key: _required(retry_parameters, key)
        for key in ("base_seconds", "cap_seconds", "jitter")
    }
    if any(type(value) not in {int, float} for value in numeric.values()):
        raise ValueError("Gateway retry parameters must be numeric.")
    base = float(numeric["base_seconds"])
    cap = float(numeric["cap_seconds"])
    jitter = float(numeric["jitter"])
    batch_size = _config_int(raw, "batch_size")
    max_retries = _config_int(raw, "max_retries")
    if not isfinite(base) or not isfinite(cap) or not isfinite(jitter):
        raise ValueError("Gateway retry parameters must be finite.")
    if base <= 0 or cap < base or not 0 <= jitter <= 1:
        raise ValueError("Invalid gateway retry parameters.")
    if not 1 <= batch_size <= 1000 or not 0 <= max_retries <= 20:
        raise ValueError("Invalid processing batch or retry limit.")
    return ProcessingPolicy(
        deduplication_algorithm=dedupe,
        search_strategy=search,
        retry_strategy=retry,
        retry_base_seconds=base,
        retry_cap_seconds=cap,
        retry_jitter=jitter,
        batch_size=batch_size,
        max_retries=max_retries,
    )


def load_security_policy(settings: Settings) -> SecurityPolicy:
    """Load security limits and permit only reviewed cryptographic algorithms."""
    raw = read_json_file(resolve_project_path(settings.security_config_path))
    password = _section(raw, "password")
    otp = _section(raw, "otp")
    jwt = _section(raw, "jwt")
    tokens = _section(raw, "tokens")
    rate_limits = _section(raw, "rate_limits")
    password_algorithm = _config_string(password, "algorithm")
    otp_algorithm = _config_string(otp, "hash_algorithm")
    jwt_algorithm = _config_string(jwt, "signing_algorithm")
    if password_algorithm != "argon2id" or otp_algorithm != "hmac_sha256" or jwt_algorithm != "HS256":
        raise ValueError("Unsupported security algorithm configuration.")

    result = SecurityPolicy(
        password_algorithm=password_algorithm,
        password_time_cost=_config_int(password, "time_cost"),
        password_memory_cost=_config_int(password, "memory_cost_kib"),
        password_parallelism=_config_int(password, "parallelism"),
        otp_algorithm=otp_algorithm,
        otp_length=_config_int(otp, "length"),
        otp_lifetime_seconds=_config_int(otp, "lifetime_seconds"),
        otp_max_attempts=_config_int(otp, "max_attempts"),
        otp_resend_cooldown_seconds=_config_int(otp, "resend_cooldown_seconds"),
        jwt_algorithm=jwt_algorithm,
        jwt_issuer=_config_string(jwt, "issuer"),
        jwt_audience=_config_string(jwt, "audience"),
        jwt_access_lifetime_seconds=_config_int(jwt, "access_lifetime_seconds"),
        jwt_refresh_lifetime_seconds=_config_int(jwt, "refresh_lifetime_seconds"),
        invitation_lifetime_seconds=_config_int(tokens, "invitation_lifetime_seconds"),
        reset_lifetime_seconds=_config_int(tokens, "reset_lifetime_seconds"),
        rate_limit_window_seconds=_config_int(rate_limits, "window_seconds"),
        login_rate_limit=_config_int(rate_limits, "login_per_window"),
        otp_rate_limit=_config_int(rate_limits, "otp_per_window"),
        invitation_rate_limit=_config_int(rate_limits, "invitation_per_window"),
        reset_rate_limit=_config_int(rate_limits, "reset_per_window"),
    )
    if not 6 <= result.otp_length <= 10 or result.otp_lifetime_seconds != 300:
        raise ValueError("OTP length or lifetime is outside approved bounds.")
    if not 3 <= result.otp_max_attempts <= 10 or result.otp_resend_cooldown_seconds < 30:
        raise ValueError("OTP attempt limit or resend cooldown is invalid.")
    if not 1 <= result.password_time_cost <= 10 or not 8192 <= result.password_memory_cost <= 262144:
        raise ValueError("Argon2id work factors are outside approved bounds.")
    if result.password_parallelism < 1:
        raise ValueError("Argon2id parallelism must be positive.")
    if not 60 <= result.jwt_access_lifetime_seconds <= 1800 or not result.jwt_access_lifetime_seconds < result.jwt_refresh_lifetime_seconds <= 7776000:
        raise ValueError("JWT lifetimes are invalid.")
    if not 0 < result.invitation_lifetime_seconds <= 604800:
        raise ValueError("Invitation lifetime must not exceed seven days.")
    if not 0 < result.reset_lifetime_seconds <= 86400:
        raise ValueError("Password reset lifetime must not exceed one day.")
    if not 60 <= result.rate_limit_window_seconds <= 3600:
        raise ValueError("Rate-limit window is outside approved bounds.")
    if any(
        not 1 <= limit <= 1000
        for limit in (
            result.login_rate_limit,
            result.otp_rate_limit,
            result.invitation_rate_limit,
            result.reset_rate_limit,
        )
    ):
        raise ValueError("Rate limits are outside approved bounds.")
    return result
