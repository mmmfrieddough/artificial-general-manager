"""Projection history the agent would report as what happened: a change put
under the wrong player, week or moment, another league's points read as this
one's, another season's record read as this one's, a missing record read as a
broken one, and an answer the runtime would cut from the middle.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.transport import EspnHttpClient
from espn_fantasy_mcp import MAX_HISTORY_CHANGES, build_server
from fantasy_state import (
    HISTORY_PATH_VARIABLE,
    REST_OF_SEASON,
    TEMPLATE,
    WEEK,
    Fact,
    Split,
    SqliteHistory,
    open_history,
    read_credentials,
)
from fantasy_state import SEASON as SEASON_PROJECTION
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from synthetic import SEASON, install, league_body

GIBBS = 4429795
NACUA = 4426515
MAHOMES = 3139477
DETROIT_DEFENCE = -16008
NEVER_PROJECTED = 4036378

POSITIONS = {GIBBS: 2, NACUA: 3, MAHOMES: 1, DETROIT_DEFENCE: 16}

HALF_PPR = [
    {"statId": 3, "points": 0.04, "isReverseItem": False, "pointsOverrides": {}},
    {"statId": 24, "points": 0.1, "isReverseItem": False, "pointsOverrides": {}},
    {"statId": 42, "points": 0.1, "isReverseItem": False, "pointsOverrides": {}},
    {"statId": 53, "points": 0.5, "isReverseItem": False, "pointsOverrides": {}},
    # A defence's sack is worth more than anyone else's.
    {"statId": 99, "points": 0.5, "isReverseItem": False, "pointsOverrides": {"16": 1}},
]

FIRST_POLL = datetime(2026, 10, 3, 16, 15, 7, tzinfo=UTC)


def poll(n: int) -> datetime:
    return FIRST_POLL + timedelta(minutes=5 * n)


def at(n: int) -> float:
    """The `n`th poll's time as the recorder stamps it, a fraction of a second
    past the whole second it is reported at."""
    return poll(n).timestamp() + 0.4


def projected(
    player: int, stats: str | None, *, week: int | None = 6, split: Split = WEEK
) -> Fact:
    return Fact(
        "projections",
        (SEASON, player, split, week if split == WEEK else None),
        (stats,),
    )


def details(
    player: int, status: str | None = None, *, position: int | None = None
) -> Fact:
    return Fact(
        "players",
        (SEASON, player),
        (None, None, position or POSITIONS[player], "[]", status, None, None),
    )


def keep(log: SqliteHistory, n: int, *facts: Fact, season: int = SEASON) -> None:
    log.record_attempt(
        source=TEMPLATE,
        started_at=at(n) - 1,
        finished_at=at(n),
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


@pytest.fixture
def recorded(history_path: Path) -> None:
    log = open_history()
    # Last season's, earlier than anything this season, which neither the
    # players nor the coverage may take in.
    keep(
        log,
        -100_000,
        Fact("projections", (SEASON - 1, GIBBS, WEEK, 6), ('{"24":40}',)),
        season=SEASON - 1,
    )
    keep(
        log,
        0,
        projected(MAHOMES, '{"3":260}'),
        projected(GIBBS, '{"24":80}'),
        projected(NACUA, '{"53":7}'),
        projected(GIBBS, '{"24":75}', week=7),
        projected(GIBBS, '{"24":900}', split=SEASON_PROJECTION),
        projected(NACUA, '{"53":80}', split=SEASON_PROJECTION),
        projected(GIBBS, '{"24":980}', split=REST_OF_SEASON),
        details(MAHOMES),
        details(GIBBS, "ACTIVE"),
        details(NACUA, "QUESTIONABLE"),
    )
    keep(log, 1, projected(GIBBS, '{"24":84}'), projected(NACUA, '{"53":7}'))
    keep(
        log,
        2,
        projected(GIBBS, '{"24":84}'),
        projected(NACUA, None),
        projected(GIBBS, '{"24":900}', split=SEASON_PROJECTION),
        projected(NACUA, '{"53":73}', split=SEASON_PROJECTION),
        details(GIBBS, "ACTIVE"),
        details(NACUA, "OUT"),
    )
    log.close()


def league(request: httpx.Request) -> httpx.Response:
    if request.url.params["view"] == "mSettings":
        return httpx.Response(
            200,
            json=league_body(
                scoring_period=13,
                lineup_slot_counts={"0": 1, "2": 2, "4": 2, "16": 1, "20": 6},
                scoring_items=HALF_PPR,
            ),
        )
    raise AssertionError(f"the history asked ESPN for {request.url}")


def server() -> MCPServer:
    def connect_espn() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            transport=httpx.MockTransport(league),
            telemetry=lambda record: None,
        )

    return build_server(connect_espn)


def history(arguments: dict[str, Any]) -> Any:
    result = anyio.run(server().call_tool, "espn_get_projection_history", arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def refusal(arguments: dict[str, Any]) -> str:
    with pytest.raises(ToolError) as refused:
        anyio.run(server().call_tool, "espn_get_projection_history", arguments)
    return str(refused.value)


def times(entries: dict[str, Any]) -> list[tuple[datetime, Any]]:
    """A history's entries in the order the result lists them, each time read
    back as the moment it names."""
    return [
        (datetime.fromisoformat(moment), value) for moment, value in entries.items()
    ]


def weeks(player: dict[str, Any]) -> dict[int, list[tuple[datetime, Any]]]:
    return {int(week): times(entries) for week, entries in player["weeks"].items()}


EMPTY: dict[str, dict[str, Any]] = {
    "weeks": {},
    "season": {},
    "rest_of_season": {},
    "statuses": {},
}


@pytest.mark.usefixtures("recorded")
def test_each_players_changes_come_back_under_his_weeks_in_the_order_named() -> None:
    # Neither id order nor the order the record first saw them in.
    read = history({"player_ids": [NACUA, MAHOMES, GIBBS]})

    nacua, mahomes, gibbs = read["players"]
    assert nacua["player_id"] == NACUA
    assert weeks(nacua) == {6: [(poll(0), 3.5), (poll(2), None)]}
    assert times(nacua["season"]) == [(poll(0), 40.0), (poll(2), 36.5)]
    assert times(nacua["rest_of_season"]) == []
    assert times(nacua["statuses"]) == [(poll(0), "QUESTIONABLE"), (poll(2), "OUT")]
    assert mahomes["player_id"] == MAHOMES
    assert weeks(mahomes) == {6: [(poll(0), 10.4)]}
    assert times(mahomes["statuses"]) == [(poll(0), None)]
    assert gibbs["player_id"] == GIBBS
    assert weeks(gibbs) == {
        6: [(poll(0), 8.0), (poll(1), 8.4)],
        7: [(poll(0), 7.5)],
    }
    assert times(gibbs["season"]) == [(poll(0), 90.0)]
    assert times(gibbs["rest_of_season"]) == [(poll(0), 98.0)]
    assert times(gibbs["statuses"]) == [(poll(0), "ACTIVE")]
    assert datetime.fromisoformat(read["recorded_since"]) == poll(0)
    assert datetime.fromisoformat(read["last_polled"]) == poll(2)


@pytest.mark.usefixtures("recorded")
def test_weeks_named_narrow_the_weekly_histories_to_those_weeks() -> None:
    read = history({"player_ids": [GIBBS], "weeks": [9, 7]})

    (gibbs,) = read["players"]
    assert weeks(gibbs) == {7: [(poll(0), 7.5)], 9: []}
    assert times(gibbs["season"]) == [(poll(0), 90.0)]
    assert times(gibbs["rest_of_season"]) == [(poll(0), 98.0)]
    assert times(gibbs["statuses"]) == [(poll(0), "ACTIVE")]


@pytest.mark.usefixtures("history_path")
def test_each_figure_is_the_stat_line_scored_by_this_leagues_rules() -> None:
    log = open_history()
    keep(
        log,
        0,
        projected(NACUA, '{"42":70,"53":10}', week=8),
        projected(DETROIT_DEFENCE, '{"99":3}', week=8),
        details(NACUA),
        details(DETROIT_DEFENCE),
    )
    log.close()

    nacua, defence = history({"player_ids": [NACUA, DETROIT_DEFENCE]})["players"]

    assert weeks(nacua) == {8: [(poll(0), 12.0)]}
    assert weeks(defence) == {8: [(poll(0), 3.0)]}


@pytest.mark.usefixtures("history_path")
def test_each_figure_takes_the_position_recorded_when_it_was_seen() -> None:
    # A defence's sack scores more than anyone else's, so moving a player to
    # another position after a change must not rescore it.
    log = open_history()
    keep(log, 0, projected(GIBBS, '{"99":3}', week=8), details(GIBBS, position=16))
    keep(log, 1, details(GIBBS))
    keep(log, 2, projected(GIBBS, '{"99":4}', week=8))
    log.close()

    (gibbs,) = history({"player_ids": [GIBBS]})["players"]

    assert weeks(gibbs) == {8: [(poll(0), 3.0), (poll(2), 2.0)]}


@pytest.mark.usefixtures("history_path")
def test_a_figure_from_before_positions_were_recorded_takes_the_first_one() -> None:
    # A defence's sack scores by its position alone.
    log = open_history()
    unpositioned = Fact(
        "players", (SEASON, DETROIT_DEFENCE), (None, 8, None, None, None, None, None)
    )
    keep(log, 0, projected(DETROIT_DEFENCE, '{"99":3}', week=8), unpositioned)
    keep(log, 1, details(DETROIT_DEFENCE))
    log.close()

    (defence,) = history({"player_ids": [DETROIT_DEFENCE]})["players"]

    assert weeks(defence) == {8: [(poll(0), 3.0)]}


@pytest.mark.usefixtures("recorded")
def test_a_player_never_recorded_comes_back_with_nothing_under_him() -> None:
    read = history({"player_ids": [NEVER_PROJECTED]})

    assert read["players"] == [{"player_id": NEVER_PROJECTED, **EMPTY}]
    assert datetime.fromisoformat(read["recorded_since"]) == poll(0)


def test_a_record_not_yet_started_answers_with_no_coverage(history_path: Path) -> None:
    read = history({"player_ids": [GIBBS]})

    assert read == {
        "recorded_since": None,
        "last_polled": None,
        "gaps": [],
        "players": [{"player_id": GIBBS, **EMPTY}],
    }
    assert not history_path.exists()


@pytest.mark.usefixtures("history_path")
@pytest.mark.parametrize("player_ids", [[], list(range(1, 12))])
def test_no_players_or_more_than_ten_are_refused(player_ids: list[int]) -> None:
    refusal({"player_ids": player_ids})


@pytest.mark.usefixtures("history_path")
def test_more_changes_than_one_reply_carries_are_refused_rather_than_cut() -> None:
    # The runtime keeps only the head and a short tail of an oversized reply,
    # so whole players' or weeks' histories would drop out of the middle.
    players = list(range(1, 11))
    log = open_history()
    for n in range(MAX_HISTORY_CHANGES // len(players) + 1):
        keep(
            log,
            n,
            *(
                projected(player, f'{{"24":{10 * n + player}}}', week=8)
                for player in players
            ),
        )
    log.close()

    refused = refusal({"player_ids": players})
    narrowed = history({"player_ids": players, "weeks": [9]})

    assert str(MAX_HISTORY_CHANGES) in refused
    assert [player["weeks"] for player in narrowed["players"]] == [{"9": {}}] * 10


@pytest.mark.usefixtures("history_path")
def test_a_revision_that_does_not_move_the_figure_shown_is_left_out() -> None:
    # A history of every stat revision would bury the moves the owner asks
    # about. The fourth revises targets, which this league does not score.
    log = open_history()
    for n, stats in enumerate(
        [
            '{"42":148.312}',
            '{"42":148.349}',
            '{"42":148.351}',
            '{"42":148.351,"58":9}',
            None,
            '{"42":150}',
        ]
    ):
        keep(log, n, projected(GIBBS, stats, week=8))
    log.close()

    (gibbs,) = history({"player_ids": [GIBBS]})["players"]

    assert weeks(gibbs) == {
        8: [(poll(0), 14.83), (poll(2), 14.84), (poll(4), None), (poll(5), 15.0)]
    }


@pytest.mark.usefixtures("history_path")
def test_a_stretch_without_polls_is_listed_so_a_change_after_it_is_not_overdated() -> (
    None
):
    log = open_history()
    for n in (0, 1, 2, 9, 10):
        keep(log, n, projected(GIBBS, f'{{"24":{100 + 10 * n}}}', week=8))
    log.close()

    read = history({"player_ids": [GIBBS]})

    assert [
        (datetime.fromisoformat(gap["start"]), datetime.fromisoformat(gap["end"]))
        for gap in read["gaps"]
    ] == [(poll(2), poll(9))]


@pytest.mark.usefixtures("history_path")
def test_a_stretch_no_entry_follows_is_left_out() -> None:
    log = open_history()
    for n in (0, 1, 2, 9):
        keep(log, n, projected(GIBBS, '{"24":100}', week=8))
    log.close()

    assert history({"player_ids": [GIBBS]})["gaps"] == []


@pytest.mark.usefixtures("history_path")
def test_weekly_stat_revisions_keep_the_baseline_and_changes_in_unscored_stats() -> (
    None
):
    log = open_history()
    for n, targets in [(0, 3), (1, 4), (2, 5), (9, 0), (10, 6)]:
        stats = {"53": 2, "42": 40}
        if targets:
            stats["58"] = targets
        keep(log, n, projected(GIBBS, json.dumps(stats)))
    log.close()
    read = history(
        {
            "player_ids": [GIBBS],
            "weeks": [6],
            "since": poll(2).isoformat(),
            "until": poll(9).isoformat(),
            "stats": ["targets", "Receptions"],
        }
    )
    assert weeks(read["players"][0])[6] == [
        (poll(n), {"points": 5.0, "stats": {"targets": targets, "receptions": 2}})
        for n, targets in [(1, 4), (2, 5), (9, 0)]
    ]
    assert len(read["gaps"]) == 1


@pytest.mark.usefixtures("recorded")
def test_detailed_weekly_history_keeps_withdrawals_and_other_histories() -> None:
    player = history({"player_ids": [NACUA], "stats": "all"})["players"][0]
    assert weeks(player)[6] == [
        (poll(0), {"points": 3.5, "stats": {"receptions": 7}}),
        (poll(2), None),
    ]
    assert times(player["season"]) == [(poll(0), 40), (poll(2), 36.5)]
    assert times(player["statuses"]) == [(poll(0), "QUESTIONABLE"), (poll(2), "OUT")]


@pytest.mark.usefixtures("recorded")
def test_history_needs_an_ordered_window_and_times_with_zones() -> None:
    refusal(
        {
            "player_ids": [GIBBS],
            "since": poll(2).isoformat(),
            "until": poll(0).isoformat(),
        }
    )
    refusal({"player_ids": [GIBBS], "since": "2026-10-02T10:12:10"})


@pytest.mark.usefixtures("history_path")
def test_a_window_inside_a_gap_cannot_establish_an_unchanged_projection() -> None:
    log = open_history()
    keep(log, 0, projected(GIBBS, '{"23":10}'))
    keep(log, 9, projected(GIBBS, '{"23":16}'))
    log.close()
    result = history(
        {
            "player_ids": [GIBBS],
            "weeks": [6],
            "stats": "all",
            "since": poll(3).isoformat(),
            "until": poll(5).isoformat(),
        }
    )
    assert len(result["gaps"]) == 1
    assert weeks(result["players"][0])[6] == [
        (poll(0), {"points": 0, "stats": {"carries": 10}})
    ]


@pytest.mark.usefixtures("history_path")
def test_oversized_stat_history_can_be_narrowed_without_losing_revisions() -> None:
    log = open_history()
    for n in range(100):
        keep(log, n, projected(GIBBS, json.dumps({str(i): n for i in range(24, 59)})))
    log.close()
    refusal({"player_ids": [GIBBS], "stats": "all"})
    result = history({"player_ids": [GIBBS], "stats": ["targets"]})
    assert len(weeks(result["players"][0])[6]) == 100
