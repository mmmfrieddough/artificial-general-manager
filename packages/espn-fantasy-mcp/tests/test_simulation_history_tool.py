"""ESPN's simulation history the agent would report as ESPN's word: one team's
figures under another, another league's or season's run read as this one's, a
figure dated by when the recorder read it rather than when ESPN ran it, a
settled figure or the simulation's own noise repeated run after run, and an
answer the runtime would cut from the middle."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.transport import EspnHttpClient
from espn_fantasy_mcp import MAX_HISTORY_CHANGES, build_server
from fantasy_state import (
    CURRENT,
    DRAFT_DAY,
    HISTORY_PATH_VARIABLE,
    SIMULATION,
    Fact,
    Run,
    SqliteHistory,
    open_history,
    read_credentials,
)
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from synthetic import LEAGUE_ID, SEASON, TEAM_ID, install

RIVAL = 7


def ran(month: int, day: int) -> datetime:
    """ESPN's run on that day, at the hour of its nightly run."""
    return datetime(SEASON, month, day, 8, 48, tzinfo=UTC)


def simulated(
    team: int,
    run: Run,
    when: datetime,
    *,
    title: float,
    bye: float = 0.0,
    playoffs: float = 1.0,
    league: int = LEAGUE_ID,
    season: int = SEASON,
) -> Fact:
    results = {
        "id": team,
        "championPct": title,
        "playoffByePct": bye,
        "playoffPct": playoffs,
    }
    return Fact(
        "simulations",
        (season, league, team, run),
        # A fraction of a second past the whole second the run is reported at.
        (when.timestamp() + 0.04, json.dumps(results)),
    )


def keep(log: SqliteHistory, at: datetime, *facts: Fact, season: int = SEASON) -> None:
    log.record_attempt(
        source=SIMULATION,
        started_at=at.timestamp() - 2,
        finished_at=at.timestamp(),
        outcome="read",
        season=season,
        facts=facts,
    )


@pytest.fixture
def history_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    install(tmp_path, monkeypatch)
    path = tmp_path / "history.sqlite3"
    monkeypatch.setenv(HISTORY_PATH_VARIABLE, str(path))
    return path


def refuse(request: httpx.Request) -> httpx.Response:
    raise AssertionError(f"the history asked ESPN for {request.url}")


def server() -> MCPServer:
    def connect_espn() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            transport=httpx.MockTransport(refuse),
            telemetry=lambda record: None,
        )

    return build_server(connect_espn)


def history(arguments: dict[str, Any]) -> Any:
    result = anyio.run(server().call_tool, "espn_get_simulation_history", arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def times(entries: dict[str, Any]) -> list[tuple[datetime, Any]]:
    return [
        (datetime.fromisoformat(moment), value) for moment, value in entries.items()
    ]


@pytest.mark.usefixtures("history_path")
def test_each_figure_is_dated_by_espns_run_and_kept_where_it_moved() -> None:
    log = open_history()
    last_season = datetime(SEASON - 1, 12, 4, 8, 48, tzinfo=UTC)
    keep(
        log,
        last_season,
        simulated(TEAM_ID, CURRENT, last_season, title=0.8, season=SEASON - 1),
        season=SEASON - 1,
    )
    first_read = datetime(SEASON, 12, 3, 14, 0, 7, tzinfo=UTC)
    keep(
        log,
        first_read,
        simulated(TEAM_ID, DRAFT_DAY, ran(10, 18), title=0.1, bye=0.05, playoffs=0.5),
        simulated(TEAM_ID, CURRENT, ran(12, 3), title=0.3, bye=0.2, playoffs=0.9),
        simulated(RIVAL, CURRENT, ran(12, 3), title=0.6),
        # Another league's team of the same id.
        simulated(TEAM_ID, CURRENT, ran(12, 3), title=0.9, league=LEAGUE_ID + 1),
    )
    keep(
        log,
        datetime(SEASON, 12, 4, 14, 0, 7, tzinfo=UTC),
        simulated(TEAM_ID, CURRENT, ran(12, 4), title=0.32, bye=0.2),
    )
    last_read = datetime(SEASON, 12, 5, 14, 0, 7, tzinfo=UTC)
    # A title share that moved by a fraction of a percent.
    keep(
        log, last_read, simulated(TEAM_ID, CURRENT, ran(12, 5), title=0.3215, bye=0.25)
    )
    log.close()

    read = history({})

    (mine,) = read["teams"]
    assert mine["team_id"] == TEAM_ID
    assert mine["draft_day"] == {
        "title_chance": 0.1,
        "bye_chance": 0.05,
        "playoff_chance": 0.5,
    }
    assert times(mine["title_chance"]) == [(ran(12, 3), 0.3), (ran(12, 4), 0.32)]
    assert times(mine["bye_chance"]) == [(ran(12, 3), 0.2), (ran(12, 5), 0.25)]
    assert times(mine["playoff_chance"]) == [(ran(12, 3), 0.9), (ran(12, 4), 1.0)]
    assert datetime.fromisoformat(read["recorded_since"]) == first_read
    assert datetime.fromisoformat(read["last_read"]) == last_read


@pytest.mark.usefixtures("history_path")
def test_named_teams_come_back_in_the_order_named() -> None:
    log = open_history()
    keep(
        log,
        datetime(SEASON, 12, 3, 14, 0, 7, tzinfo=UTC),
        simulated(TEAM_ID, CURRENT, ran(12, 3), title=0.3),
        simulated(RIVAL, CURRENT, ran(12, 3), title=0.6),
    )
    log.close()

    rival, unseen = history({"team_ids": [RIVAL, 99]})["teams"]

    assert rival["team_id"] == RIVAL
    assert times(rival["title_chance"]) == [(ran(12, 3), 0.6)]
    assert unseen == {
        "team_id": 99,
        "draft_day": None,
        "title_chance": {},
        "bye_chance": {},
        "playoff_chance": {},
    }


@pytest.mark.usefixtures("history_path")
def test_a_history_the_runtime_would_cut_is_refused() -> None:
    log = open_history()
    runs = MAX_HISTORY_CHANGES // 6 + 1
    for n in range(runs):
        when = datetime.fromtimestamp(ran(10, 18).timestamp() + n * 86400, UTC)
        # Each run moves every figure of both teams.
        share = 0.25 + 0.5 * (n % 2)
        keep(
            log,
            when,
            *(
                simulated(team, CURRENT, when, title=share, bye=share, playoffs=share)
                for team in (TEAM_ID, RIVAL)
            ),
        )
    log.close()

    with pytest.raises(ToolError) as refused:
        anyio.run(
            server().call_tool,
            "espn_get_simulation_history",
            {"team_ids": [TEAM_ID, RIVAL]},
        )

    assert f"holds {6 * runs} changes" in str(refused.value)
    assert "name fewer teams" in str(refused.value)
    assert history({"team_ids": [RIVAL]})["teams"][0]["team_id"] == RIVAL


@pytest.mark.usefixtures("history_path")
def test_before_the_first_read_nothing_was_observed() -> None:
    read = history({})

    assert read["recorded_since"] is None
    assert read["last_read"] is None
    (mine,) = read["teams"]
    assert mine["draft_day"] is None
    assert mine["title_chance"] == {}
