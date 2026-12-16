"""Structured JSON logging configuration."""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

from app.core.config import get_settings

_STANDARD_LOG_ATTRS = frozenset(logging.makeLogRecord({}).__dict__.keys()) | {
    "message",
    "asctime",
}


def extract_extra_fields(record: logging.LogRecord) -> dict[str, Any]:
    """Extract custom structured fields attached to a log record."""
    return {
        key: value
        for key, value in record.__dict__.items()
        if key not in _STANDARD_LOG_ATTRS and not key.startswith("_")
    }


def serialize_log_payload(payload: dict[str, Any]) -> str:
    """Serialize a log dictionary into a compact JSON string."""
    return json.dumps(payload, default=str, ensure_ascii=False)


class JsonLogFormatter(logging.Formatter):
    """Format log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        """Convert a LogRecord into a JSON-formatted log line."""
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        payload.update(extract_extra_fields(record))
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return serialize_log_payload(payload)


def resolve_log_level(level_name: str) -> int:
    """Translate a log level name into its standard logging integer."""
    normalized = level_name.strip().upper()
    level = logging.getLevelName(normalized)
    if isinstance(level, int):
        return level
    raise ValueError(f"Unsupported log level: {level_name}")


def configure_logging(level: str | None = None) -> None:
    """Configure root logging to emit structured JSON lines to stdout."""
    target_level = level if level is not None else get_settings().log_level
    numeric_level = resolve_log_level(target_level)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonLogFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(numeric_level)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger instance."""
    return logging.getLogger(name)
