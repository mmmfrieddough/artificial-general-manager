"""Schedule parsing whose failure would read as a fact about the league."""

import pytest
from espn_fantasy.matchups import parse_league_schedule


def side(team_id: int, *, projected: float | None = None) -> dict[str, object]:
    entry: dict[str, object] = {"teamId": team_id, "totalPoints": 0.0}
    if projected is not None:
        entry["totalProjectedPoints"] = projected
    return entry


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
                "home": side(1),
                "away": side(2),
                "winner": "UNDECIDED",
            },
            {
                "id": 2,
                "matchupPeriodId": 2,
                "home": side(1, projected=124.4),
                "away": side(2, projected=118.2),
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
    assert current.home.projected_points == 124.4
    # Zero here would be indistinguishable from a team ESPN projects to score none.
    (future,) = schedule.for_matchup_period(3)
    assert future.home.projected_points is None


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
