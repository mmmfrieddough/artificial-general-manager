"""Carrying an event to the agent through the OpenClaw Gateway.

The Gateway answers `started` before the model is called and sends the caller
nothing afterwards, so that acknowledgement is the whole of what delivery can
observe. A checkpoint advances on it. What happens past it is best effort: an
acknowledged turn interrupted by a Gateway restart is not resumed, and nothing
reports that its work went missing.

An injection names the channel and recipient it answers on. Without that the
Gateway resolves the turn's source, which for an injection is this connection,
and the agent's reply arrives back here while the owner hears nothing.
"""

import asyncio
import json
import logging
import os
import uuid
from dataclasses import asdict
from typing import Any

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

from .events import Event

GATEWAY_URL = "ws://127.0.0.1:18789/"
"""The Gateway runs beside this service on the same host."""

TOKEN_VARIABLE = "OPENCLAW_GATEWAY_TOKEN"
"""The release's own name for it, and the same value the Gateway authenticates
operator connections against. Unset, each Gateway start mints a token written
nowhere, and nothing can connect."""

OWNER_VARIABLE = "AGM_OWNER_TELEGRAM_ID"

CHANNEL = "telegram"

PROTOCOL = 4
"""The newest gateway protocol this client was written against."""

ADMIN_SCOPE = "operator.admin"
"""What the Gateway requires before it accepts an injection naming its own
originating channel."""

REQUEST_TIMEOUT = 30.0
"""Admission happens before the model is called, so a request waits on the
Gateway accepting the injection rather than on a turn."""

_logger = logging.getLogger(__name__)


class NotConfigured(Exception):
    """A value delivery cannot be attempted without."""


class DeliveryFailed(Exception):
    """The injection was not admitted."""


def _message(event: Event) -> str:
    """The envelope, and the one thing the receiving turn must do with it.

    A thin event says that something changed. It is not the state to decide
    from, and a turn treating it as such would be reasoning about a league as
    it stood when the poll ran.
    """
    return (
        f"Fantasy event: {json.dumps(asdict(event), sort_keys=True)}\n"
        "This names what changed and carries no league state. "
        "Reload the authoritative state before deciding anything from it."
    )


class GatewayDelivery:
    """One connection, opened to carry one event and closed after it.

    Events are minutes apart at their fastest, so a held connection would spend
    its life idle, and every reconnect, gap, and liveness concern that comes
    with one would be bought for nothing.
    """

    def __init__(self, *, token: str, owner: str) -> None:
        self._token = token
        self._owner = owner

    async def __call__(self, event: Event) -> None:
        """Inject `event` into the owner's session, returning once the Gateway
        has admitted it."""
        try:
            async with connect(GATEWAY_URL) as socket:
                await _request(socket, "connect", self._hello())
                admitted = await _request(socket, "chat.send", self._injection(event))
        # ValueError covers a frame that is not the JSON text this expects,
        # which arrives here as a decoding failure rather than as a protocol
        # error and would otherwise leave the poll loop with the process.
        except (WebSocketException, OSError, TimeoutError, ValueError) as failure:
            raise DeliveryFailed(str(failure)) from failure
        _logger.info(
            "event delivered", extra={"event": asdict(event), "admitted": admitted}
        )

    def _hello(self) -> dict[str, Any]:
        return {
            "minProtocol": 1,
            "maxProtocol": PROTOCOL,
            "client": {
                "id": "gateway-client",
                "version": "0.1.0",
                "platform": "python",
                "mode": "backend",
            },
            "role": "operator",
            "scopes": [ADMIN_SCOPE],
            "auth": {"token": self._token},
        }

    def _injection(self, event: Event) -> dict[str, Any]:
        return {
            "sessionKey": f"{CHANNEL}:{self._owner}",
            "message": _message(event),
            "originatingChannel": CHANNEL,
            "originatingTo": self._owner,
            # Collapses a repeat while the run is live and returns the finished
            # result afterwards. It does not survive a Gateway restart, so a
            # retry spanning one runs the turn a second time.
            "idempotencyKey": f"{event.kind}:{event.subject}",
        }


async def _request(
    socket: ClientConnection, method: str, params: dict[str, Any]
) -> Any:
    request_id = str(uuid.uuid4())
    await socket.send(
        json.dumps(
            {"type": "req", "id": request_id, "method": method, "params": params}
        )
    )
    async with asyncio.timeout(REQUEST_TIMEOUT):
        while True:
            frame = json.loads(await socket.recv())
            # The Gateway opens with a pairing challenge and interleaves its
            # own events, so only the answer carrying this id is the answer.
            # A frame that is not an object is one of those to skip rather
            # than something to read fields off.
            if not isinstance(frame, dict):
                continue
            if frame.get("type") != "res" or frame.get("id") != request_id:
                continue
            if frame.get("ok"):
                return frame.get("payload")
            error = frame.get("error")
            detail = error if isinstance(error, dict) else {}
            raise DeliveryFailed(
                f"{method}: {detail.get('code')} {detail.get('message')}"
            )


def configured_delivery() -> GatewayDelivery:
    """Delivery for this installation, or a report of what it is missing."""
    token = os.environ.get(TOKEN_VARIABLE)
    if not token:
        raise NotConfigured(f"{TOKEN_VARIABLE} is unset")
    owner = os.environ.get(OWNER_VARIABLE)
    if not owner:
        raise NotConfigured(f"{OWNER_VARIABLE} is unset")
    return GatewayDelivery(token=token, owner=owner)
