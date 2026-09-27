"""What the injection carries, and what a refusal does with it."""

import json

import pytest
from fantasy_events.events import TRANSACTION_EXECUTED, Event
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
EVENT = Event(kind=TRANSACTION_EXECUTED, subject="a-transaction-id", scoring_period=3)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def delivery() -> GatewayDelivery:
    return GatewayDelivery(token="a-token", owner=OWNER, url=GATEWAY_URL)


def test_the_injection_joins_the_owners_conversation() -> None:
    # Any other key starts a second session beside the owner's, where the agent
    # reasons without the conversation and an approval lands nowhere.
    assert delivery()._event_injection(EVENT)["sessionKey"] == "main"


def test_the_injection_delivers_its_reply_to_the_owner() -> None:
    # Without `deliver` the reply goes back down this connection, which has
    # closed, and the owner never hears it.
    injection = delivery()._event_injection(EVENT)

    assert injection["deliver"] is True
    assert injection["originatingChannel"] == "telegram"
    assert injection["originatingTo"] == OWNER


def test_the_injection_steers_into_a_running_turn() -> None:
    # Left out, the event waits behind whatever turn is running.
    assert delivery()._event_injection(EVENT)["queueMode"] == "steer"


def test_a_message_asked_to_wait_does_not_join_a_running_turn() -> None:
    # Steering anyway would land it in the middle of the owner's conversation,
    # and nothing would show that it had.
    injection = delivery()._injection("a message", source="s", key="k", steer=False)

    assert "queueMode" not in injection


def test_the_injection_carries_an_idempotency_key_naming_the_event() -> None:
    assert delivery()._event_injection(EVENT)["idempotencyKey"] == (
        f"{TRANSACTION_EXECUTED}:{EVENT.subject}"
    )


def test_the_message_carries_the_envelope_and_the_instruction_to_reload() -> None:
    message = delivery()._event_injection(EVENT)["message"]

    assert json.dumps(EVENT.subject)[1:-1] in message
    assert "Reload the authoritative state" in message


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
        await unreachable(EVENT)
