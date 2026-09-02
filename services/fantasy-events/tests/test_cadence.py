"""A check placed at the wrong instant still runs, still succeeds, and still
reads a page that has not changed. Nothing announces a read that arrived after
the list it was watching for went up.
"""

from datetime import UTC, datetime, timedelta

from espn_fantasy import NflGame, NflSeasonSchedule
from fantasy_events import MonitoredSource, ScheduledCheck, scheduled_checks
from fantasy_events.cadence import PUBLICATION_ZONE

SUNDAY_EARLY = datetime(2026, 9, 13, 17, 0, tzinfo=UTC)
"""1:00 p.m. Eastern, the slot most of a Sunday's games share."""

SUNDAY_LATE = datetime(2026, 9, 13, 20, 25, tzinfo=UTC)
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


def times_for(
    checks: tuple[ScheduledCheck, ...], source: MonitoredSource
) -> tuple[datetime, ...]:
    return tuple(check.at for check in checks if check.source is source)


def test_games_kicking_off_together_share_one_set_of_checks() -> None:
    checks = scheduled_checks(
        start=SUNDAY_EARLY - timedelta(hours=3),
        end=SUNDAY_EARLY,
        schedule=schedule(
            game(1, SUNDAY_EARLY),
            game(2, SUNDAY_EARLY, scoring_period=2),
            game(3, SUNDAY_LATE, scoring_period=3),
        ),
    )

    assert times_for(checks, MonitoredSource.CURRENT_INACTIVES) == (
        SUNDAY_EARLY - timedelta(minutes=95),
        SUNDAY_EARLY - timedelta(minutes=85),
        SUNDAY_EARLY - timedelta(minutes=75),
    )


def test_a_game_the_nfl_has_not_slotted_yet_gets_no_checks() -> None:
    """A game with no kickoff set is the one the season bounds must not reach
    either, since a December week nobody has scheduled would otherwise end the
    weekly reads in September."""
    checks = scheduled_checks(
        start=SUNDAY_EARLY - timedelta(days=1),
        end=SUNDAY_EARLY + timedelta(days=1),
        schedule=schedule(game(1, None)),
    )

    assert checks == ()


def test_the_weekly_page_is_read_at_eastern_times_across_the_clock_change() -> None:
    """The season crosses the November change, and a time computed once in UTC
    drifts an hour against the publication it is waiting for."""

    def first_weekly_check(day: datetime) -> datetime:
        checks = scheduled_checks(
            start=day, end=day + timedelta(days=1), schedule=season()
        )
        return times_for(checks, MonitoredSource.WEEKLY_INJURY_REPORT)[0]

    daylight = first_weekly_check(datetime(2026, 10, 25, 5, 0, tzinfo=UTC))
    standard = first_weekly_check(datetime(2026, 11, 8, 5, 0, tzinfo=UTC))

    assert daylight.astimezone(UTC) == datetime(2026, 10, 25, 20, 15, tzinfo=UTC)
    assert standard.astimezone(UTC) == datetime(2026, 11, 8, 21, 15, tzinfo=UTC)


def test_the_weekly_page_is_not_read_outside_the_season() -> None:
    before = scheduled_checks(
        start=datetime(2026, 8, 1, tzinfo=UTC),
        end=datetime(2026, 8, 8, tzinfo=UTC),
        schedule=season(),
    )
    after = scheduled_checks(
        start=datetime(2027, 2, 1, tzinfo=UTC),
        end=datetime(2027, 2, 8, tzinfo=UTC),
        schedule=season(),
    )

    assert before == ()
    assert after == ()


def test_a_day_inside_the_season_carries_all_three_afternoon_reads() -> None:
    wednesday = datetime(2026, 9, 16, 4, 0, tzinfo=UTC)

    checks = scheduled_checks(
        start=wednesday, end=wednesday + timedelta(days=1), schedule=season()
    )

    assert [
        at.astimezone(PUBLICATION_ZONE).strftime("%H:%M")
        for at in times_for(checks, MonitoredSource.WEEKLY_INJURY_REPORT)
    ] == ["16:15", "17:30", "19:00"]


def test_an_inactive_check_names_the_kickoff_it_leads() -> None:
    checks = scheduled_checks(
        start=SUNDAY_EARLY - timedelta(hours=3),
        end=SUNDAY_EARLY,
        schedule=schedule(game(1, SUNDAY_EARLY)),
    )

    assert {check.kickoff for check in checks} == {SUNDAY_EARLY}
