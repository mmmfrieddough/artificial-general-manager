"""How often each monitored source is read, and at what clock times.

ESPN publishes no request quota and neither NFL.com page announces a
publication schedule, so every interval and offset below is a conservative
choice rather than a measured limit, and a season of running is what corrects
them.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import Enum, auto
from zoneinfo import ZoneInfo

from espn_fantasy import NflGame, NflSeasonSchedule

PUBLICATION_ZONE = ZoneInfo("America/New_York")
"""Both NFL.com pages publish against Eastern time."""


class MonitoredSource(Enum):
    """A source the service reads on a schedule of its own."""

    LEAGUE_SNAPSHOT = auto()
    RECENT_ACTIVITY = auto()
    TRANSACTIONS = auto()
    PENDING_TRANSACTIONS = auto()
    WEEKLY_INJURY_REPORT = auto()
    CURRENT_INACTIVES = auto()


POLL_INTERVALS: Mapping[MonitoredSource, timedelta] = {
    MonitoredSource.RECENT_ACTIVITY: timedelta(minutes=2),
    MonitoredSource.TRANSACTIONS: timedelta(minutes=5),
    MonitoredSource.PENDING_TRANSACTIONS: timedelta(minutes=5),
    MonitoredSource.LEAGUE_SNAPSHOT: timedelta(minutes=10),
}
"""Activity is the feed an executed transaction and a trade offer both reach
first, so its interval bounds how late any of them can be seen. The roster
snapshot is several times the size of the others and catches only what the
feeds missed, so it runs slowest. An interval is also the oldest shared-cache
answer a monitoring read of that source can accept and still see the change it
is watching for."""

WEEKLY_REPORT_CHECKS: tuple[time, ...] = (time(16, 15), time(17, 30), time(19, 0))
"""Eastern times bracketing the afternoon the report has been seen to publish
in."""

INACTIVE_LEADS: tuple[timedelta, ...] = (
    timedelta(minutes=95),
    timedelta(minutes=85),
    timedelta(minutes=75),
)
"""Publication lands around ninety minutes ahead of kickoff, and three reads
bracket that."""


@dataclass(frozen=True, slots=True)
class ScheduledCheck:
    source: MonitoredSource
    at: datetime
    kickoff: datetime | None
    """The kickoff an inactive check leads. Nothing on a weekly-report check."""


def scheduled_checks(
    *, start: datetime, end: datetime, schedule: NflSeasonSchedule
) -> tuple[ScheduledCheck, ...]:
    """Every fixed-time NFL.com check falling in `[start, end)`, in firing order.

    The whole season rather than one week of it: the weekly page's own bounds
    are the first and last kickoff in what it is given, so a week would stop
    the reads at that week's edges.
    """
    kickoffs = _scheduled_kickoffs(schedule.games.values())
    checks = [
        ScheduledCheck(
            source=MonitoredSource.WEEKLY_INJURY_REPORT,
            at=datetime.combine(day, at, PUBLICATION_ZONE),
            kickoff=None,
        )
        for day in _game_week_days(start, end, kickoffs)
        for at in WEEKLY_REPORT_CHECKS
    ]
    checks += [
        ScheduledCheck(
            source=MonitoredSource.CURRENT_INACTIVES, at=kickoff - lead, kickoff=kickoff
        )
        for kickoff in kickoffs
        for lead in INACTIVE_LEADS
    ]
    return tuple(
        sorted(
            (check for check in checks if start <= check.at < end),
            key=lambda check: (check.at, check.source.value),
        )
    )


def _scheduled_kickoffs(games: Iterable[NflGame]) -> tuple[datetime, ...]:
    """The distinct instants ESPN has actually set a kickoff for.

    Distinct instants rather than games, because one read of the page covers
    every game kicking off together. A game the NFL has not slotted carries no
    kickoff at all.
    """
    return tuple(sorted({game.kickoff for game in games if game.kickoff is not None}))


def _game_week_days(
    start: datetime, end: datetime, kickoffs: Sequence[datetime]
) -> tuple[date, ...]:
    """The Eastern dates in the window that the season is being played across.

    The weekly page is worth reading between the season's first kickoff and its
    last, and is pointless outside them.
    """
    if not kickoffs:
        return ()
    day = max(_local_date(start), _local_date(kickoffs[0]))
    last = min(_local_date(end), _local_date(kickoffs[-1]))
    days: list[date] = []
    while day <= last:
        days.append(day)
        day += timedelta(days=1)
    return tuple(days)


def _local_date(moment: datetime) -> date:
    return moment.astimezone(PUBLICATION_ZONE).date()
