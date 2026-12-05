"""Projection history the agent would report as what happened: a change put
under the wrong player, week or moment, another league's points read as this
one's, another season's record read as this one's, a missing record read as a
broken one, and an answer the runtime would cut from the middle.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.transport import EspnHttpClient
from espn_fantasy_mcp import MAX_HISTORY_CHANGES, build_server
from fantasy_state import (
    PROJECTION_HISTORY_PATH_VARIABLE,
    REST_OF_SEASON,
    open_projection_history,
    read_credentials,
)
from fantasy_state import SEASON as SEASON_PROJECTION
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from synthetic import (
    DETROIT,
    KANSAS_CITY,
    SEASON,
    install,
    league_body,
    named_players_body,
)

GIBBS = 4429795
NACUA = 4426515
MAHOMES = 3139477
DETROIT_DEFENCE = -16008
NEVER_PROJECTED = 4036378
LOS_ANGELES = 14

PLAYERS = {
    GIBBS: ("Jahmyr Gibbs", 2, DETROIT),
    NACUA: ("Puka Nacua", 3, LOS_ANGELES),
    MAHOMES: ("Patrick Mahomes", 1, KANSAS_CITY),
    DETROIT_DEFENCE: ("Lions D/ST", 16, DETROIT),
}

HALF_PPR = [
    {"statId": 3, "points": 0.04, "isReverseItem": False, "pointsOverrides": {}},
    {"statId": 24, "points": 0.1, "isReverseItem": False, "pointsOverrides": {}},
    {"statId": 42, "points": 0.1, "isReverseItem": False, "pointsOverrides": {}},
    {"statId": 53, "points": 0.5, "isReverseItem": False, "pointsOverrides": {}},
    # A defence's sack is worth more than anyone else's.
    {"statId": 99, "points": 0.5, "isReverseItem": False, "pointsOverrides": {"16": 1}},
]
"""The league's scoring, which differs from the PPR template's points the
recorder keeps beside each stat line."""

FIRST_POLL = datetime(2026, 10, 3, 16, 15, 7, tzinfo=UTC)


def poll(n: int) -> datetime:
    return FIRST_POLL + timedelta(minutes=5 * n)


def at(n: int) -> float:
    """The `n`th poll's time as the recorder stamps it, a fraction of a second
    past the whole second it is reported at."""
    return poll(n).timestamp() + 0.4


@pytest.fixture
def history_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    install(tmp_path, monkeypatch)
    path = tmp_path / "projection-history.sqlite3"
    monkeypatch.setenv(PROJECTION_HISTORY_PATH_VARIABLE, str(path))
    return path


@pytest.fixture
def recorded(history_path: Path) -> None:
    log = open_projection_history()
    # Last season's, earlier than anything this season, which neither the
    # players nor the coverage may take in.
    log.record(
        season=SEASON - 1,
        scoring_period=6,
        lines={GIBBS: (DETROIT, 9.0, '{"24":40}')},
        at=at(-100_000),
    )
    log.record(
        season=SEASON,
        scoring_period=6,
        lines={
            MAHOMES: (KANSAS_CITY, 21.0, '{"3":260}'),
            GIBBS: (DETROIT, 18.5, '{"24":80}'),
            NACUA: (LOS_ANGELES, 15.25, '{"53":7}'),
        },
        at=at(0),
    )
    log.record(
        season=SEASON,
        scoring_period=7,
        lines={GIBBS: (DETROIT, 17.0, '{"24":75}')},
        at=at(0),
    )
    log.record(
        season=SEASON,
        scoring_period=SEASON_PROJECTION,
        lines={
            GIBBS: (DETROIT, 210.0, '{"24":900}'),
            NACUA: (LOS_ANGELES, 190.5, '{"53":80}'),
        },
        at=at(0),
    )
    log.record(
        season=SEASON,
        scoring_period=REST_OF_SEASON,
        lines={GIBBS: (DETROIT, 230.0, '{"24":980}')},
        at=at(0),
    )
    log.record_statuses(
        season=SEASON, statuses={GIBBS: "ACTIVE", NACUA: "QUESTIONABLE"}, at=at(0)
    )
    log.record(
        season=SEASON,
        scoring_period=6,
        lines={
            GIBBS: (DETROIT, 19.1, '{"24":84}'),
            NACUA: (LOS_ANGELES, 15.25, '{"53":7}'),
        },
        at=at(1),
    )
    log.record(
        season=SEASON,
        scoring_period=6,
        lines={GIBBS: (DETROIT, 19.1, '{"24":84}'), NACUA: (LOS_ANGELES, None, None)},
        at=at(2),
    )
    log.record(
        season=SEASON,
        scoring_period=SEASON_PROJECTION,
        lines={
            GIBBS: (DETROIT, 210.0, '{"24":900}'),
            NACUA: (LOS_ANGELES, 175.25, '{"53":73}'),
        },
        at=at(2),
    )
    log.record_statuses(
        season=SEASON, statuses={GIBBS: "ACTIVE", NACUA: "OUT"}, at=at(2)
    )
    log.close()


def league(request: httpx.Request) -> httpx.Response:
    """The league's scoring and the players' positions, and nothing else: the
    history itself is the installation's own."""
    view = request.url.params["view"]
    if view == "mSettings":
        return httpx.Response(
            200,
            json=league_body(
                scoring_period=13,
                lineup_slot_counts={"0": 1, "2": 2, "4": 2, "16": 1, "20": 6},
                scoring_items=HALF_PPR,
            ),
        )
    if view == "kona_player_info":
        return httpx.Response(200, json=named_players_body(PLAYERS))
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
    log = open_projection_history()
    log.record(
        season=SEASON,
        scoring_period=8,
        lines={
            NACUA: (LOS_ANGELES, 17.0, '{"42":70,"53":10}'),
            DETROIT_DEFENCE: (DETROIT, 1.5, '{"99":3}'),
        },
        at=at(0),
    )
    log.close()

    nacua, defence = history({"player_ids": [NACUA, DETROIT_DEFENCE]})["players"]

    assert weeks(nacua) == {8: [(poll(0), 12.0)]}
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
    log = open_projection_history()
    for n in range(MAX_HISTORY_CHANGES // len(players) + 1):
        log.record(
            season=SEASON,
            scoring_period=8,
            lines={
                player: (DETROIT, n + player / 10, f'{{"24":{10 * n + player}}}')
                for player in players
            },
            at=at(n),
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
    log = open_projection_history()
    for n, (points, stats) in enumerate(
        [
            (14.8312, '{"42":148.312}'),
            (14.8349, '{"42":148.349}'),
            (14.8351, '{"42":148.351}'),
            (14.8351, '{"42":148.351,"58":9}'),
            (None, None),
            (15.0, '{"42":150}'),
        ]
    ):
        log.record(
            season=SEASON,
            scoring_period=8,
            lines={GIBBS: (DETROIT, points, stats)},
            at=at(n),
        )
    log.close()

    (gibbs,) = history({"player_ids": [GIBBS]})["players"]

    assert weeks(gibbs) == {
        8: [(poll(0), 14.83), (poll(2), 14.84), (poll(4), None), (poll(5), 15.0)]
    }


@pytest.mark.usefixtures("history_path")
def test_a_stretch_without_polls_is_listed_so_a_change_after_it_is_not_overdated() -> (
    None
):
    log = open_projection_history()
    for n in (0, 1, 2, 9, 10):
        log.record(
            season=SEASON,
            scoring_period=8,
            lines={GIBBS: (DETROIT, 10.0 + n, f'{{"24":{100 + 10 * n}}}')},
            at=at(n),
        )
    log.close()

    read = history({"player_ids": [GIBBS]})

    assert [
        (datetime.fromisoformat(gap["start"]), datetime.fromisoformat(gap["end"]))
        for gap in read["gaps"]
    ] == [(poll(2), poll(9))]


@pytest.mark.usefixtures("history_path")
def test_a_stretch_no_entry_follows_is_left_out() -> None:
    log = open_projection_history()
    for n in (0, 1, 2, 9):
        log.record(
            season=SEASON,
            scoring_period=8,
            lines={GIBBS: (DETROIT, 10.0, '{"24":100}')},
            at=at(n),
        )
    log.close()

    assert history({"player_ids": [GIBBS]})["gaps"] == []
