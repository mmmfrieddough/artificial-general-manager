"""The structured log record every custom service emits.

One JSON object per line, holding what happened at a boundary in terms safe to
keep.
"""

import json
import logging
import os
import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REDACTED = "[redacted]"

# Matched on the field name only: a credential inside a message string reaches
# the file unredacted.
_NEVER_LOGGED = frozenset(
    {
        "access_token",
        "authorization",
        "cookie",
        "cookies",
        "espn_s2",
        "gateway_token",
        "password",
        "refresh_token",
        "secret",
        "set-cookie",
        "set_cookie",
        "swid",
        "token",
    }
)

# Every package in this repository imports under one of these. An informational
# record from anywhere else is a dependency narrating itself, free to name a
# URL, a header, or a request body.
_PROJECT_PREFIXES = ("espn_fantasy", "fantasy_")

# What `logging` puts on every record itself, so that whatever a caller passed
# through `extra` is the remainder.
_RESERVED = frozenset(
    logging.LogRecord("", 0, "", 0, "", None, None).__dict__
) | frozenset({"asctime", "message", "taskName"})


def log_file(service: str) -> Path:
    """Where a service writes when its standard error reaches no log."""
    # Beside the installation's other state, which `AGM_STATE_DIR` moves. An MCP
    # child is launched with a minimal environment, and `HOME` is in it.
    configured = os.environ.get("AGM_STATE_DIR")
    root = Path(configured) if configured else Path.home() / ".local" / "state" / "agm"
    return root / "logs" / f"{service}.jsonl"


def configure(*, service: str, destination: Path) -> None:
    """Route this process's logging into one structured file."""
    handler: logging.Handler
    try:
        destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        handler = logging.FileHandler(destination, encoding="utf-8")
    except OSError:
        # A disk that is full or unwritable costs the record. Raising here
        # would cost the caller every tool the service was launched to serve.
        handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(_StructuredFormatter(service))
    handler.addFilter(_project_records)

    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def _project_records(record: logging.LogRecord) -> bool:
    return record.levelno >= logging.WARNING or record.name.startswith(
        _PROJECT_PREFIXES
    )


class _StructuredFormatter(logging.Formatter):
    def __init__(self, service: str) -> None:
        super().__init__()
        self._service = service

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "service": self._service,
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for name, value in record.__dict__.items():
            if name not in _RESERVED:
                payload.setdefault(name, value)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(_redacted(payload), default=str, separators=(",", ":"))


def _redacted(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            name: REDACTED if str(name).lower() in _NEVER_LOGGED else _redacted(item)
            for name, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redacted(item) for item in value]
    return value
