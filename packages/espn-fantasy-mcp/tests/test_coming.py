"""A game's summary kept for the season before it showed the game over, and a
summary ESPN will not serve taken for a failure of the whole estimate."""

from collections.abc import Awaitable, Callable
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy import NflGame, NflSeasonSchedule
from espn_fantasy.game_summaries import GameSummary
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import PUBLIC_LIFETIME, PUBLIC_POLICY, PUBLIC_SOURCE
from espn_fantasy_mcp.coming import Recent, coming_projections, game_summary
from fantasy_engine.coming_projections import Coming
from fantasy_engine.projection_chain import Chain
from fantasy_engine.projection_model import Season
from fantasy_state import SqliteReadCache, connect, open_history_store
from test_player_tools import Clock

GAME = 401


def summary(
    *, final: bool, finish: str | None = "2026-12-21T00:26:13Z", home: int = 1
) -> httpx.Response:
    """A summary carrying only what reading one needs."""
    teams = [{"team": {"id": str(club)}, "statistics": []} for club in (home, home + 1)]
    end = {"text": "End of Game", "type": {"id": "66"}, "wallclock": finish}
    body: dict[str, Any] = {
        "header": {
            "id": str(GAME),
            "competitions": [
                {
                    "competitors": [
                        {"team": teams[0]["team"], "homeAway": "home"},
                        {"team": teams[1]["team"], "homeAway": "away"},
                    ],
                    "status": {"type": {"completed": final}},
                }
            ],
        },
        "boxscore": {"players": teams, "teams": teams},
        "drives": {
            "previous": [
                {
                    "team": team["team"],
                    "offensivePlays": 1,
                    "plays": [end] if final and i else [],
                }
                for i, team in enumerate(teams)
            ]
        },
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
            return await game_summary(http, GAME, (), settled=settled)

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


def test_a_settled_final_missing_its_clock_is_retried(tmp_path: Path) -> None:
    async def steps(read: Read, clock: Clock) -> None:
        first = await read(False)
        assert first is not None and first.ended_at is None
        clock.now = 7 * 86400
        repaired = await read(True)
        assert repaired is not None and repaired.ended_at is not None

    reads(tmp_path, [summary(final=True, finish=None), summary(final=True)], steps)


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


def test_a_final_after_the_poll_contributes_only_at_the_next_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kickoff = datetime(2026, 12, 20, 18, tzinfo=UTC)
    games = {}
    ends = {1: kickoff + timedelta(hours=3), 3: kickoff + timedelta(hours=4)}
    for home in ends:
        game = NflGame(home, 1, home, home + 1, kickoff, True)
        games[home, 1] = games[home + 1, 1] = game
    nfl = NflSeasonSchedule(teams={}, games=games)

    def answer(request: httpx.Request) -> httpx.Response:
        if "event" in request.url.params:
            home = int(request.url.params["event"])
            return summary(final=True, home=home, finish=ends[home].isoformat())
        return httpx.Response(200, json={"players": [], "events": []})

    def capture(
        season: Season, week: int, now: float, *args: Any, **kwargs: Any
    ) -> Coming:
        expected = {
            c: end.timestamp()
            for home, end in ends.items()
            if end.timestamp() <= now
            for c in (home, home + 1)
        }
        assert season.finals == {(club, week): end for club, end in expected.items()}
        assert {
            club: weeks[week].over_at for club, weeks in kwargs["games"].items()
        } == expected
        return Coming(week, {}, {})

    monkeypatch.setattr("espn_fantasy_mcp.coming.coming_lines", capture)

    async def run() -> None:
        http = EspnHttpClient(
            credentials=None,
            policy=PUBLIC_POLICY,
            transport=httpx.MockTransport(answer),
            telemetry=lambda record: None,
        )
        try:
            with closing(open_history_store(tmp_path / "history.sqlite3")) as history:
                for offset in (-1, 0):
                    found = await coming_projections(
                        http,
                        history,
                        season=2026,
                        nfl=nfl,
                        now=ends[3].timestamp() + offset,
                        kept=Recent(),
                        chain=Chain(),
                    )
                    assert found is not None
                    assert found.in_play == ({3, 4} if offset < 0 else set())
        finally:
            await http.aclose()

    anyio.run(run)
