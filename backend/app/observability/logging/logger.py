"""Structured logging configuration with secret redaction."""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Any

from app.observability.logging.context import get_request_id

RESERVED_RECORD_KEYS = {
    "name",
    "msg",
    "args",
    "levelname",
    "levelno",
    "pathname",
    "filename",
    "module",
    "exc_info",
    "exc_text",
    "stack_info",
    "lineno",
    "funcName",
    "created",
    "msecs",
    "relativeCreated",
    "thread",
    "threadName",
    "processName",
    "process",
    "message",
    "taskName",
}


class RedactingFormatter(logging.Formatter):
    """Formatter wrapper that removes registered secret values from output."""

    def __init__(self, inner: logging.Formatter, secrets: Sequence[str]) -> None:
        super().__init__()
        self._inner = inner
        self._secrets = [secret for secret in secrets if secret and len(secret) >= 4]

    def format(self, record: logging.LogRecord) -> str:
        output = self._inner.format(record)
        for secret in self._secrets:
            if secret in output:
                output = output.replace(secret, "[REDACTED]")
        return output


class JsonFormatter(logging.Formatter):
    """Render log records as single-line JSON."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", None) or get_request_id(),
        }
        for key, value in record.__dict__.items():
            if key in RESERVED_RECORD_KEYS or key.startswith("_"):
                continue
            if key == "request_id":
                continue
            payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack"] = self.formatStack(record.stack_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    """Human-readable formatter for local development."""

    def format(self, record: logging.LogRecord) -> str:
        request_id = getattr(record, "request_id", None) or get_request_id()
        prefix = f"[{request_id}] " if request_id else ""
        timestamp = datetime.fromtimestamp(record.created, tz=UTC).isoformat()
        base = f"{timestamp} {record.levelname} {record.name} {prefix}{record.getMessage()}"
        extras = {
            key: value
            for key, value in record.__dict__.items()
            if key not in RESERVED_RECORD_KEYS and not key.startswith("_") and key != "request_id"
        }
        if extras:
            base += " " + " ".join(f"{key}={value}" for key, value in extras.items())
        if record.exc_info:
            base += "\n" + self.formatException(record.exc_info)
        return base


def configure_logging(level: str = "INFO", *, json_logs: bool = False, secrets: Iterable[str] = ()) -> None:
    """Configure the root logger once at application startup."""
    handler = logging.StreamHandler(sys.stdout)
    inner: logging.Formatter = JsonFormatter() if json_logs else TextFormatter()
    handler.setFormatter(RedactingFormatter(inner, list(secrets)))

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())

    # Third-party loggers are noisy at INFO; keep them at WARNING unless debugging.
    for noisy in ("httpx", "httpcore", "chromadb", "urllib3", "sentence_transformers", "transformers"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Return a module logger."""
    return logging.getLogger(name)
