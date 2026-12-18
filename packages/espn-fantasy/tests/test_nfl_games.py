"""Parsing failures a lineup decision would act on without announcing them."""

from datetime import UTC, datetime

import pytest
from espn_fantasy import TeamWeekKind
from espn_fantasy.nfl_games import (
    parse_nfl_schedule_records,
    parse_nfl_season_schedule,
    recorded_nfl_schedule,
)

KICKOFF_MS = 1789431300000
TBD_PLACEHOLDER_MS = 1798358460000

WEEK_1 = {
    "id": 4018888801,
    "scoringPeriodId": 1,
    "homeProTeamId": 11,
    "awayProTeamId": 22,
    "date": KICKOFF_MS,
    "startTimeTBD": False,
    "validForLocking": True,
    "statsOfficial": False,
}
WEEK_3_UNDATED = {
    "id": 4018888803,
    "scoringPeriodId": 3,
    "homeProTeamId": 22,
    "awayProTeamId": 11,
    "date": TBD_PLACEHOLDER_MS,
    "startTimeTBD": True,
    "validForLocking": False,
    "statsOfficial": False,
}


def payload() -> dict[str, object]:
    """Two teams, shaped as ESPN publishes: each game under both sides."""
    return {
        "settings": {
            "proTeams": [
                {"id": 0, "abbrev": "FA", "byeWeek": 0},
                {
                    "id": 11,
                    "abbrev": "AAA",
                    "byeWeek": 2,
                    "proGamesByScoringPeriod": {"1": [WEEK_1], "3": [WEEK_3_UNDATED]},
                },
                {
                    "id": 22,
                    "abbrev": "BBB",
                    "byeWeek": 4,
                    "proGamesByScoringPeriod": {"1": [WEEK_1], "3": [WEEK_3_UNDATED]},
                },
            ]
        }
    }


def test_a_bye_is_reported_only_where_espn_declared_one() -> None:
    schedule = parse_nfl_season_schedule(payload())

    assert schedule.team_week(11, 2).kind is TeamWeekKind.BYE
    assert schedule.team_week(22, 4).kind is TeamWeekKind.BYE
    # Week 5 is unplayed and undeclared: absence alone is not a bye.
    assert schedule.team_week(11, 5).kind is TeamWeekKind.UNKNOWN


def test_the_free_agent_placeholder_is_no_club_rather_than_a_bye() -> None:
    # Read as an unpublished week, a player on no club reads as movable at an
    # hour nobody can state, which caveats a deadline that is exact.
    schedule = parse_nfl_season_schedule(payload())

    assert schedule.teams[0].bye_week is None
    assert schedule.team_week(0, 1).kind is TeamWeekKind.NO_CLUB


def test_a_game_listed_under_one_side_still_answers_for_the_other() -> None:
    body = payload()
    pro_teams = body["settings"]["proTeams"]  # type: ignore[index]
    del pro_teams[2]["proGamesByScoringPeriod"]["3"]

    schedule = parse_nfl_season_schedule(body)

    assert schedule.team_week(22, 3).kind is TeamWeekKind.GAME


def test_a_kickoff_espn_has_not_set_is_missing_rather_than_placeholder() -> None:
    schedule = parse_nfl_season_schedule(payload())

    scheduled = schedule.team_week(11, 1).game
    assert scheduled is not None
    assert scheduled.kickoff == datetime(2026, 9, 15, 0, 15, tzinfo=UTC)
    assert scheduled.valid_for_locking

    undated = schedule.team_week(11, 3).game
    assert undated is not None
    assert undated.kickoff is None
    assert not undated.valid_for_locking


def test_the_opponent_is_read_from_whichever_side_the_team_is_on() -> None:
    schedule = parse_nfl_season_schedule(payload())

    game = schedule.team_week(11, 1).game
    assert game is not None
    assert game.opponent_of(11) == 22
    assert game.opponent_of(22) == 11
    with pytest.raises(ValueError):
        game.opponent_of(33)


def test_a_body_without_teams_is_a_read_that_did_not_happen() -> None:
    with pytest.raises(ValueError):
        parse_nfl_season_schedule({"settings": None})


def test_the_records_keep_each_game_once_and_each_club_without_its_games() -> None:
    records = parse_nfl_schedule_records(payload())

    assert records.games == {
        WEEK_1["id"]: WEEK_1,
        WEEK_3_UNDATED["id"]: WEEK_3_UNDATED,
    }
    assert records.teams == {
        0: {"id": 0, "abbrev": "FA", "byeWeek": 0},
        11: {"id": 11, "abbrev": "AAA", "byeWeek": 2},
        22: {"id": 22, "abbrev": "BBB", "byeWeek": 4},
    }


def test_the_records_rebuild_the_schedule_they_came_from() -> None:
    records = parse_nfl_schedule_records(payload())

    assert recorded_nfl_schedule(
        records.teams.values(), records.games.values()
    ) == parse_nfl_season_schedule(payload())
