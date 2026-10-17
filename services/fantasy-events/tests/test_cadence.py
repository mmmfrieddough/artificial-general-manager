"""A check placed at the wrong instant still runs, still succeeds, and still
reads a page that has not changed. Nothing announces a read that arrived after
the report it was watching for went up.
"""

from datetime import UTC, datetime, timedelta

from espn_fantasy import NflGame, NflSeasonSchedule
from fantasy_events.cadence import (
    PUBLICATION_ZONE,
    report_week,
    weekly_report_checks,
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


def test_a_game_the_nfl_has_not_slotted_yet_gets_no_checks() -> None:
    """A game with no kickoff set is the one the season bounds must not reach
    either, since a December week nobody has scheduled would otherwise end the
    weekly reads in September."""
    checks = weekly_report_checks(
        start=SUNDAY_EARLY - timedelta(days=1),
        end=SUNDAY_EARLY + timedelta(days=1),
        schedule=schedule(game(1, None)),
    )

    assert checks == ()


def test_the_weekly_page_is_read_at_eastern_times_across_the_clock_change() -> None:
    """The season crosses the November change, and a time computed once in UTC
    drifts an hour against the publication it is waiting for."""

    def first_weekly_check(day: datetime) -> datetime:
        return weekly_report_checks(
            start=day, end=day + timedelta(days=1), schedule=season()
        )[0]

    daylight = first_weekly_check(datetime(2026, 10, 25, 5, 0, tzinfo=UTC))
    standard = first_weekly_check(datetime(2026, 11, 8, 5, 0, tzinfo=UTC))

    assert daylight.astimezone(UTC) == datetime(2026, 10, 25, 20, 15, tzinfo=UTC)
    assert standard.astimezone(UTC) == datetime(2026, 11, 8, 21, 15, tzinfo=UTC)


def test_the_weekly_page_is_not_read_outside_the_season() -> None:
    before = weekly_report_checks(
        start=datetime(2026, 8, 1, tzinfo=UTC),
        end=datetime(2026, 8, 8, tzinfo=UTC),
        schedule=season(),
    )
    after = weekly_report_checks(
        start=datetime(2027, 2, 1, tzinfo=UTC),
        end=datetime(2027, 2, 8, tzinfo=UTC),
        schedule=season(),
    )

    assert before == ()
    assert after == ()


def test_the_opening_weeks_reports_are_read_before_its_first_kickoff() -> None:
    # A Thursday opener's clubs file from the Monday, while every other club
    # is already practising for the Sunday.
    monday = datetime(2026, 9, 7, 4, 0, tzinfo=UTC)

    checks = weekly_report_checks(
        start=monday, end=monday + timedelta(days=1), schedule=season()
    )

    assert len(checks) == 3


def test_a_day_inside_the_season_carries_all_three_afternoon_reads() -> None:
    wednesday = datetime(2026, 9, 16, 4, 0, tzinfo=UTC)

    checks = weekly_report_checks(
        start=wednesday, end=wednesday + timedelta(days=1), schedule=season()
    )

    assert [at.astimezone(PUBLICATION_ZONE).strftime("%H:%M") for at in checks] == [
        "16:15",
        "17:30",
        "19:00",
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
