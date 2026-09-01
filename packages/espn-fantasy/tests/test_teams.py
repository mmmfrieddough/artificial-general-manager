"""Team-read failures that would pass for a fact about the league."""

import httpx
import pytest
from conftest import SWID, FakeClock, build_client
from espn_fantasy import read_teams
from espn_fantasy.teams import parse_teams
from espn_fantasy.transport import EspnUnavailableError

pytestmark = pytest.mark.anyio


def team_body(team_id: int, *, seed: int, waiver_rank: int = 1) -> dict[str, object]:
    return {
        "id": team_id,
        "abbrev": "JST",
        "name": "John's Supreme Team",
        "owners": [SWID],
        "playoffSeed": seed,
        "waiverRank": waiver_rank,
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


def test_a_team_nobody_has_claimed_still_parses() -> None:
    # ESPN omits the key entirely rather than sending an empty list, and a
    # league with one unclaimed slot is otherwise readable, so raising here
    # loses every other team in it.
    unclaimed = team_body(2, seed=2)
    del unclaimed["owners"]

    claimed, empty = parse_teams({"teams": [team_body(4, seed=1), unclaimed]})

    assert claimed.owner_ids == (SWID,)
    assert empty.owner_ids == ()


def test_a_record_keeps_points_scored_apart_from_points_allowed() -> None:
    (team,) = parse_teams({"teams": [team_body(4, seed=1)]})

    assert team.record.points_for == 418.6
    assert team.record.points_against == 377.2
    assert team.playoff_seed == 1
    assert team.owner_ids == (SWID,)


async def test_an_unhonoured_view_is_not_a_league_without_records() -> None:
    # A body carrying no view lists the teams without the fields `mTeam` adds.
    baseline = {"teams": [{"id": 1, "abbrev": "PPT", "name": "Perfect Team"}]}
    http = build_client(
        lambda request: httpx.Response(200, json=baseline), clock=FakeClock()
    )
    try:
        with pytest.raises(EspnUnavailableError):
            await read_teams(http, season=2026, league_id=9998887)
    finally:
        await http.aclose()
