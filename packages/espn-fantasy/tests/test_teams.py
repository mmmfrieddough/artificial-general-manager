"""Team-read failures that would pass for a fact about the league."""

import httpx
import pytest
from conftest import SWID, FakeClock, build_client
from espn_fantasy import PlayoffSimulation, WinLoss, read_teams, recorded_teams
from espn_fantasy.teams import parse_teams
from espn_fantasy.transport import EspnUnavailableError

pytestmark = pytest.mark.anyio

OTHER_SWID = "{11111111-2222-3333-4444-555555555555}"
NAMELESS_SWID = "{66666666-7777-8888-9999-000000000000}"

MEMBERS = [
    {
        "id": SWID,
        "displayName": "ESPNFAN0000000001",
        "firstName": "John",
        "lastName": "Smith",
    },
    {
        "id": OTHER_SWID,
        "displayName": "espn00000001",
        "firstName": "Pat",
        "lastName": "*",
    },
    {"id": NAMELESS_SWID, "displayName": "ESPNFAN0000000002"},
]


def team_body(
    team_id: int, *, seed: int, owners: list[str] | None = None
) -> dict[str, object]:
    return {
        "id": team_id,
        "abbrev": "JST",
        "name": "John's Supreme Team",
        "owners": [SWID] if owners is None else owners,
        "playoffSeed": seed,
        "divisionId": 0,
        "waiverRank": seed,
        "isTransactionLocked": False,
        "transactionCounter": {"acquisitionBudgetSpent": 0},
        "record": {
            "division": {"wins": 0, "losses": 0, "ties": 0},
            "overall": {
                "wins": 3,
                "losses": 1,
                "ties": 0,
                "pointsFor": 418.6,
                "pointsAgainst": 377.2,
                "gamesBack": 0.0,
                "streakType": "WIN",
                "streakLength": 1,
            },
        },
    }


def test_a_team_nobody_has_claimed_still_parses() -> None:
    # ESPN omits the key entirely rather than sending an empty list, and a
    # league with one unclaimed slot is otherwise readable, so raising here
    # loses every other team in it.
    unclaimed = team_body(2, seed=2)
    del unclaimed["owners"]

    claimed, empty = parse_teams(
        {"teams": [team_body(4, seed=1), unclaimed], "members": MEMBERS}
    )

    assert claimed.owner_ids == (SWID,)
    assert claimed.owners == ("John Smith",)
    assert empty.owner_ids == ()
    assert empty.owners == ()


def test_owner_names_are_what_espn_holds_rather_than_what_it_generates() -> None:
    # A name is passed through as typed: the placeholder surname is ESPN's and
    # not ours to fix into something the member never entered. The padding on
    # the team name is ESPN's too, and that one is stripped.
    shared = team_body(4, seed=1, owners=[SWID, OTHER_SWID, NAMELESS_SWID])
    shared["name"] = "    Synthetic Squad"

    (team,) = parse_teams({"teams": [shared], "members": MEMBERS})

    # The third owner is a member ESPN names nothing for, and its generated
    # handle identifies nobody, so it is left out rather than standing in.
    assert team.owners == ("John Smith", "Pat *")
    assert team.name == "Synthetic Squad"


def test_a_record_keeps_points_scored_apart_from_points_allowed() -> None:
    (team,) = parse_teams({"teams": [team_body(4, seed=1)], "members": MEMBERS})

    assert team.record.points_for == 418.6
    assert team.record.points_against == 377.2
    assert team.playoff_seed == 1
    assert team.waiver_rank == 1
    assert team.owner_ids == (SWID,)


def test_a_record_carries_games_back_and_the_streak_as_espn_counts_them() -> None:
    body = team_body(4, seed=3)
    record = body["record"]
    assert isinstance(record, dict)
    record["overall"] |= {"gamesBack": 2.5, "streakType": "LOSS", "streakLength": 3}

    (team,) = parse_teams({"teams": [body], "members": MEMBERS})

    assert team.record.games_back == 2.5
    assert (team.record.streak_type, team.record.streak_length) == ("LOSS", 3)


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


async def test_the_read_asks_for_espn_s_playoff_outlook_beside_the_teams() -> None:
    seen: list[list[str]] = []
    body = team_body(4, seed=1)
    body["currentSimulationResults"] = {
        "modeRecord": {"wins": 6, "losses": 8, "ties": 0, "pointsFor": 0.0},
        "playoffClinchType": "ELIMINATED",
        "playoffPct": 0.0,
    }

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.params.get_list("view"))
        return httpx.Response(200, json={"teams": [body], "members": MEMBERS})

    http = build_client(answer, clock=FakeClock())
    try:
        (team,) = await read_teams(http, season=2026, league_id=9998887)
    finally:
        await http.aclose()

    assert seen == [["mTeam", "mStandings"]]
    assert team.playoff_outlook == PlayoffSimulation(
        clinch="ELIMINATED",
        playoff_chance=0.0,
        likely_record=WinLoss(wins=6, losses=8, ties=0),
    )


def test_a_team_espn_sends_no_outlook_for_has_none() -> None:
    (team,) = parse_teams({"teams": [team_body(4, seed=1)], "members": MEMBERS})

    assert team.playoff_outlook is None


def test_an_incomplete_outlook_leaves_the_standing_readable() -> None:
    body = team_body(4, seed=1)
    body["currentSimulationResults"] = {"playoffClinchType": "UNKNOWN"}

    (team,) = parse_teams({"teams": [body], "members": MEMBERS})

    assert team.playoff_outlook is None
    assert team.playoff_seed == 1


def test_a_team_rebuilt_from_the_history_has_its_owners_names_and_espn_s_outlook() -> (
    None
):
    record = team_body(4, seed=1)
    del record["owners"]
    record["currentSimulationResults"] = {
        "modeRecord": {"wins": 10, "losses": 4, "ties": 0},
        "playoffClinchType": "PLAYOFFS",
        "playoffPct": 1.0,
    }

    (team,) = recorded_teams({4: record}, {4: ("John Smith",)})

    assert team.owners == ("John Smith",)
    assert team.owner_ids == ()
    assert team.playoff_outlook == PlayoffSimulation(
        clinch="PLAYOFFS",
        playoff_chance=1.0,
        likely_record=WinLoss(wins=10, losses=4, ties=0),
    )
