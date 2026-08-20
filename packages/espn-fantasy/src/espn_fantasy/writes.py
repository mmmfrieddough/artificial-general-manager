"""Submitting a write to ESPN, and classifying what became of it."""

from dataclasses import dataclass
from typing import Any

from .transport import (
    EspnCooldownError,
    EspnHttpClient,
    EspnStatusError,
    EspnUnavailableError,
)


@dataclass(frozen=True, slots=True)
class WriteAccepted:
    """ESPN answered that it took the write.

    Accepted is not verified. `payload` is whatever the response carried, and
    an empty body makes it `None`.
    """

    payload: Any


@dataclass(frozen=True, slots=True)
class WriteRejected:
    """ESPN answered, and the write did not land.

    A refusal with neither `reason` nor `message` says nothing about the
    write's merits: a `403` for a stale credential arrives looking like one.
    """

    status_code: int

    reason: str | None
    """ESPN's own token for the refusal, where it sent one. The envelope is not
    uniform: the malformed-payload refusal carries no `details` array at all."""

    message: str | None


@dataclass(frozen=True, slots=True)
class WriteUnknown:
    """No usable answer arrived, and the write may have landed anyway.

    Never licence to retry: only a read of current state resolves it.
    """

    detail: str


@dataclass(frozen=True, slots=True)
class WriteNotSubmitted:
    """Nothing reached ESPN, so there is no outcome to reconcile.

    Unlike an unknown outcome, sending it again is safe.
    """

    detail: str


type WriteResult = WriteAccepted | WriteRejected | WriteUnknown | WriteNotSubmitted


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _refusal(status_code: int, body: Any) -> WriteRejected:
    reason: str | None = None
    message: str | None = None
    if isinstance(body, dict):
        details = body.get("details")
        if isinstance(details, list) and details and isinstance(details[0], dict):
            reason = _text(details[0].get("type"))
            message = _text(details[0].get("message"))
        if message is None:
            messages = body.get("messages")
            if isinstance(messages, list) and messages:
                message = _text(messages[0])
    return WriteRejected(status_code=status_code, reason=reason, message=message)


async def submit_write(
    http: EspnHttpClient, *, operation: str, url: str, payload: Any
) -> WriteResult:
    """POST `payload`, returning the outcome rather than raising on failure."""
    try:
        answer = await http.post_json(operation=operation, url=url, json_body=payload)
    except EspnCooldownError as exc:
        return WriteNotSubmitted(detail=str(exc))
    except EspnStatusError as exc:
        return _refusal(exc.status_code, exc.body)
    except EspnUnavailableError as exc:
        return WriteUnknown(detail=str(exc))
    return WriteAccepted(payload=answer)
