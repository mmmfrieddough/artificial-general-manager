"""Roster-read failures that would pass for a fact about a team."""

import httpx
import pytest
from conftest import FakeClock, build_client
from espn_fantasy import read_lineup, read_roster, read_rosters
from espn_fantasy.rosters import parse_roster, parse_rosters
from espn_fantasy.transport import EspnUnavailableError

pytestmark = pytest.mark.anyio

SEASON = 2026


def entry_body(
    player_id: int,
    *,
    team_id: int,
    slot: int,
    position: int,
    injury_status: str | None = "ACTIVE",
) -> dict[str, object]:
    player: dict[str, object] = {
        "id": player_id,
        "fullName": f"Player {player_id}",
        "defaultPositionId": position,
        "eligibleSlots": [position, 20],
        "proTeamId": 12,
        "injured": False,
        "droppable": True,
        # The view takes no filter, so ESPN sends a stat set of its own
        # choosing on every roster entry.
        "stats": [
            {
                "statSourceId": 0,
                "statSplitTypeId": 0,
                "seasonId": 2026,
                "externalId": "2026",
                "appliedTotal": 41.2,
                "stats": {"53": 4.0},
            },
            {
                "statSourceId": 1,
                "statSplitTypeId": 1,
                "seasonId": 2026,
                "scoringPeriodId": 1,
                "externalId": "20261",
                "appliedTotal": 13.7,
                "stats": {"53": 1.0},
            },
        ],
    }
    if injury_status is not None:
        player["injuryStatus"] = injury_status
    return {
        "playerId": player_id,
        "lineupSlotId": slot,
        "status": "NORMAL",
        "injuryStatus": "NORMAL",
        "playerPoolEntry": {
            "id": player_id,
            "status": "ONTEAM",
            "onTeamId": team_id,
            "lineupLocked": False,
            "rosterLocked": False,
            "tradeLocked": False,
            "player": player,
        },
    }


def roster_body(team_id: int) -> dict[str, object]:
    return {
        "entries": [
            entry_body(4429795, team_id=team_id, slot=2, position=2),
            entry_body(3139477, team_id=team_id, slot=20, position=1),
            # A defence carries a negative id and no injury status at all.
            entry_body(
                -16033, team_id=team_id, slot=16, position=16, injury_status=None
            ),
        ]
    }


def test_each_slot_carries_the_player_assigned_to_it() -> None:
    roster = parse_roster({"id": 4, "roster": roster_body(4)}, season=SEASON)

    assert roster.team_id == 4
    assert [
        (entry.lineup_slot_id, entry.player.player_id) for entry in roster.entries
    ] == [
        (2, 4429795),
        (20, 3139477),
        (16, -16033),
    ]
    assert roster.entries[2].player.injury_status is None
    # Which surfaces ESPN sends here is its choice, so none is carried and
    # `Player.stats` keeps meaning the set a read asked for.
    assert all(entry.player.stats == () for entry in roster.entries)


def test_a_played_game_carries_the_week_s_points() -> None:
    # The result is keyed by the NFL game rather than the week, so a lookup by
    # a week id finds nothing and reports a played game as one still to come.
    body = roster_body(4)
    entries = body["entries"]
    assert isinstance(entries, list)
    entries[0]["playerPoolEntry"]["player"]["stats"].append(
        {
            "id": "01401872948",
            "statSourceId": 0,
            "statSplitTypeId": 1,
            "seasonId": 2026,
            "scoringPeriodId": 1,
            "externalId": "401872948",
            "appliedTotal": 35.3,
            "stats": {"53": 6.0},
        }
    )

    roster = parse_roster({"id": 4, "roster": body}, season=SEASON, scoring_period=1)

    played, waiting, _ = roster.entries
    assert played.result is not None
    assert played.result.points == 35.3
    assert waiting.result is None


def test_every_team_keeps_its_own_roster() -> None:
    rosters = parse_rosters(
        {
            "teams": [
                {"id": 1, "roster": roster_body(1)},
                {"id": 4, "roster": roster_body(4)},
            ]
        },
        season=SEASON,
    )

    assert [roster.team_id for roster in rosters] == [1, 4]
    assert [entry.player.on_team_id for entry in rosters[0].entries] == [1, 1, 1]


async def test_an_unhonoured_view_is_not_a_team_that_dropped_everybody() -> None:
    # A body carrying no view lists the teams without their rosters.
    baseline = {"teams": [{"id": 1, "abbrev": "PPT", "name": "Perfect Team"}]}
    http = build_client(
        lambda request: httpx.Response(200, json=baseline), clock=FakeClock()
    )
    try:
        with pytest.raises(EspnUnavailableError):
            await read_rosters(http, season=2026, league_id=9998887)
    finally:
        await http.aclose()


async def test_a_lineup_is_read_through_the_matchup_view() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": 4, "roster": roster_body(4)})

    http = build_client(handler, clock=FakeClock())
    try:
        lineup = await read_lineup(http, season=2026, league_id=9998887, team_id=4)
    finally:
        await http.aclose()

    (request,) = seen
    assert request.url.path.endswith("/leagues/9998887/teams/4")
    assert request.url.params.get("view") == "mMatchup"
    assert lineup.team_id == 4


async def test_a_lineup_the_matchup_view_leaves_out_is_read_whole() -> None:
    views: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        views.append(request.url.params.get("view"))
        if request.url.params.get("view") == "mMatchup":
            return httpx.Response(200, json={"id": 4})
        return httpx.Response(200, json={"id": 4, "roster": roster_body(4)})

    http = build_client(handler, clock=FakeClock())
    try:
        lineup = await read_lineup(http, season=2026, league_id=9998887, team_id=4)
    finally:
        await http.aclose()

    assert views == ["mMatchup", "mRoster"]
    assert lineup.team_id == 4


async def test_one_roster_is_asked_for_through_the_team_sub_resource() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": 4, "roster": roster_body(4)})

    http = build_client(handler, clock=FakeClock())
    try:
        roster = await read_roster(http, season=2026, league_id=9998887, team_id=4)
    finally:
        await http.aclose()

    (request,) = seen
    assert request.url.path.endswith("/leagues/9998887/teams/4")
    assert request.url.params.get("view") == "mRoster"
    assert roster.team_id == 4
