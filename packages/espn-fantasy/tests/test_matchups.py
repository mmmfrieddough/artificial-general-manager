"""Schedule parsing whose failure would read as a fact about the league."""

import pytest
from espn_fantasy.matchups import parse_league_schedule


def side(team_id: int, *, points: float = 0.0) -> dict[str, object]:
    return {"teamId": team_id, "totalPoints": points}


def in_play(
    team_id: int, *, pregame: float, scored: float, projected: float
) -> dict[str, object]:
    """A side of the period in progress, as ESPN serves it before the period
    is scored."""
    return {
        "teamId": team_id,
        "totalPoints": 0.0,
        "totalPointsLive": scored,
        "totalProjectedPoints": pregame,
        "totalProjectedPointsLive": projected,
    }


def payload() -> dict[str, object]:
    return {
        "status": {"currentMatchupPeriod": 2},
        "settings": {
            "scheduleSettings": {
                "matchupPeriodCount": 2,
                "matchupPeriods": {"1": [1], "2": [2], "3": [3, 4]},
            }
        },
        "schedule": [
            {
                "id": 1,
                "matchupPeriodId": 1,
                "home": side(1, points=110.4),
                "away": side(2, points=96.3),
                "winner": "HOME",
            },
            {
                "id": 2,
                "matchupPeriodId": 2,
                "home": in_play(1, pregame=115.3, scored=63.7, projected=144.1),
                "away": in_play(2, pregame=102.6, scored=0.0, projected=102.6),
                "winner": "UNDECIDED",
            },
            {
                "id": 3,
                "matchupPeriodId": 3,
                "home": side(2),
                "away": side(1),
                "winner": "UNDECIDED",
            },
        ],
    }


def test_a_period_espn_does_not_project_carries_no_projection() -> None:
    schedule = parse_league_schedule(payload())

    (current,) = schedule.current()
    assert current.home.projected_points == 144.1
    # Zero here would be indistinguishable from a team ESPN projects to score none.
    (future,) = schedule.for_matchup_period(3)
    assert future.home.projected_points is None
    assert future.home.pregame_projected_points is None


def test_a_period_in_play_reports_the_running_score_rather_than_the_zero() -> None:
    # ESPN leaves `totalPoints` at zero and the pregame projection standing
    # until the period is scored, which reads as a week nobody has played.
    schedule = parse_league_schedule(payload())

    (current,) = schedule.current()
    assert current.home.points == 63.7
    assert current.home.projected_points == 144.1
    assert current.home.pregame_projected_points == 115.3
    (past,) = schedule.for_matchup_period(1)
    assert past.home.points == 110.4


def test_a_matchup_period_can_cover_more_than_one_week() -> None:
    schedule = parse_league_schedule(payload())

    assert schedule.scoring_periods[2] == (2,)
    assert schedule.scoring_periods[3] == (3, 4)
    assert schedule.regular_season_matchup_periods == 2


def test_the_remaining_schedule_starts_at_the_period_in_progress() -> None:
    schedule = parse_league_schedule(payload())

    assert [matchup.matchup_id for matchup in schedule.remaining()] == [2, 3]


def test_an_unpaired_team_has_no_opponent_rather_than_a_missing_matchup() -> None:
    body = payload()
    schedule_entries = body["schedule"]
    assert isinstance(schedule_entries, list)
    del schedule_entries[1]["away"]

    schedule = parse_league_schedule(body)

    (current,) = schedule.current()
    assert current.away is None


def test_an_undrawn_period_is_one_the_league_still_holds() -> None:
    body = payload()
    schedule_entries = body["schedule"]
    assert isinstance(schedule_entries, list)
    # ESPN carries no matchup for a playoff round until the bracket is drawn.
    del schedule_entries[2]

    schedule = parse_league_schedule(body)

    assert schedule.for_matchup_period(3) == ()
    assert schedule.matchup_periods() == (1, 2, 3)


def test_a_body_without_a_schedule_is_a_read_that_did_not_happen() -> None:
    body = payload()
    del body["schedule"]

    with pytest.raises(ValueError):
        parse_league_schedule(body)
