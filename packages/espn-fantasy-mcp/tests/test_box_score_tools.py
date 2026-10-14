"""Box score facts a lineup review would rest on: a player's figures read
against another week or another player, a seat left empty that vanishes, a
benched player's points counted, and a week nobody played reported as a
scoreless one.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import build_server
from fantasy_state import read_credentials
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from synthetic import (
    BEFORE_KICKOFF,
    DETROIT,
    KANSAS_CITY,
    NFL_BODY,
    SEASON,
    TEAM_ID,
    install,
    league_body,
)

type MockHandler = Callable[[httpx.Request], httpx.Response]

CURRENT_WEEK = 5
PAST_WEEK = 3
OPPONENT = 7
BYSTANDER = 1
OTHER_BYSTANDER = 2

QUARTERBACK = 1
RUNNING_BACK = 2
RECEIVER = 3
DEFENCE = 16

LEAGUE_BODY = league_body(
    scoring_period=CURRENT_WEEK,
    current_matchup=CURRENT_WEEK,
    first_period=1,
    final_period=17,
    lineup_slot_counts={"0": 1, "2": 2, "4": 2, "23": 1, "16": 1, "20": 6, "21": 1},
)


def line(
    week: int, total: float, *, actual: bool, played: bool = True
) -> dict[str, Any]:
    """A weekly stat line. One a player did not play arrives as a zero with an
    empty component map."""
    return {
        "id": "01401772911" if actual else f"11{SEASON}{week}",
        "statSourceId": 0 if actual else 1,
        "statSplitTypeId": 1,
        "seasonId": SEASON,
        "scoringPeriodId": week,
        "externalId": "401772911" if actual else f"{SEASON}{week}",
        "appliedTotal": total if played else 0.0,
        "stats": {"53": 1.0} if played else {},
    }


def placed(
    player_id: int,
    name: str,
    slot: int,
    *lines: dict[str, Any],
    position: int = RUNNING_BACK,
    pro_team: int = KANSAS_CITY,
) -> dict[str, Any]:
    return {
        "lineupSlotId": slot,
        "playerId": player_id,
        "playerPoolEntry": {
            "id": player_id,
            "player": {
                "id": player_id,
                "fullName": name,
                "defaultPositionId": position,
                "eligibleSlots": [2, 23, 20],
                "proTeamId": pro_team,
                "stats": list(lines),
            },
        },
    }


def side(
    team_id: int,
    entries: list[dict[str, Any]],
    *,
    week: int,
    points: float | None,
    projected: float,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "teamId": team_id,
        "totalPoints": 0.0,
        "totalProjectedPoints": projected,
        "rosterForCurrentScoringPeriod": {"entries": entries},
    }
    if points is not None:
        body["pointsByScoringPeriod"] = {str(week): points}
    return body


def your_past_lineup() -> list[dict[str, Any]]:
    # Bench and IR come first and starters out of slot order, as ESPN may
    # send them, and the second RB seat is empty.
    week = PAST_WEEK
    return [
        placed(
            30,
            "Benched Back",
            20,
            line(week, 9.5, actual=False),
            line(week, 24.0, actual=True),
        ),
        placed(31, "Hurt Receiver", 21, position=RECEIVER),
        placed(
            32,
            "Flex Receiver",
            23,
            line(week, 11.25, actual=False),
            line(week, 4.0, actual=True),
            position=RECEIVER,
        ),
        placed(
            33,
            "Started Back",
            2,
            line(week, 15.5, actual=False),
            line(week, 0.0, actual=True),
        ),
        placed(
            34,
            "Passer",
            0,
            line(week, 20.0, actual=False),
            line(week, 25.5, actual=True),
            position=QUARTERBACK,
            pro_team=DETROIT,
        ),
        placed(
            35,
            "First Receiver",
            4,
            line(week, 12.0, actual=False),
            line(week, 8.5, actual=True),
            position=RECEIVER,
        ),
        placed(
            36,
            "Inactive Receiver",
            4,
            line(week, 0.0, actual=False, played=False),
            line(week, 0.0, actual=True, played=False),
            position=RECEIVER,
        ),
        placed(
            -16008,
            "Lions D/ST",
            16,
            line(week, 6.0, actual=False),
            line(week, -1.0, actual=True),
            position=DEFENCE,
            pro_team=DETROIT,
        ),
    ]


def your_current_lineup() -> list[dict[str, Any]]:
    # One player's game has been played; the rest have not kicked off.
    week = CURRENT_WEEK
    return [
        placed(
            34,
            "Passer",
            0,
            line(week, 21.0, actual=False),
            line(week, 12.4, actual=True),
            position=QUARTERBACK,
            pro_team=DETROIT,
        ),
        placed(33, "Started Back", 2, line(week, 14.0, actual=False)),
    ]


def opponent_lineup(week: int) -> list[dict[str, Any]]:
    return [placed(40, "Their Back", 2, line(week, 13.0, actual=False))]


def box_body(week: int) -> dict[str, Any]:
    past = week < CURRENT_WEEK
    yours = your_past_lineup() if past else your_current_lineup()
    return {
        "settings": {
            "scheduleSettings": {
                "matchupPeriods": {str(period): [period] for period in range(1, 18)}
            }
        },
        "teams": [
            {"id": team, "name": f"Team {team}"}
            for team in (BYSTANDER, OTHER_BYSTANDER, TEAM_ID, OPPONENT)
        ],
        "schedule": [
            # A matchup of another period, which ESPN sends without lineups.
            {
                "id": 1,
                "matchupPeriodId": 1,
                "home": {"teamId": TEAM_ID, "totalPoints": 101.0},
                "away": {"teamId": OPPONENT, "totalPoints": 99.0},
            },
            {
                "id": 10 + week,
                "matchupPeriodId": week,
                "home": side(
                    OPPONENT,
                    opponent_lineup(week),
                    week=week,
                    points=88.0 if past else 0.0,
                    projected=13.0,
                ),
                "away": side(
                    TEAM_ID,
                    yours,
                    week=week,
                    points=63.0 if past else 12.4,
                    projected=64.75 if past else 35.0,
                ),
            },
            {
                "id": 20 + week,
                "matchupPeriodId": week,
                "home": side(
                    BYSTANDER,
                    [placed(50, "Bystander Back", 2, line(week, 10.0, actual=False))],
                    week=week,
                    points=None,
                    projected=10.0,
                ),
                "away": side(
                    OTHER_BYSTANDER, [], week=week, points=None, projected=0.0
                ),
            },
        ],
    }


def answer(request: httpx.Request) -> httpx.Response:
    views = request.url.params.get_list("view")
    if views == ["mSettings"]:
        return httpx.Response(200, json=LEAGUE_BODY)
    if views == ["proTeamSchedules_wl"]:
        return httpx.Response(200, json=NFL_BODY)
    if views == ["mBoxscore", "mMatchupScore"]:
        return httpx.Response(
            200, json=box_body(int(request.url.params["scoringPeriodId"]))
        )
    return httpx.Response(404)


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def server(asked: list[httpx.Request]) -> Any:
    def record(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return answer(request)

    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1),
            transport=httpx.MockTransport(record),
            telemetry=lambda record: None,
        )

    return build_server(connect, clock=lambda: BEFORE_KICKOFF)


def box_score(**arguments: Any) -> Any:
    result = anyio.run(server([]).call_tool, "espn_get_box_score", arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def yours(report: dict[str, Any]) -> dict[str, Any]:
    (team,) = [
        team
        for team in (report["home"], report["away"])
        if team is not None and team["is_yours"]
    ]
    assert isinstance(team, dict)
    return team


def row(team: dict[str, Any], name: str) -> dict[str, Any]:
    (found,) = [row for row in team["lineup"] if row["name"] == name]
    assert isinstance(found, dict)
    return found


@pytest.mark.usefixtures("configured")
def test_a_past_week_carries_each_player_projection_beside_what_he_scored() -> None:
    report = box_score(week=PAST_WEEK)

    assert (report["week"], report["matchup_period"]) == (PAST_WEEK, PAST_WEEK)
    team = yours(report)
    assert (team["team_id"], team["team_name"]) == (TEAM_ID, f"Team {TEAM_ID}")
    assert (team["points"], team["projected_points"]) == (63.0, 64.75)
    assert row(team, "Passer") == {
        "slot": "QB",
        "player_id": 34,
        "name": "Passer",
        "position": "QB",
        "pro_team": "DET",
        "projected_points": 20.0,
        "freshness": "settled",
        "points": 25.5,
    }
    # The bench player's figures are his own, not added to the side's.
    assert row(team, "Benched Back")["points"] == 24.0
    # A real zero stays a zero; a week he did not play is unknown.
    assert row(team, "Started Back")["points"] == 0.0
    inactive = row(team, "Inactive Receiver")
    assert (inactive["projected_points"], inactive["points"]) == (None, None)
    assert row(team, "Lions D/ST")["points"] == -1.0


@pytest.mark.usefixtures("configured")
def test_starters_come_in_slot_order_before_the_bench_and_reserve() -> None:
    team = yours(box_score(week=PAST_WEEK))

    assert [row["slot"] for row in team["lineup"]] == [
        "QB",
        "RB",
        "RB",
        "WR",
        "WR",
        "D/ST",
        "FLEX",
        "Bench",
        "IR",
    ]


@pytest.mark.usefixtures("configured")
def test_an_empty_starting_slot_is_a_row_with_no_player() -> None:
    # ESPN sends nothing for a seat nobody filled, so without this row the
    # lineup reads as complete.
    team = yours(box_score(week=PAST_WEEK))

    backs = [row for row in team["lineup"] if row["slot"] == "RB"]
    assert [row["name"] for row in backs] == ["Started Back", None]
    assert backs[1] == {
        "slot": "RB",
        "player_id": None,
        "name": None,
        "position": None,
        "pro_team": None,
        "projected_points": None,
        "freshness": None,
        "points": None,
    }


@pytest.mark.usefixtures("configured")
def test_the_week_being_played_shows_points_so_far() -> None:
    report = box_score()

    assert report["week"] == CURRENT_WEEK
    team = yours(report)
    assert team["points"] == 12.4
    assert row(team, "Passer")["points"] == 12.4
    # Not yet kicked off: unknown, not scoreless.
    waiting = row(team, "Started Back")
    assert (waiting["projected_points"], waiting["points"]) == (14.0, None)


@pytest.mark.usefixtures("configured")
def test_another_team_names_its_own_matchup() -> None:
    report = box_score(week=PAST_WEEK, team_id=OTHER_BYSTANDER)

    assert (report["home"]["team_id"], report["away"]["team_id"]) == (
        BYSTANDER,
        OTHER_BYSTANDER,
    )
    assert not report["home"]["is_yours"] and not report["away"]["is_yours"]
    # A week nobody has scored yet is unknown on the side too.
    assert report["home"]["points"] is None


@pytest.mark.usefixtures("configured")
def test_a_week_outside_the_season_is_refused_before_espn_is_asked() -> None:
    asked: list[httpx.Request] = []

    with pytest.raises(ToolError) as refused:
        anyio.run(server(asked).call_tool, "espn_get_box_score", {"week": 18})

    assert "1 to 17" in str(refused.value)
    assert not [
        request
        for request in asked
        if "mBoxscore" in request.url.params.get_list("view")
    ]


@pytest.mark.usefixtures("configured")
def test_every_row_with_a_player_names_him() -> None:
    report = box_score(week=PAST_WEEK)

    rows = [row for team in (report["home"], report["away"]) for row in team["lineup"]]
    assert all(
        row["name"] and row["position"] and row["pro_team"]
        for row in rows
        if row["player_id"] is not None
    )
