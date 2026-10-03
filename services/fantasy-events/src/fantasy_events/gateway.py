"""Carrying an event to the agent through the OpenClaw Gateway.

The Gateway answers `started` before the model is called and sends the caller
nothing afterwards, so that acknowledgement is the whole of what delivery can
observe. A checkpoint advances on it. What happens past it is best effort: an
acknowledged turn interrupted by a Gateway restart is not resumed, and nothing
reports that its work went missing.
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
"""The deployed Gateway, which runs beside this service on the same host."""

URL_VARIABLE = "OPENCLAW_GATEWAY_URL"
"""The release's own name for it. A Gateway run locally listens on a port of its
own."""

PORT_VARIABLE = "OPENCLAW_GATEWAY_PORT"
"""Set by the Gateway in its own environment as it starts, so a command its
scheduler runs finds the port without being told."""

TOKEN_VARIABLE = "OPENCLAW_GATEWAY_TOKEN"
"""The release's own name for it, and the same value the Gateway authenticates
operator connections against. Unset, each Gateway start mints a token written
nowhere, and nothing can connect."""

OWNER_VARIABLE = "AGM_OWNER_TELEGRAM_ID"

CHANNEL = "telegram"

SERVICE = "fantasy-events"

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
    """A value delivery cannot be attempted without.

    Not `fantasy_state.NotConfigured`, which the poll loop catches and waits
    out. A league arrives once the owner connects one; a missing token is the
    deployment being wrong, and this one is meant to reach nobody.
    """


class DeliveryFailed(Exception):
    """The injection was not admitted."""


def _message(event: Event) -> str:
    """The envelope, and the one thing the receiving turn must do with it."""
    return (
        f"Fantasy event: {json.dumps(asdict(event), sort_keys=True)}\n"
        "This names what changed and carries no league state. "
        "Reload the authoritative state before deciding anything from it."
    )


class GatewayDelivery:
    """One connection, opened to carry one message and closed after it."""

    def __init__(self, *, token: str, owner: str, url: str) -> None:
        self._token = token
        self._owner = owner
        self._url = url

    async def __call__(self, event: Event) -> None:
        """Inject `event` into the owner's session, returning once the Gateway
        has admitted it."""
        admitted = await self._send(self._event_injection(event))
        _logger.info(
            "event delivered", extra={"event": asdict(event), "admitted": admitted}
        )

    async def inject(self, message: str, *, source: str, key: str, steer: bool) -> None:
        """Inject `message` into the owner's session as `source` speaking,
        returning once the Gateway has admitted it. Retrying under the same
        `key` collapses onto a turn an earlier attempt already started."""
        await self._send(self._injection(message, source=source, key=key, steer=steer))

    async def _send(self, injection: dict[str, Any]) -> Any:
        try:
            async with connect(self._url) as socket:
                await _request(socket, "connect", self._hello())
                return await _request(socket, "chat.send", injection)
        # ValueError covers a frame that is not the JSON text this expects,
        # which arrives here as a decoding failure rather than as a protocol
        # error and would otherwise leave the poll loop with the process.
        except (WebSocketException, OSError, TimeoutError, ValueError) as failure:
            raise DeliveryFailed(str(failure)) from failure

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

    def _event_injection(self, event: Event) -> dict[str, Any]:
        return self._injection(
            _message(event),
            source=SERVICE,
            # Collapses a repeat while the run is live and returns the finished
            # result afterwards. It does not survive a Gateway restart, so a
            # retry spanning one runs the turn a second time.
            key=f"{event.kind}:{event.subject}",
            steer=True,
        )

    def _injection(
        self, message: str, *, source: str, key: str, steer: bool
    ) -> dict[str, Any]:
        injection = {
            # The release's alias for the agent's main session, which is where
            # the owner's own messages land, so an event joins that conversation
            # rather than starting a second one beside it.
            "sessionKey": "main",
            "message": message,
            # Without `deliver` the Gateway replies down this connection, which
            # has closed by then. The channel and recipient are where it goes
            # instead.
            "originatingChannel": CHANNEL,
            "originatingTo": self._owner,
            "deliver": True,
            # Marks the turn as the system speaking rather than the owner, which
            # is what lets it end in silence: the Gateway otherwise requires a
            # visible answer and writes one itself when the agent declines.
            "systemInputProvenance": {"kind": "internal_system", "sourceTool": source},
            "idempotencyKey": key,
        }
        if steer:
            # Joins a turn already running in the session. `chat.send` steers
            # only on this explicit request; left out, the message waits for
            # that turn to end.
            injection["queueMode"] = "steer"
        return injection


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
    port = os.environ.get(PORT_VARIABLE)
    url = os.environ.get(URL_VARIABLE) or (
        f"ws://127.0.0.1:{port}/" if port else GATEWAY_URL
    )
    return GatewayDelivery(token=token, owner=owner, url=url)
