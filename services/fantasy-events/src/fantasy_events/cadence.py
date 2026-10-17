"""At what clock times NFL.com's weekly injury report is read, and for which
week.

The page announces no publication schedule, so the times below are a
conservative choice rather than a measured one, and a season of running is what
corrects them.
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from espn_fantasy import NflSeasonSchedule

PUBLICATION_ZONE = ZoneInfo("America/New_York")
"""The page publishes against Eastern time."""

WEEKLY_REPORT_CHECKS: tuple[time, ...] = tuple(time(hour, 15) for hour in range(15, 22))
"""Eastern times across the afternoon and evening clubs file in, hourly. Clubs
are due to file by 4:00 p.m., so a check lands a quarter past the hour rather
than on a deadline the page may not yet reflect."""

OPENING_REPORTS = timedelta(days=3)
"""How long before the season's first kickoff its clubs begin filing: a
Thursday opener's report starts on the Monday."""


def latest_check(now: datetime) -> datetime:
    """The last check time at or before `now`, in season or not."""
    today = _local_date(now)
    return max(
        check
        for day in (today - timedelta(days=1), today)
        for at in WEEKLY_REPORT_CHECKS
        if (check := datetime.combine(day, at, PUBLICATION_ZONE)) <= now
    )


def in_season(check: datetime, schedule: NflSeasonSchedule) -> bool:
    """Whether clubs are filing on the day of `check`: from the first filing
    for the season's first kickoff until its last kickoff. A game the NFL has
    not slotted carries no kickoff, and bounds nothing."""
    kickoffs = [game.kickoff for game in schedule.games.values() if game.kickoff]
    if not kickoffs:
        return False
    first = _local_date(min(kickoffs) - OPENING_REPORTS)
    return first <= _local_date(check) <= _local_date(max(kickoffs))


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


def _local_date(moment: datetime) -> date:
    return moment.astimezone(PUBLICATION_ZONE).date()
