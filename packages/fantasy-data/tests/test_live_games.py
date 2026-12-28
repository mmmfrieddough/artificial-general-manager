"""A held document drifting from ESPN's would put one game's clock or play on
another, and a dead connection would leave the last state looking current."""

import asyncio
import base64
import json
import zlib
from collections.abc import AsyncIterator, Mapping
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any

import httpx
import live_fixtures
import play_fixtures
import pytest
from fantasy_data import (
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


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def address(message: int) -> str:
    return f"https://fcast.espncdn.com/topic/games/message/{message}/checkpoint"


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
    document: Any,
    *frames: dict[str, Any],
    first: int = 10,
    saved: Mapping[int, Any] | None = None,
    linked: Mapping[str, Any] | None = None,
    asked: list[str] | None = None,
    subscribed: int = 200,
    hang: bool = False,
    opens: bool = True,
    beats: bool = False,
    closes: bool = True,
) -> AsyncIterator[LiveGames | None]:
    """What a connection gives when ESPN answers with `document`, saved at message
    `first`, and then sends `frames`, with a whole document at each message of
    `saved` and at each address of `linked`. It then closes, or with `hang` says
    nothing more, or with `beats` only that it is still there. Without `opens` it
    never gives `document`. Without `closes`, its closing ends the states and does
    not raise."""
    whole = {address(at): one for at, one in {first: document, **(saved or {})}.items()}
    whole |= linked or {}

    async def espn(socket: ServerConnection) -> None:
        assert json.loads(await socket.recv()) == {"op": "C"}
        await socket.send(json.dumps({"op": "C", "rc": 200, "sid": "s"}))
        assert json.loads(await socket.recv())["sid"] == "s"
        await socket.send(json.dumps({"op": "S", "rc": subscribed}))
        opening = {"op": "H", "mid": first, "pl": address(first)}
        if opens:
            await socket.send(json.dumps(opening))
        for frame in frames:
            await socket.send(json.dumps(frame))
        while beats:
            await socket.send(json.dumps({"op": "B"}))
            await asyncio.sleep(0.01)
        if hang:
            await socket.wait_closed()

    def pages(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url in whole:
            if asked is not None:
                asked.append(url)
            return httpx.Response(200, json=whole[url])
        return httpx.Response(200, json={"ip": "host", "securePort": 1, "token": "t"})

    async with serve(espn, "localhost", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]

        def local(address: str) -> AbstractAsyncContextManager[ClientConnection]:
            return connect(f"ws://localhost:{port}")

        client = PageClient(httpx.AsyncClient(transport=httpx.MockTransport(pages)))
        try:
            async for games in follow_games(client, connect=local):
                yield games
        except SourceUnreachableError:
            if closes:
                raise


async def states(*args: Any, **options: Any) -> list[LiveGames]:
    """Every state given before the connection closed."""
    given = follow(*args, closes=False, **options)
    return [games async for games in given if games is not None]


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


async def test_a_report_can_change_without_a_stat_and_belongs_to_one_game() -> None:
    document = live_fixtures.document(
        live_fixtures.event(GAME),
        live_fixtures.event(OTHER),
        **live_fixtures.stats(OTHER, 14880, {}),
    )
    report = {"status": "Questionable", "type": {"id": "2"}}
    path = "/statistics/14880/injury"
    before, added, revised, withdrawn = await states(
        document,
        push(11, change(path, report, "add")),
        push(12, change(f"{path}/status", "Out"), change(f"{path}/type/id", "4")),
        push(13, {"op": "remove", "path": path}),
    )

    assert before.games[OTHER].injuries == withdrawn.games[OTHER].injuries == {}
    assert added.games[GAME].injuries == {}
    assert added.games[OTHER].injuries == {14880: report}
    assert revised.games[OTHER].injuries == {
        14880: {"status": "Out", "type": {"id": "4"}}
    }
    assert before.stats == revised.stats == {(OTHER, 14880): {}}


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
    assert [live.message for live in seen] == [10, 11, 12, 13]
    assert seen[0].sent_at is None
    assert seen[1].sent_at == 1_789_846_903.276


def week(clock: str = "14:09") -> dict[str, Any]:
    return live_fixtures.document(
        live_fixtures.event(OTHER, status="post", played=100.0),
        live_fixtures.event(
            GAME, live_fixtures.catch(GAME, 330), clock=clock, played=50.0
        ),
        live_fixtures.event(OTHER + 1, status="pre", played=0.0),
    )


@pytest.mark.parametrize(
    "misplaced",
    [
        change("/events/0/percentComplete", 97.13),
        change("/events/1/percentComplete", 40.0),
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
        change("/events/7/clock", "1:00"),
    ],
    ids=[
        "a-final-game",
        "going-back",
        "another-game-s-play",
        "another-game-s-score",
        "a-game-not-started",
        "no-such-game",
    ],
)
async def test_a_change_out_of_place_waits_for_the_next_whole_document(
    misplaced: dict[str, Any],
) -> None:
    asked: list[str] = []
    seen = await states(
        week(),
        push(11, misplaced),
        push(12, change("/events/1/clock", "13:59")),
        {"op": "I", "mid": 13},
        push(14, change("/events/1/clock", "13:40")),
        saved={13: week("13:58")},
        asked=asked,
    )

    assert [live.games[GAME].state["clock"] for live in seen] == [
        "14:09",
        "13:58",
        "13:40",
    ]
    assert asked == [address(10), address(13)]


async def test_a_lost_change_is_made_good_from_the_next_whole_document() -> None:
    seen = await states(
        week(),
        push(12, change("/events/1/clock", "13:59")),
        {"op": "I", "mid": 13},
        saved={13: week("13:58")},
    )
    assert [live.games[GAME].state["clock"] for live in seen] == ["14:09", "13:58"]


async def test_a_change_lost_just_before_a_whole_document_is_noticed() -> None:
    seen = await states(week(), {"op": "I", "mid": 12}, saved={12: week("13:58")})
    assert [live.games[GAME].state["clock"] for live in seen] == ["14:09", "13:58"]


async def test_nothing_says_a_doubted_state_still_stands() -> None:
    given = [
        live
        async for live in follow(
            week(),
            push(11, change("/events/0/percentComplete", 97.13)),
            {"op": "B"},
            {"op": "I", "mid": 12},
            {"op": "B"},
            saved={12: week()},
            closes=False,
        )
    ]
    assert [live is None for live in given] == [False, False, True]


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


async def test_a_game_ending_brings_a_whole_document_on_the_same_connection() -> None:
    seen = await states(
        week(),
        push(11, change("/events/1/status", "post")),
        push(12, change("/events/1/summary", "Final", "add")),
        {"op": "I", "mid": 13},
        {"op": "I", "mid": 14},
        saved={13: week("0:00")},
    )

    clocks = [live.games[GAME].state["clock"] for live in seen]
    assert clocks == ["14:09"] * 3 + ["0:00"]


async def test_a_connection_ends_after_a_day_unless_a_game_is_under_way(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(live_games, "RENEW", 0.0)
    ending = push(11, change("/events/1/status", "post"))
    given = [live async for live in follow(week(), {"op": "B"}, ending, closes=False)]
    assert len(given) == 3


RECORDED = Path(__file__).parent / "recorded_feed"


@pytest.mark.parametrize("name", [one.stem for one in sorted(RECORDED.glob("*.json"))])
async def test_what_espn_really_sent_is_followed_on_one_connection(name: str) -> None:
    """Clips of the feed cut down to the fields read here: an extra point listed
    under a negative id, a clock put back a second, a finished game moved down the
    list and one given its last drive's end, and the games reordered, for which
    alone ESPN points at a whole document."""
    clip = json.loads((RECORDED / f"{name}.json").read_text())
    stats: dict[str, Any] = {"statistics": {}}
    frames: list[dict[str, Any]] = []
    pages: dict[str, Any] = {}
    for one in clip["messages"]:
        if pointer := one.get("points_at"):
            pages[pointer["edgeUrl"]] = one["document"] | stats
            frames.append({"op": "P", "mid": one["mid"], "pl": json.dumps(pointer)})
        elif "changes" in one:
            frames.append(push(one["mid"], *one["changes"]))
        else:
            frames.append({"op": "I", "mid": one["mid"]})
    asked: list[str] = []
    seen = await states(
        clip["document"] | stats,
        *frames,
        first=clip["saved_at"],
        linked=pages,
        asked=asked,
    )

    assert asked == [address(clip["saved_at"]), *pages]
    assert seen[-1].games == parse_live_games(clip["ends_on"] | stats).games
    assert all(
        str(play).startswith(str(game_id))
        for live in seen
        for game_id, game in live.games.items()
        for play in game.plays
    )


@pytest.mark.parametrize(
    ("options", "frames", "failure"),
    [
        ({"subscribed": 404}, (), SourceUnavailableError),
        ({}, ({"op": "P", "mid": 11, "pl": "<html>"},), SourceUnreadableError),
        ({"hang": True}, (), SourceUnreachableError),
    ],
    ids=["no-topic", "garbled", "silent"],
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


@pytest.mark.parametrize("opens", [True, False], ids=["doubted", "never-given"])
async def test_a_connection_without_a_document_to_trust_is_given_up(
    monkeypatch: pytest.MonkeyPatch, opens: bool
) -> None:
    monkeypatch.setattr(live_games, "DOUBTED", 0.05)
    lost = push(12, change("/events/1/clock", "13:59"))
    with pytest.raises(SourceUnavailableError):
        async for _ in follow(week(), lost, opens=opens, beats=True):
            pass
