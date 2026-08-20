"""Submitting a write, and saying honestly what became of it.

Four outcomes, and the distinctions between them are the whole point. ESPN
refusing a write is an answer; no answer arriving is not; and a write whose
outcome nobody learned has been observed to land regardless.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from .transport import (
    EspnCooldownError,
    EspnHttpClient,
    EspnStatusError,
    EspnTransportError,
    EspnUnavailableError,
)


@dataclass(frozen=True, slots=True)
class WriteAccepted:
    """ESPN answered that it took the write.

    Accepted is not verified. The body has been observed to equal stored state
    on this surface, but that is a property of one characterized endpoint on one
    day rather than a guarantee, and a write carrying nothing back at all is
    still a write that happened, so `payload` may be nothing.
    """

    payload: Any


@dataclass(frozen=True, slots=True)
class WriteRejected:
    """ESPN answered, and the write did not land.

    It carries no body, and that omission is deliberate. A refusal response
    drops the very fields a caller reads state out of, so a body reaching a
    consumer here would read as state emptied rather than as a write declined.

    A refusal carrying neither token nor message is not the typed rejection
    channel and says nothing about the write's merits. A `403` in particular is
    ambiguous among expiry, a bot control, and endpoint drift, and separating
    those needs credential-health evidence the status does not supply.
    """

    status_code: int

    reason: str | None
    """ESPN's own token for the refusal, where it sent one. The envelope is not
    uniform: the malformed-payload refusal carries no `details` array at all,
    which is exactly where a token would be worth most, so the status is the
    only field always present."""

    message: str | None


@dataclass(frozen=True, slots=True)
class WriteUnknown:
    """No usable answer arrived, and the write may have landed anyway.

    A client that stops waiting does not stop the server committing, so this is
    never licence to retry. Only a read of current state resolves it.
    """

    detail: str
    status_code: int | None = None


@dataclass(frozen=True, slots=True)
class WriteNotSubmitted:
    """Nothing reached ESPN, so there is no outcome to reconcile.

    Distinct from an unknown outcome rather than a cautious spelling of it: here
    the write demonstrably did not happen, and sending it again is safe.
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


async def submit_write[StateT](
    http: EspnHttpClient,
    *,
    operation: str,
    url: str,
    reload: Callable[[], Awaitable[StateT]],
    build_payload: Callable[[StateT], Any],
) -> WriteResult:
    """Reload state, build the payload from it, submit, and classify the answer.

    The reload is held inside the submission rather than left beside it because
    the surface replaces whole state and offers no move, insert, or delete
    primitive: a payload assembled from anything older silently truncates
    whatever it leaves out.
    """
    try:
        state = await reload()
    except EspnTransportError as exc:
        return WriteNotSubmitted(detail=f"state reload failed: {exc}")

    try:
        payload = await http.post_json(
            operation=operation, url=url, json_body=build_payload(state)
        )
    except EspnCooldownError as exc:
        return WriteNotSubmitted(detail=str(exc))
    except EspnStatusError as exc:
        return _refusal(exc.status_code, exc.body)
    except EspnUnavailableError as exc:
        return WriteUnknown(detail=str(exc), status_code=exc.status_code)
    return WriteAccepted(payload=payload)
