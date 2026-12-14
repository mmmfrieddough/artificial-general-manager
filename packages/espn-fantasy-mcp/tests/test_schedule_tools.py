"""Schedule facts the agent would report as the league's own: an opponent read
off the wrong side, a period nobody has played reported as one that was, and a
week missing from a team's remaining run.
"""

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
from synthetic import TEAM_ID, install

CURRENT_MATCHUP = 3
REGULAR_SEASON_MATCHUPS = 4
OPPONENT = 7
BYSTANDER = 1


def side(team_id: int, points: float) -> dict[str, Any]:
    return {"teamId": team_id, "totalPoints": points}


def in_play(
    team_id: int, points: float, *, pregame: float, projected: float
) -> dict[str, Any]:
    """A side of the period in progress, which ESPN scores in fields of their
    own and leaves `totalPoints` at zero until the period is settled."""
    return {
        "teamId": team_id,
        "totalPoints": 0.0,
        "totalPointsLive": points,
        "totalProjectedPoints": pregame,
        "totalProjectedPointsLive": projected,
        "winProbability": 0.62,
    }


SCHEDULE_BODY: dict[str, Any] = {
    "status": {"currentMatchupPeriod": CURRENT_MATCHUP},
    "settings": {
        "scheduleSettings": {
            "matchupPeriodCount": REGULAR_SEASON_MATCHUPS,
            # Period 5 is the playoff round and covers two weeks. ESPN
            # publishes the period here without publishing a matchup for it.
            "matchupPeriods": {"2": [2], "3": [3], "4": [4], "5": [5, 6]},
            "divisions": [{"id": 0, "name": "League Standings"}],
        }
    },
    "schedule": [
        {
            "id": 21,
            "matchupPeriodId": 2,
            "home": side(OPPONENT, 90.0),
            "away": side(TEAM_ID, 110.5),
            "winner": "AWAY",
            "playoffTierType": "NONE",
        },
        {
            "id": 31,
            "matchupPeriodId": CURRENT_MATCHUP,
            "home": in_play(TEAM_ID, 40.0, pregame=110.0, projected=124.4),
            "away": in_play(BYSTANDER, 50.0, pregame=118.2, projected=118.2),
            "winner": "UNDECIDED",
            "playoffTierType": "NONE",
        },
        # A team the period left unpaired, which ESPN sends without an away side.
        {
            "id": 32,
            "matchupPeriodId": CURRENT_MATCHUP,
            "home": in_play(OPPONENT, 0.0, pregame=101.0, projected=101.0),
            "winner": "UNDECIDED",
            "playoffTierType": "NONE",
        },
        # Drawn the other way round from period 3, so reading the opponent off
        # a fixed side answers with the owner's own team here.
        {
            "id": 41,
            "matchupPeriodId": 4,
            "home": side(OPPONENT, 0.0),
            "away": side(TEAM_ID, 0.0),
            "winner": "UNDECIDED",
            "playoffTierType": "NONE",
        },
    ],
}


def team_body(team_id: int) -> dict[str, Any]:
    return {
        "id": team_id,
        "abbrev": "SAM",
        "name": f"Team {team_id}",
        "playoffSeed": team_id,
        "divisionId": 0,
        "waiverRank": team_id,
        "isTransactionLocked": False,
        "transactionCounter": {"acquisitionBudgetSpent": 0},
        "record": {
            "division": {"wins": 0, "losses": 0, "ties": 0},
            "overall": {
                "wins": 1,
                "losses": 1,
                "ties": 0,
                "pointsFor": 150.5,
                "pointsAgainst": 140.0,
                "gamesBack": 0.0,
                "streakType": "WIN",
                "streakLength": 1,
            },
        },
        # As `mStandings` sends it: the simulation's own record carries no
        # points, and the clinch token is repeated beside it.
        "playoffClinchType": "UNKNOWN",
        "currentSimulationResults": {
            "divisionWinPct": 0.727,
            "modeRecord": {
                "gamesBack": 0.0,
                "losses": 6,
                "percentage": 0.0,
                "pointsAgainst": 0.0,
                "pointsFor": 0.0,
                "streakLength": 0,
                "streakType": "NONE",
                "ties": 0,
                "wins": 8,
            },
            "playoffClinchType": "UNKNOWN",
            "playoffPct": 0.86825,
            "rank": 1,
        },
    }


TEAMS_BODY: dict[str, Any] = {
    "teams": [team_body(team_id) for team_id in (BYSTANDER, TEAM_ID, OPPONENT)]
}


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def answer(request: httpx.Request) -> httpx.Response:
    if request.url.params.get("view") == "mTeam":
        return httpx.Response(200, json=TEAMS_BODY)
    return httpx.Response(200, json=SCHEDULE_BODY)


def structured(tool: str, **arguments: Any) -> Any:
    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1),
            transport=httpx.MockTransport(answer),
            telemetry=lambda record: None,
        )

    result = anyio.run(build_server(connect).call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.mark.usefixtures("configured")
def test_a_matchup_reports_each_side_under_the_team_that_actually_played_it() -> None:
    # Both sides are bare ids and bare numbers, so a pair read the wrong way
    # round names the wrong opponent and hands them the other team's score
    # without anything looking wrong.
    report = structured("espn_get_matchups", matchup_period=2)

    (matchup,) = report["matchups"]
    assert (matchup["home"]["team_id"], matchup["home"]["points"]) == (OPPONENT, 90.0)
    assert (matchup["away"]["team_id"], matchup["away"]["points"]) == (TEAM_ID, 110.5)
    assert matchup["home"]["team_name"] == f"Team {OPPONENT}"
    assert (matchup["home"]["is_yours"], matchup["away"]["is_yours"]) == (False, True)
    assert matchup["winner"] == "AWAY"


@pytest.mark.usefixtures("configured")
def test_only_the_period_in_progress_carries_the_projection_espn_publishes() -> None:
    # ESPN projects the period it is playing and no other, and a zero read as
    # a forecast is a team projected to score nothing.
    played = structured("espn_get_matchups", matchup_period=2)
    current = structured("espn_get_matchups")

    assert (played["is_current"], current["is_current"]) == (False, True)
    assert current["matchup_period"] == CURRENT_MATCHUP
    (settled,) = played["matchups"]
    assert settled["home"]["projected_points"] is None
    assert settled["home"]["pregame_projected_points"] is None
    live = current["matchups"][0]
    assert (live["home"]["projected_points"], live["home"]["points"]) == (124.4, 40.0)
    assert live["home"]["pregame_projected_points"] == 110.0
    assert (settled["home"]["win_probability"], live["home"]["win_probability"]) == (
        None,
        0.62,
    )


@pytest.mark.usefixtures("configured")
def test_a_period_left_unpaired_is_a_fantasy_bye_rather_than_a_team_dropped() -> None:
    # ESPN sends the side alone, so a matchup taken as needing two teams loses
    # the team with no opponent out of the week entirely.
    report = structured("espn_get_matchups")

    unpaired = [one for one in report["matchups"] if one["away"] is None]
    assert [one["home"]["team_id"] for one in unpaired] == [OPPONENT]


@pytest.mark.usefixtures("configured")
def test_a_matchup_period_this_league_never_held_is_refused() -> None:
    # An empty answer here reads as a week the league played and nobody was
    # scheduled for.
    with pytest.raises(ToolError):
        structured("espn_get_matchups", matchup_period=9)


@pytest.mark.usefixtures("configured")
def test_a_playoff_round_espn_has_not_drawn_is_refused_rather_than_answered() -> None:
    # ESPN publishes no matchup for a playoff round until its bracket is
    # determined, and an empty answer for one reads as a round the league sits
    # out rather than one nobody is drawn against yet.
    with pytest.raises(ToolError):
        structured("espn_get_matchups", matchup_period=5)


@pytest.mark.usefixtures("configured")
def test_the_remaining_schedule_starts_at_the_period_being_played() -> None:
    # A remaining run that drops the period in progress reports the next
    # opponent as the one after this week's.
    schedule = structured("espn_get_schedule")

    assert schedule["current_matchup_period"] == CURRENT_MATCHUP
    assert [period["matchup_period"] for period in schedule["periods"]] == [3, 4, 5]
    yours = [
        (period["matchup_period"], fixture["home_team_id"], fixture["away_team_id"])
        for period in schedule["periods"]
        for fixture in period["fixtures"]
        if fixture["involves_you"]
    ]
    # The owner is drawn at home in one of these periods and away in the other,
    # so a run marking one fixed side loses half their season without leaving a
    # gap where the missing weeks were.
    assert yours == [(3, TEAM_ID, BYSTANDER), (4, OPPONENT, TEAM_ID)]


@pytest.mark.usefixtures("configured")
def test_a_playoff_round_reaches_the_agent_though_espn_pairs_nobody_for_it() -> None:
    # The league's season runs past the periods ESPN has drawn matchups for, so
    # a run built from the matchups alone ends the season early and hides both
    # the playoff round and the two weeks it counts.
    schedule = structured("espn_get_schedule")

    assert schedule["regular_season_matchup_periods"] == REGULAR_SEASON_MATCHUPS
    weeks = {
        period["matchup_period"]: period["scoring_periods"]
        for period in schedule["periods"]
    }
    assert weeks == {3: [3], 4: [4], 5: [5, 6]}
    (playoff,) = [
        period for period in schedule["periods"] if period["matchup_period"] == 5
    ]
    assert playoff["fixtures"] == []


@pytest.mark.usefixtures("configured")
def test_a_drawn_playoff_round_names_each_matchup_s_bracket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The owner drawn into the consolation ladder, beside a top seed's bye in
    # the winner's bracket. Without the bracket a consolation game reads as a
    # playoff game the title still runs through.
    monkeypatch.setitem(
        SCHEDULE_BODY,
        "schedule",
        [
            *SCHEDULE_BODY["schedule"],
            {
                "id": 51,
                "matchupPeriodId": 5,
                "home": side(BYSTANDER, 0.0),
                "winner": "UNDECIDED",
                "playoffTierType": "WINNERS_BRACKET",
            },
            {
                "id": 52,
                "matchupPeriodId": 5,
                "home": side(TEAM_ID, 0.0),
                "away": side(OPPONENT, 0.0),
                "winner": "UNDECIDED",
                "playoffTierType": "LOSERS_CONSOLATION_LADDER",
            },
        ],
    )

    drawn = structured("espn_get_matchups", matchup_period=5)
    schedule = structured("espn_get_schedule")
    (regular,) = structured("espn_get_matchups", matchup_period=2)["matchups"]

    assert {
        matchup["home"]["team_id"]: matchup["playoff_bracket"]
        for matchup in drawn["matchups"]
    } == {BYSTANDER: "winner's bracket", TEAM_ID: "consolation ladder"}
    (round_,) = [one for one in schedule["periods"] if one["matchup_period"] == 5]
    (yours,) = [fixture for fixture in round_["fixtures"] if fixture["involves_you"]]
    assert yours["playoff_bracket"] == "consolation ladder"
    assert regular["playoff_bracket"] is None


@pytest.mark.usefixtures("configured")
def test_a_standing_says_when_espn_has_locked_the_team_out_of_transactions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (yours,) = [team for team in TEAMS_BODY["teams"] if team["id"] == TEAM_ID]
    monkeypatch.setitem(yours, "isTransactionLocked", True)

    standings = {
        row["team_id"]: row for row in structured("espn_get_standings")["result"]
    }

    assert standings[TEAM_ID]["transactions_locked"] is True
    assert standings[OPPONENT]["transactions_locked"] is False


@pytest.mark.usefixtures("configured")
def test_a_standing_carries_games_back_and_the_streak(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (yours,) = [team for team in TEAMS_BODY["teams"] if team["id"] == TEAM_ID]
    overall = {
        **yours["record"]["overall"],
        "gamesBack": 1.5,
        "streakType": "LOSS",
        "streakLength": 2,
    }
    monkeypatch.setitem(yours["record"], "overall", overall)

    (row,) = [
        row for row in structured("espn_get_standings")["result"] if row["is_yours"]
    ]

    assert row["record"]["games_back"] == 1.5
    assert (row["record"]["streak_type"], row["record"]["streak_length"]) == ("LOSS", 2)


@pytest.mark.usefixtures("configured")
def test_a_standing_carries_the_weeks_its_team_has_settled() -> None:
    # The owner's team played period 2 as the away side and carries a running
    # score in the period in progress.
    standings = structured("espn_get_standings")["result"]

    (yours,) = [row for row in standings if row["is_yours"]]
    assert yours["weekly_scores"] == [{"scoring_period": 2, "points": 110.5}]

    (bystander,) = [row for row in standings if row["team_id"] == BYSTANDER]
    assert bystander["weekly_scores"] == []


@pytest.mark.usefixtures("configured")
def test_a_standing_carries_its_record_against_each_opponent_met() -> None:
    # The owner won period 2 as the away side, so a winner read off a fixed
    # side hands the owner's win to the opponent.
    standings = structured("espn_get_standings")["result"]

    (yours,) = [row for row in standings if row["is_yours"]]
    assert yours["head_to_head"] == [
        {"opponent_team_id": OPPONENT, "record": {"wins": 1, "losses": 0, "ties": 0}}
    ]
    (opponent,) = [row for row in standings if row["team_id"] == OPPONENT]
    assert opponent["head_to_head"][0]["record"]["losses"] == 1
    # One division is a league without divisions.
    assert (yours["division"], yours["division_record"]) == (None, None)


@pytest.mark.usefixtures("configured")
def test_a_standing_carries_espn_s_playoff_outlook() -> None:
    standings = structured("espn_get_standings")["result"]

    (yours,) = [row for row in standings if row["is_yours"]]
    assert yours["playoff_outlook"] == {
        "clinch": "UNKNOWN",
        "playoff_chance": 0.86825,
        "likely_record": {"wins": 8, "losses": 6, "ties": 0},
    }


@pytest.mark.usefixtures("configured")
def test_a_divided_league_puts_each_team_in_its_division(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(
        SCHEDULE_BODY["settings"]["scheduleSettings"],
        "divisions",
        [{"id": 0, "name": "East"}, {"id": 1, "name": "West"}],
    )
    for team in TEAMS_BODY["teams"]:
        monkeypatch.setitem(team, "divisionId", 0 if team["id"] == BYSTANDER else 1)
    (yours,) = [team for team in TEAMS_BODY["teams"] if team["id"] == TEAM_ID]
    monkeypatch.setitem(
        yours["record"], "division", {"wins": 1, "losses": 0, "ties": 0}
    )

    standings = {
        row["team_id"]: row for row in structured("espn_get_standings")["result"]
    }

    assert standings[TEAM_ID]["division"] == "West"
    assert standings[TEAM_ID]["division_record"] == {"wins": 1, "losses": 0, "ties": 0}
    assert standings[BYSTANDER]["division"] == "East"
    assert standings[BYSTANDER]["division_record"] == {
        "wins": 0,
        "losses": 0,
        "ties": 0,
    }
