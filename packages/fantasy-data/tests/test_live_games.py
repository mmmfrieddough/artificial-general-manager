"""A held document drifting from ESPN's would put one game's clock or play on
another, and a dead connection would leave the last state looking current."""

import base64
import json
import zlib
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager
from typing import Any

import httpx
import live_fixtures
import play_fixtures
import pytest
from fantasy_data import (
    GamesReordered,
    LiveGames,
    PageClient,
    SourceUnavailableError,
    SourceUnreachableError,
    SourceUnreadableError,
    follow_games,
    live_games,
    parse_live_games,
    parse_plays,
)
from websockets.asyncio.client import ClientConnection, connect
from websockets.asyncio.server import ServerConnection, serve

pytestmark = pytest.mark.anyio

GAME, OTHER = play_fixtures.GAME, 401873110
CHECKPOINT = "https://fcast.espncdn.com/checkpoint"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def change(path: str, value: Any, op: str = "replace") -> dict[str, Any]:
    return {"op": op, "path": path, "value": value}


def push(message: int, *changes: dict[str, Any], op: str = "P") -> dict[str, Any]:
    body = base64.b64encode(zlib.compress(json.dumps(changes).encode())).decode()
    return {
        "op": op,
        "mid": message,
        "pl": json.dumps({"ts": 1_789_846_903_276, "~c": 1, "pl": body}),
    }


async def follow(
    document: Any, *frames: dict[str, Any], subscribed: int = 200, hang: bool = False
) -> AsyncIterator[LiveGames | None]:
    """What a connection gives when ESPN answers with `document`, saved at
    message 10, and then sends `frames`, closing after them unless `hang`."""

    async def espn(socket: ServerConnection) -> None:
        assert json.loads(await socket.recv()) == {"op": "C"}
        await socket.send(json.dumps({"op": "C", "rc": 200, "sid": "s"}))
        assert json.loads(await socket.recv())["sid"] == "s"
        await socket.send(json.dumps({"op": "S", "rc": subscribed}))
        await socket.send(json.dumps({"op": "H", "mid": 10, "pl": CHECKPOINT}))
        for frame in frames:
            await socket.send(json.dumps(frame))
        if hang:
            await socket.wait_closed()

    def pages(request: httpx.Request) -> httpx.Response:
        if str(request.url) == CHECKPOINT:
            return httpx.Response(200, json=document)
        return httpx.Response(200, json={"ip": "host", "securePort": 1, "token": "t"})

    async with serve(espn, "localhost", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]

        def local(address: str) -> AbstractAsyncContextManager[ClientConnection]:
            return connect(f"ws://localhost:{port}")

        client = PageClient(httpx.AsyncClient(transport=httpx.MockTransport(pages)))
        async for games in follow_games(client, connect=local):
            yield games


async def states(*args: Any, **options: Any) -> list[LiveGames]:
    """Every state before the connection ended, however it did."""
    seen = []
    try:
        async for games in follow(*args, **options):
            if games is not None:
                seen.append(games)
    except SourceUnreachableError:
        pass
    return seen


def test_a_pushed_play_is_spelled_as_its_games_list_spells_it() -> None:
    listed = live_fixtures.catch(GAME, 330)
    [kept] = parse_plays(json.dumps(play_fixtures.plays(listed))).plays
    live = parse_live_games(live_fixtures.document(live_fixtures.event(GAME, listed)))

    given = live.games[GAME].plays[kept.play_id]
    assert given == {name: kept.fields[name] for name in given} | {"drive": 4018731091}
    assert kept.fields.keys() - given.keys() == {
        "priority",
        "scoreValue",
        "team",
        "isPenalty",
        "yardsAfterCatch",
        "isTurnover",
    }


def test_a_play_that_cannot_be_read_costs_the_others_nothing() -> None:
    event = live_fixtures.event(
        GAME, live_fixtures.catch(GAME, 330), live_fixtures.catch(GAME, 340)
    )
    event["drive"]["plays"][0]["players"] = [{"playerId": None}]
    live = parse_live_games(live_fixtures.document(event))

    assert list(live.games[GAME].plays) == [int(f"{GAME}340")]


async def test_changes_apply_from_the_message_the_document_was_saved_at() -> None:
    document = live_fixtures.document(
        live_fixtures.event(GAME), **live_fixtures.stats(GAME, 14880, {"3": 12})
    )
    seen = await states(
        document,
        push(9, change("/events/0/clock", "15:00"), op="R"),
        push(11, change("/events/0/clock", "13:30"), op="R"),
        push(12, change("/statistics/14880/stats/3", 20)),
        push(12, change("/statistics/14880/stats/3", 99)),
        push(
            13, change("/statistics/-16016", {"gameId": str(GAME), "stats": {}}, "add")
        ),
    )

    assert [live.games[GAME].state["clock"] for live in seen] == [
        "14:09",
        *["13:30"] * 3,
    ]
    assert [live.stats[GAME, 14880]["3"] for live in seen] == [12, 12, 20, 20]
    assert seen[0].sent_at is None
    assert seen[1].sent_at == 1_789_846_903.276


@pytest.mark.parametrize(
    "misplaced",
    [
        change("/events/0/percentComplete", 97.13),
        change("/events/1/percentComplete", 3.0),
        change(
            "/events/1/lastPlay",
            live_fixtures.pushed(live_fixtures.catch(OTHER, 400)),
        ),
        change(
            "/events/1/scoringPlays/-",
            live_fixtures.pushed(live_fixtures.catch(OTHER, 400)),
            "add",
        ),
        change("/events/2/percentComplete", 97.13),
    ],
    ids=[
        "a-final-game",
        "going-back",
        "another-game-s-play",
        "another-game-s-score",
        "a-game-not-started",
    ],
)
async def test_a_change_that_belongs_to_another_game_ends_the_connection_unread(
    misplaced: dict[str, Any],
) -> None:
    document = live_fixtures.document(
        live_fixtures.event(OTHER, status="post", played=100.0),
        live_fixtures.event(GAME, live_fixtures.catch(GAME, 330)),
        live_fixtures.event(OTHER + 1, status="pre", played=0.0),
    )
    seen = []
    with pytest.raises(GamesReordered):
        async for live in follow(document, push(11, misplaced)):
            seen.append(live)

    assert len(seen) == 1


async def test_a_play_without_an_id_does_not_belong_to_another_game() -> None:
    unnamed = live_fixtures.pushed(live_fixtures.catch(GAME, 340))
    del unnamed["playId"]
    seen = await states(
        live_fixtures.document(
            live_fixtures.event(GAME, live_fixtures.catch(GAME, 330))
        ),
        push(11, change("/events/0/lastPlay", unnamed)),
    )

    assert [list(live.games[GAME].plays) for live in seen] == [[int(f"{GAME}330")]] * 2


async def test_a_game_ending_renews_the_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(live_games, "SETTLE", 0.0)
    seen = [
        live
        async for live in follow(
            live_fixtures.document(live_fixtures.event(GAME)),
            push(11, change("/events/0/status", "post")),
            push(12, change("/events/0/summary", "Final")),
            hang=True,
        )
        if live is not None
    ]

    assert [live.games[GAME].under_way for live in seen] == [True, False]


@pytest.mark.parametrize(
    ("options", "frames", "failure"),
    [
        ({"subscribed": 404}, (), SourceUnavailableError),
        ({}, (push(11, change("/events/7/clock", "1:00")),), SourceUnreadableError),
        ({}, ({"op": "P", "mid": 11, "pl": "<html>"},), SourceUnreadableError),
        ({"hang": True}, (), SourceUnreachableError),
    ],
    ids=["no-topic", "unappliable", "garbled", "silent"],
)
async def test_a_connection_that_cannot_be_followed_fails(
    monkeypatch: pytest.MonkeyPatch,
    options: dict[str, Any],
    frames: tuple[dict[str, Any], ...],
    failure: type[Exception],
) -> None:
    monkeypatch.setattr(live_games, "SILENCE", 0.2)
    document = live_fixtures.document(live_fixtures.event(GAME))
    with pytest.raises(failure) as raised:
        async for _ in follow(document, *frames, **options):
            pass
    assert raised.type is failure
