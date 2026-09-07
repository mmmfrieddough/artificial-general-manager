"""What the injection carries, and what a refusal does with it."""

import json

import pytest
from fantasy_events.events import TRANSACTION_EXECUTED, Event
from fantasy_events.gateway import (
    ADMIN_SCOPE,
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
    return GatewayDelivery(token="a-token", owner=OWNER)


def test_the_injection_names_the_channel_and_recipient_it_answers_on() -> None:
    # Without these the Gateway resolves the turn's source, which is this
    # connection, and the agent reports a send the owner never receives.
    injection = delivery()._injection(EVENT)

    assert injection["originatingChannel"] == "telegram"
    assert injection["originatingTo"] == OWNER
    assert injection["sessionKey"] == f"telegram:{OWNER}"


def test_the_injection_leaves_delivery_suppressed() -> None:
    # The turn runs and says nothing of its own; the agent speaks by calling
    # its messaging tool once it knows whether it found anything worth saying.
    assert "deliver" not in delivery()._injection(EVENT)


def test_the_injection_carries_an_idempotency_key_naming_the_event() -> None:
    # A required field, and the thing that collapses a repeat while the run it
    # started is still live.
    assert delivery()._injection(EVENT)["idempotencyKey"] == (
        f"{TRANSACTION_EXECUTED}:{EVENT.subject}"
    )


def test_the_message_carries_the_envelope_and_the_instruction_to_reload() -> None:
    message = delivery()._injection(EVENT)["message"]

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


async def test_a_gateway_that_is_not_listening_fails_delivery_rather_than_the_poll(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Everything the poll loop does not catch takes the process with it, so
    # the connection's own failures have to arrive as this one.
    monkeypatch.setattr("fantasy_events.gateway.GATEWAY_URL", "ws://127.0.0.1:1/")

    with pytest.raises(DeliveryFailed):
        await delivery()(EVENT)
