"""A check placed at the wrong instant still runs, still succeeds, and still
reads a page that has not changed. Nothing announces a read that arrived after
the report it was watching for went up.
"""

from datetime import UTC, datetime, timedelta

from espn_fantasy import NflGame, NflSeasonSchedule
from fantasy_events.cadence import (
    PUBLICATION_ZONE,
    in_season,
    latest_check,
    report_week,
)

SUNDAY_EARLY = datetime(2026, 9, 13, 17, 0, tzinfo=UTC)
"""1:00 p.m. Eastern, the slot most of a Sunday's games share."""

OPENER = datetime(2026, 9, 10, 20, 15, tzinfo=UTC)
FINALE = datetime(2027, 1, 3, 18, 0, tzinfo=UTC)


def game(game_id: int, kickoff: datetime | None, *, scoring_period: int = 1) -> NflGame:
    return NflGame(
        game_id=game_id,
        scoring_period=scoring_period,
        home_team_id=game_id * 10,
        away_team_id=game_id * 10 + 1,
        kickoff=kickoff,
        valid_for_locking=True,
    )


def schedule(*games: NflGame) -> NflSeasonSchedule:
    """Keyed the way ESPN publishes it, one entry per team per week."""
    return NflSeasonSchedule(
        teams={},
        games={(one.home_team_id, one.scoring_period): one for one in games},
    )


def season() -> NflSeasonSchedule:
    return schedule(game(1, OPENER), game(2, FINALE, scoring_period=18))


def test_a_game_the_nfl_has_not_slotted_yet_bounds_no_season() -> None:
    """A game with no kickoff set must not bound the season either, since a
    December week nobody has scheduled would otherwise end the weekly reads in
    September."""
    assert not in_season(SUNDAY_EARLY, schedule(game(1, None)))


def test_the_weekly_page_is_read_at_eastern_times_across_the_clock_change() -> None:
    """The season crosses the November change, and a time computed once in UTC
    drifts an hour against the publication it is waiting for."""
    daylight = latest_check(datetime(2026, 10, 25, 21, 0, tzinfo=UTC))
    standard = latest_check(datetime(2026, 11, 8, 22, 0, tzinfo=UTC))

    assert daylight.astimezone(UTC) == datetime(2026, 10, 25, 20, 15, tzinfo=UTC)
    assert standard.astimezone(UTC) == datetime(2026, 11, 8, 21, 15, tzinfo=UTC)


def test_the_weekly_page_is_not_read_outside_the_season() -> None:
    assert not in_season(datetime(2026, 8, 5, 21, 0, tzinfo=UTC), season())
    assert not in_season(datetime(2027, 2, 3, 21, 0, tzinfo=UTC), season())


def test_the_opening_weeks_reports_are_read_before_its_first_kickoff() -> None:
    # A Thursday opener's clubs file from the Monday, while every other club
    # is already practising for the Sunday.
    monday = latest_check(datetime(2026, 9, 7, 23, 30, tzinfo=UTC))
    sunday = latest_check(datetime(2026, 9, 6, 23, 30, tzinfo=UTC))

    assert in_season(monday, season())
    assert not in_season(sunday, season())


def test_a_day_carries_three_afternoon_checks_and_a_morning_has_none() -> None:
    wednesday = datetime(2026, 9, 16, 4, 0, tzinfo=UTC)
    readings = [
        latest_check(wednesday + timedelta(hours=hours)).astimezone(PUBLICATION_ZONE)
        for hours in (8, 16.5, 17.75, 19.25)
    ]

    assert [(at.day, at.strftime("%H:%M")) for at in readings] == [
        (15, "19:00"),
        (16, "16:15"),
        (16, "17:30"),
        (16, "19:00"),
    ]


def test_the_report_read_is_for_the_week_of_the_next_kickoff() -> None:
    """Tuesday's clubs are preparing for Thursday's game, and Sunday evening's
    are still filing for the night game, so the week turns over at a kickoff
    rather than on a weekday."""
    weeks = schedule(
        game(1, SUNDAY_EARLY, scoring_period=1),
        game(2, SUNDAY_EARLY + timedelta(hours=7), scoring_period=1),
        game(3, SUNDAY_EARLY + timedelta(days=4), scoring_period=2),
    )

    assert report_week(SUNDAY_EARLY + timedelta(hours=3), weeks) == 1
    assert report_week(SUNDAY_EARLY + timedelta(days=2), weeks) == 2
    assert report_week(SUNDAY_EARLY + timedelta(days=5), weeks) is None
