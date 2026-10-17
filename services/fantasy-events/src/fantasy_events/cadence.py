"""At what clock times NFL.com's weekly injury report is read, and for which
week.

The page announces no publication schedule, so the times below are a
conservative choice rather than a measured one, and a season of running is what
corrects them.
"""

from collections.abc import Iterable, Sequence
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from espn_fantasy import NflGame, NflSeasonSchedule

PUBLICATION_ZONE = ZoneInfo("America/New_York")
"""The page publishes against Eastern time."""

WEEKLY_REPORT_CHECKS: tuple[time, ...] = (time(16, 15), time(17, 30), time(19, 0))
"""Eastern times bracketing the afternoon the report has been seen to publish
in."""

OPENING_REPORTS = timedelta(days=3)
"""How long before the season's first kickoff its clubs begin filing: a
Thursday opener's report starts on the Monday."""


def weekly_report_checks(
    *, start: datetime, end: datetime, schedule: NflSeasonSchedule
) -> tuple[datetime, ...]:
    """Every weekly-report check falling in `[start, end)`, in firing order.

    The whole season rather than one week of it: the page's own bounds are the
    first and last kickoff in what it is given, so a week would stop the reads
    at that week's edges.
    """
    kickoffs = _scheduled_kickoffs(schedule.games.values())
    checks = (
        datetime.combine(day, at, PUBLICATION_ZONE)
        for day in _game_week_days(start, end, kickoffs)
        for at in WEEKLY_REPORT_CHECKS
    )
    return tuple(sorted(check for check in checks if start <= check < end))


def report_week(at: datetime, schedule: NflSeasonSchedule) -> int | None:
    """The week whose report is being filed at `at`: that of the next game to
    kick off, since a club files for the game it is preparing for. Nothing once
    the last scheduled game has started."""
    ahead = [
        (game.kickoff, game.scoring_period)
        for game in schedule.games.values()
        if game.kickoff is not None and game.kickoff > at
    ]
    return min(ahead)[1] if ahead else None


def _scheduled_kickoffs(games: Iterable[NflGame]) -> tuple[datetime, ...]:
    """The distinct instants ESPN has actually set a kickoff for. A game the
    NFL has not slotted carries no kickoff at all."""
    return tuple(sorted({game.kickoff for game in games if game.kickoff is not None}))


def _game_week_days(
    start: datetime, end: datetime, kickoffs: Sequence[datetime]
) -> tuple[date, ...]:
    """The Eastern dates in the window that the season is being played across.

    The weekly page is worth reading from the first filing for the season's
    first kickoff until its last kickoff, and is pointless outside them.
    """
    if not kickoffs:
        return ()
    day = max(_local_date(start), _local_date(kickoffs[0] - OPENING_REPORTS))
    last = min(_local_date(end), _local_date(kickoffs[-1]))
    days: list[date] = []
    while day <= last:
        days.append(day)
        day += timedelta(days=1)
    return tuple(days)


def _local_date(moment: datetime) -> date:
    return moment.astimezone(PUBLICATION_ZONE).date()
