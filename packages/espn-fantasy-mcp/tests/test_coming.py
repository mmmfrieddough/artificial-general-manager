"""A game's summary kept for the season before it showed the game over, and a
summary ESPN will not serve taken for a failure of the whole estimate."""

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import anyio
import httpx
from espn_fantasy.game_summaries import GameSummary
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import PUBLIC_LIFETIME, PUBLIC_SOURCE
from espn_fantasy_mcp.coming import _summary
from fantasy_state import SqliteReadCache, connect
from test_player_tools import Clock

GAME = 401


def summary(*, final: bool) -> httpx.Response:
    """A summary carrying only what reading one needs."""
    teams = [{"team": {"id": str(club)}, "statistics": []} for club in (1, 2)]
    body: dict[str, Any] = {
        "header": {
            "id": str(GAME),
            "competitions": [
                {
                    "competitors": [
                        {"team": {"id": "1"}, "homeAway": "home"},
                        {"team": {"id": "2"}, "homeAway": "away"},
                    ],
                    "status": {"type": {"completed": final}},
                }
            ],
        },
        "boxscore": {"players": [], "teams": teams},
        "drives": {"previous": []},
    }
    return httpx.Response(200, json=body)


type Read = Callable[[bool], Awaitable[GameSummary | None]]


def reads(
    tmp_path: Path, answers: list[httpx.Response], steps: Callable[[Read, Clock], Any]
) -> list[httpx.Request]:
    """Run `steps` against ESPN answering `answers` in turn, through the cache
    the public reads keep, and return what ESPN was asked."""
    asked: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return answers[len(asked) - 1]

    clock = Clock()

    async def run() -> None:
        http = EspnHttpClient(
            credentials=None,
            policy=TransportPolicy(max_attempts=1),
            cache=SqliteReadCache(
                connect(tmp_path / "state.sqlite3"),
                source=PUBLIC_SOURCE,
                lifetime=PUBLIC_LIFETIME,
                now=clock,
            ),
            transport=httpx.MockTransport(answer),
            telemetry=lambda record: None,
        )

        async def read(settled: bool) -> GameSummary | None:
            return await _summary(http, GAME, (), settled=settled)

        try:
            await steps(read, clock)
        finally:
            await http.aclose()

    anyio.run(run)
    return asked


def test_a_settled_week_keeps_a_summary_showing_the_game_over(tmp_path: Path) -> None:
    found: list[GameSummary | None] = []

    async def steps(read: Read, clock: Clock) -> None:
        found.append(await read(True))
        clock.now = 60 * 86400.0
        found.append(await read(True))

    asked = reads(tmp_path, [summary(final=True)], steps)

    assert [one is not None and one.final for one in found] == [True, True]
    assert len(asked) == 1


def test_a_summary_read_before_the_game_was_over_is_read_again(tmp_path: Path) -> None:
    # Read in overtime, while the week was still being played.
    found: list[GameSummary | None] = []

    async def steps(read: Read, clock: Clock) -> None:
        await read(False)
        clock.now = 60
        found.append(await read(True))
        clock.now = 60 * 86400.0
        found.append(await read(True))

    asked = reads(tmp_path, [summary(final=False), summary(final=True)], steps)

    assert [one is not None and one.final for one in found] == [True, True]
    assert len(asked) == 2


def test_a_live_summary_does_not_hide_a_final_on_the_next_poll(tmp_path: Path) -> None:
    found: list[GameSummary | None] = []

    async def steps(read: Read, clock: Clock) -> None:
        found.append(await read(False))
        clock.now = 300
        found.append(await read(False))

    reads(tmp_path, [summary(final=False), summary(final=True)], steps)
    assert [one.final for one in found if one is not None] == [False, True]


def test_a_summary_espn_refuses_or_serves_unreadable_is_none(tmp_path: Path) -> None:
    found: list[GameSummary | None] = []

    async def steps(read: Read, clock: Clock) -> None:
        found.append(await read(False))
        found.append(await read(False))

    reads(
        tmp_path,
        [httpx.Response(503), httpx.Response(200, json={"header": None})],
        steps,
    )

    assert found == [None, None]
