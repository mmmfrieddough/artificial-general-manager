"""What the injection carries, and what a refusal does with it."""

import contextlib
from collections.abc import AsyncIterator
from typing import Any

import pytest
from fantasy_events import gateway
from fantasy_events.events import Wake
from fantasy_events.gateway import (
    ADMIN_SCOPE,
    GATEWAY_URL,
    OWNER_VARIABLE,
    TOKEN_VARIABLE,
    DeliveryFailed,
    GatewayDelivery,
    NotConfigured,
    configured_delivery,
)

pytestmark = pytest.mark.anyio

OWNER = "12345"
WAKE = Wake(message="LEAGUE ACTIVITY", key="events:12345:1:a-digest")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def delivery() -> GatewayDelivery:
    return GatewayDelivery(token="a-token", owner=OWNER, url=GATEWAY_URL)


async def requests(
    monkeypatch: pytest.MonkeyPatch, wake: Wake = WAKE
) -> dict[str, dict[str, Any]]:
    """The requests delivering `wake` makes of the Gateway, by method."""
    made: dict[str, dict[str, Any]] = {}

    @contextlib.asynccontextmanager
    async def opened(url: str) -> AsyncIterator[object]:
        yield object()

    async def record(socket: object, method: str, params: dict[str, Any]) -> None:
        made[method] = params

    monkeypatch.setattr(gateway, "connect", opened)
    monkeypatch.setattr(gateway, "_request", record)
    await delivery()(wake)
    return made


async def sent(monkeypatch: pytest.MonkeyPatch, wake: Wake = WAKE) -> dict[str, Any]:
    """What delivering `wake` asks the Gateway to do."""
    return (await requests(monkeypatch, wake))["agent"]


async def test_the_injection_joins_the_owners_conversation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Any other key starts a second session beside the owner's, where the agent
    # reasons without the conversation and an approval lands nowhere.
    assert (await sent(monkeypatch))["sessionKey"] == "main"


async def test_the_injection_delivers_its_reply_to_the_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Without `deliver` the reply goes back down this connection, which has
    # closed, and the owner never hears it.
    injection = await sent(monkeypatch)

    assert injection["deliver"] is True
    assert injection["channel"] == "telegram"
    assert injection["to"] == OWNER


async def test_the_injection_is_the_system_speaking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Only a turn marked as the system's may end without a reply; the owner's
    # own turns owe one.
    assert (await sent(monkeypatch))["inputProvenance"] == {
        "kind": "internal_system",
        "sourceTool": "fantasy-events",
    }


async def test_the_injection_starts_an_agent_turn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # `chat.send` runs the turn on the Gateway's own channel, where a reply is
    # owed whatever the provenance, so a quiet event would speak anyway.
    assert list(await requests(monkeypatch)) == ["connect", "agent"]


async def test_the_injection_carries_the_message_and_its_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    injection = await sent(monkeypatch)

    assert injection["message"] == WAKE.message
    assert injection["idempotencyKey"] == WAKE.key


def test_the_connection_asks_for_the_scope_injected_turns_run_under() -> None:
    assert delivery()._hello()["scopes"] == [ADMIN_SCOPE]


def test_delivery_without_a_token_is_refused_rather_than_attempted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(TOKEN_VARIABLE, raising=False)
    monkeypatch.setenv(OWNER_VARIABLE, OWNER)

    with pytest.raises(NotConfigured, match=TOKEN_VARIABLE):
        configured_delivery()


def test_delivery_without_an_owner_is_refused_rather_than_attempted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(TOKEN_VARIABLE, "a-token")
    monkeypatch.delenv(OWNER_VARIABLE, raising=False)

    with pytest.raises(NotConfigured, match=OWNER_VARIABLE):
        configured_delivery()


async def test_a_gateway_that_is_not_listening_fails_delivery_rather_than_the_poll() -> (
    None
):
    # Everything the poll loop does not catch takes the process with it, so
    # the connection's own failures have to arrive as this one.
    unreachable = GatewayDelivery(token="a-token", owner=OWNER, url="ws://127.0.0.1:1/")

    with pytest.raises(DeliveryFailed):
        await unreachable(WAKE)
