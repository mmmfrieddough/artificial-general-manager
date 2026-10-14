"""What the injection carries, and what a refusal does with it."""

from typing import Any

import pytest
from fantasy_events.events import FEED, Wake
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
WAKE = Wake(
    message="LEAGUE ACTIVITY",
    key="activity:a-digest",
    subjects={FEED: ("a-message",)},
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def delivery() -> GatewayDelivery:
    return GatewayDelivery(token="a-token", owner=OWNER, url=GATEWAY_URL)


async def sent(monkeypatch: pytest.MonkeyPatch, wake: Wake = WAKE) -> dict[str, Any]:
    """What delivering `wake` asks the Gateway to do."""
    target = delivery()
    asked: list[dict[str, Any]] = []

    async def capture(injection: dict[str, Any]) -> None:
        asked.append(injection)

    monkeypatch.setattr(target, "_send", capture)
    await target(wake)
    (injection,) = asked
    return injection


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
    assert injection["originatingChannel"] == "telegram"
    assert injection["originatingTo"] == OWNER


async def test_the_injection_steers_into_a_running_turn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Left out, the event waits behind whatever turn is running.
    assert (await sent(monkeypatch))["queueMode"] == "steer"


def test_a_message_asked_to_wait_does_not_join_a_running_turn() -> None:
    # Steering anyway would land it in the middle of the owner's conversation,
    # and nothing would show that it had.
    injection = delivery()._injection("a message", source="s", key="k", steer=False)

    assert "queueMode" not in injection


async def test_the_injection_carries_the_message_and_its_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    injection = await sent(monkeypatch)

    assert injection["message"] == WAKE.message
    assert injection["idempotencyKey"] == WAKE.key


def test_the_connection_asks_for_the_scope_an_addressed_injection_needs() -> None:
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
