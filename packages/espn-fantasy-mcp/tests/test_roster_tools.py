"""What the roster and standings tools could mislabel on the way to the agent."""

import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import build_server
from fantasy_state import read_credentials
from mcp.types import CallToolResult
from synthetic import (
    BEFORE_KICKOFF,
    GAME_WEEK,
    KANSAS_CITY,
    KICKOFF,
    LEAGUE_ID,
    MEMBERS,
    NFL_BODY,
    SEASON,
    SWID,
    TEAM_ID,
    install,
    league_body,
)

type MockHandler = Callable[[httpx.Request], httpx.Response]

SEEDS = {1: 1, TEAM_ID: 3, 7: 2}
PROJECTED_PERIOD = GAME_WEEK
UNNAMED_PRO_TEAM = 99

# The slots this league starts are what `eligible` is cut to.
LEAGUE_BODY = league_body(
    scoring_period=PROJECTED_PERIOD,
    lineup_slot_counts={"0": 1, "2": 2, "16": 1, "20": 7},
)


def team_body(team_id: int) -> dict[str, Any]:
    return {
        "id": team_id,
        "abbrev": "JST",
        "name": f"Team {team_id}",
        "owners": [SWID],
        "playoffSeed": SEEDS[team_id],
        "waiverRank": SEEDS[team_id],
        "transactionCounter": {"acquisitionBudgetSpent": 0},
        "record": {
            "overall": {
                "wins": 3,
                "losses": 1,
                "ties": 0,
                "pointsFor": 418.6,
                "pointsAgainst": 377.2,
            }
        },
    }


def stat(*, components: dict[str, float], split: int, total: float) -> dict[str, Any]:
    """One projection record, keyed by the id ESPN builds from its surface."""
    external = f"{SEASON}{PROJECTED_PERIOD}" if split else f"{SEASON}"
    return {
        "id": f"1{split}{external}",
        "statSourceId": 1,
        "statSplitTypeId": split,
        "seasonId": SEASON,
        "scoringPeriodId": PROJECTED_PERIOD,
        "externalId": f"{SEASON}{PROJECTED_PERIOD}",
        "appliedTotal": total,
        "stats": components,
    }


def pool_entry(
    player_id: int,
    *,
    pro_team_id: int,
    eligible_slots: list[int],
    stats: list[dict[str, Any]],
    trade_locked: bool = False,
) -> dict[str, Any]:
    return {
        "id": player_id,
        "status": "ONTEAM",
        "onTeamId": player_id // 100,
        "lineupLocked": False,
        "rosterLocked": False,
        "tradeLocked": trade_locked,
        "player": {
            "id": player_id,
            "fullName": f"Player {player_id}",
            "defaultPositionId": 2,
            "eligibleSlots": eligible_slots,
            "proTeamId": pro_team_id,
            "injured": False,
            "injuryStatus": "QUESTIONABLE",
            "stats": stats,
        },
    }


def roster_body(team_id: int) -> dict[str, Any]:
    """One bench player and one starter, listed bench first as ESPN may."""
    return {
        "entries": [
            {
                "playerId": team_id * 100 + 1,
                "lineupSlotId": 20,
                "status": "NORMAL",
                "injuryStatus": "NORMAL",
                "playerPoolEntry": pool_entry(
                    team_id * 100 + 1,
                    pro_team_id=UNNAMED_PRO_TEAM,
                    eligible_slots=[0, 20],
                    # A figure ESPN holds nothing for still carries a total.
                    stats=[stat(components={}, split=1, total=0.0)],
                ),
            },
            {
                "playerId": team_id * 100,
                "lineupSlotId": 2,
                "status": "NORMAL",
                "injuryStatus": "NORMAL",
                "playerPoolEntry": pool_entry(
                    team_id * 100,
                    pro_team_id=KANSAS_CITY,
                    eligible_slots=[2, 3, 20],
                    stats=[
                        stat(components={"24": 1.0}, split=1, total=12.5),
                        stat(components={"24": 9.0}, split=0, total=210.0),
                    ],
                    trade_locked=True,
                ),
            },
        ]
    }


INJURED = TEAM_ID * 100 + 1
"""The bench player, whom ESPN projects nothing this week and from week 6 on."""


def week_projection(period: int, total: float) -> dict[str, Any]:
    return {
        "id": f"11{SEASON}{period}",
        "statSourceId": 1,
        "statSplitTypeId": 1,
        "seasonId": SEASON,
        "scoringPeriodId": period,
        "externalId": f"{SEASON}{period}",
        "appliedTotal": total,
        "stats": {"24": 1.0},
    }


POOL_BODY = {
    "players": [
        pool_entry(
            INJURED,
            pro_team_id=KANSAS_CITY,
            eligible_slots=[0, 20],
            stats=[week_projection(period, 12.0) for period in range(6, 11)],
        )
    ]
}


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def answer(request: httpx.Request) -> httpx.Response:
    view = request.url.params.get("view")
    if view == "proTeamSchedules_wl":
        return httpx.Response(200, json=NFL_BODY)
    if view == "mSettings":
        return httpx.Response(200, json=LEAGUE_BODY)
    if view == "kona_player_info":
        return httpx.Response(200, json=POOL_BODY)
    if view == "mRoster":
        own = re.search(r"/teams/(\d+)$", request.url.path)
        if own is None:
            return httpx.Response(
                200,
                json={
                    "teams": [
                        {"id": team_id, "roster": roster_body(team_id)}
                        for team_id in SEEDS
                    ]
                },
            )
        team_id = int(own.group(1))
        return httpx.Response(200, json={"id": team_id, "roster": roster_body(team_id)})
    return httpx.Response(
        200,
        json={"teams": [team_body(team_id) for team_id in SEEDS], "members": MEMBERS},
    )


def recording(seen: list[httpx.Request]) -> MockHandler:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return answer(request)

    return handler


def structured(handler: MockHandler, tool: str, **arguments: Any) -> Any:
    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            # Room for a read per week still to come without waiting on the budget.
            policy=TransportPolicy(max_attempts=1, burst_requests=40),
            transport=httpx.MockTransport(handler),
            telemetry=lambda record: None,
        )

    server = build_server(connect, clock=lambda: BEFORE_KICKOFF)
    result = anyio.run(server.call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.mark.usefixtures("configured")
def test_the_owner_s_team_is_the_one_the_profile_names() -> None:
    # Every team in the read carries the same owner and the same abbreviation,
    # so marking by anything but the profile's id lands on a team the owner
    # does not manage and reports it as theirs.
    standings = structured(answer, "espn_get_standings")["result"]

    assert [team["team_id"] for team in standings if team["is_yours"]] == [TEAM_ID]
    assert {tuple(team["owners"]) for team in standings} == {("Sam Owner",)}


@pytest.mark.usefixtures("configured")
def test_the_standings_are_ordered_by_seed_rather_than_by_espn_s_listing() -> None:
    # ESPN lists the teams in its own order, and every record here is
    # identical, so an unsorted table reads as a ranking and is not one. The
    # seeds are chosen so that no other key, and neither listing direction,
    # produces this answer.
    # A tuple return reaches the model wrapped under `result`.
    standings = structured(answer, "espn_get_standings")["result"]

    assert [team["team_id"] for team in standings] == [1, 7, 4]


@pytest.mark.usefixtures("configured")
def test_one_roster_is_this_team_s_and_is_read_through_its_own_sub_resource() -> None:
    seen: list[httpx.Request] = []

    roster = structured(recording(seen), "espn_get_roster")

    own = f"/apis/v3/games/ffl/seasons/{SEASON}/segments/0/leagues/{LEAGUE_ID}"
    assert [request.url.path for request in seen if "/teams/" in request.url.path] == [
        f"{own}/teams/{TEAM_ID}"
    ]
    assert roster["team_id"] == TEAM_ID
    assert roster["is_yours"]


@pytest.mark.usefixtures("configured")
def test_another_team_s_roster_is_read_by_the_id_on_its_standings_row() -> None:
    roster = structured(answer, "espn_get_roster", team_id=7)

    assert roster["team_id"] == 7
    assert not roster["is_yours"]


@pytest.mark.usefixtures("configured")
def test_a_roster_is_named_rather_than_numbered_and_starters_come_first() -> None:
    # Every id here has a name ESPN publishes somewhere else, and a lineup slot
    # read as a number is what an illegal recommendation is built from.
    roster = structured(answer, "espn_get_roster")

    starter, benched = roster["players"]
    assert roster["team_name"] == f"Team {TEAM_ID}"
    assert (starter["slot"], starter["position"], starter["pro_team"]) == (
        "RB",
        "RB",
        "KC",
    )
    assert benched["slot"] == "Bench"
    # Slot 3 is a slot this league does not field and 20 does not start, so
    # neither is somewhere this player may be started.
    assert starter["eligible"] == ["RB"]
    assert starter["locks"] == ["trade"]
    assert starter["injury"] == "QUESTIONABLE"
    # An id ESPN defines and the library has not decoded stays legible as one.
    assert benched["pro_team"] == f"NFL team {UNNAMED_PRO_TEAM}"


@pytest.mark.usefixtures("configured")
def test_a_bye_week_arrives_beside_the_player_whose_nfl_team_takes_it() -> None:
    # Reading a bye off anything but the player's own NFL team starts a player
    # in a week he does not play, and the lineup still adds up.
    roster = structured(answer, "espn_get_roster")

    starter, benched = roster["players"]
    assert starter["bye_week"] == 6
    # An NFL team ESPN did not list here has no bye to report, which is not a
    # player who plays every week.
    assert benched["bye_week"] is None


@pytest.mark.usefixtures("configured")
def test_the_week_s_game_is_read_off_the_side_the_player_actually_plays() -> None:
    # ESPN lists one game under both clubs, so an opponent taken off a fixed
    # side names the player's own team as the one he faces and the lineup
    # still adds up.
    roster = structured(answer, "espn_get_roster")

    starter, benched = roster["players"]
    game = starter["game"]
    assert (game["kind"], game["opponent"], game["is_home"]) == (
        "scheduled",
        "DET",
        False,
    )
    assert datetime.fromisoformat(game["kickoff"]) == KICKOFF
    # An NFL team ESPN lists no game and no bye for is a week nobody published,
    # which is not a week the player has off.
    assert benched["game"] == {
        "kind": "not_published",
        "opponent": None,
        "is_home": None,
        "kickoff": None,
    }


@pytest.mark.usefixtures("configured")
def test_a_projection_espn_published_nothing_for_is_unknown_rather_than_zero() -> None:
    # ESPN sends a total of zero for a figure it holds no data for, so reading
    # the number alone benches a player over a projection that does not exist.
    roster = structured(answer, "espn_get_roster")

    starter, benched = roster["players"]
    assert roster["scoring_period"] == PROJECTED_PERIOD
    assert starter["projected_points"] == 12.5
    assert benched["projected_points"] is None


@pytest.mark.usefixtures("configured")
def test_a_player_with_no_projection_this_week_still_shows_his_later_weeks() -> None:
    # Read off this week alone, a player ruled out of it looks like one ESPN
    # projects nothing for at all.
    roster = structured(answer, "espn_get_roster")

    _, benched = roster["players"]
    assert benched["player_id"] == INJURED
    assert benched["projected_points"] is None
    # Weeks 6 to 10, bar Kansas City's bye in week 6.
    assert (
        benched["rest_of_season"]["games"],
        benched["rest_of_season"]["per_game"],
    ) == (4, 12.0)
    assert benched["rest_of_season_freshness"] == "settled"


@pytest.mark.usefixtures("configured")
def test_a_roster_is_answered_when_the_weeks_ahead_cannot_be_read() -> None:
    # The roster is what a lineup is set from, and it never needed the weeks
    # ahead to answer before they were added to it.
    def pool_down(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("view") == "kona_player_info":
            return httpx.Response(503)
        return answer(request)

    roster = structured(pool_down, "espn_get_roster")

    starter, benched = roster["players"]
    assert starter["projected_points"] == 12.5
    assert (benched["rest_of_season"], benched["rest_of_season_freshness"]) == (
        None,
        None,
    )


@pytest.mark.usefixtures("configured")
def test_every_roster_arrives_under_the_team_it_belongs_to() -> None:
    seen: list[httpx.Request] = []

    rosters = structured(recording(seen), "espn_get_all_rosters")["result"]

    # One read for every roster: the league document, not a sub-resource call
    # per team.
    assert not [request for request in seen if "/teams/" in request.url.path]
    assert [
        (roster["team_id"], roster["players"][0]["player_id"]) for roster in rosters
    ] == [(team_id, team_id * 100) for team_id in SEEDS]
