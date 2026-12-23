"""NFL signings, releases, trades and list moves, as ESPN files them.

ESPN files one entry per club per day, a sentence per move, naming each player
after his position. It is not a complete ledger: a move ESPN did not file is
absent, and the entry's day is the only time it carries.
"""

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .inactives import _timestamp
from .transport import SITE, PageClient, SourceUnreadableError

NFL_TRANSACTIONS = "nfl-transactions"
"""The cache dataset the feed is held under."""

_PAGE = 1000
"""The most the server returns in one page, and far above the 224 a week of one
entry per club per day can reach."""

_FILING_ZONE = ZoneInfo("America/Los_Angeles")
"""The calendar ESPN dates entries in. It stamps each at midnight here, which
is always the same date in UTC, so a stamp's UTC date is its day."""

TRANSACTION_WINDOW = timedelta(days=7)
"""How far back an entry is still recent: one fantasy week, today included."""

TRANSACTIONS_MAX_AGE = 3600.0
"""Seconds a retrieved feed is reused for. ESPN files entries by day."""

_NEXT_MOVE = re.compile(
    r"(?<=\.)\s+(?=(?:Re-[Ss]|S)[Ii]gned|Released|Waived|Placed|Elevated|Activated"
    r"|Designated|Traded|Claimed|Reinstated|Reverted|Acquired|Promoted|Recalled"
    r"|Agreed|Exercised|Restructured|Extended|Converted|Suspended|Terminated"
    r"|Assigned|Tendered|Matched)\b"
)
"""Where one move ends and the next begins. A full stop alone is not enough,
because suffixes and initials such as `Jr.` and `E.J.` carry one, and every
move ESPN files opens with its verb."""


@dataclass(frozen=True, slots=True)
class NflTransaction:
    day: date
    club_id: int
    """ESPN's NFL team id, the same one the fantasy league uses."""
    club: str
    """The NFL abbreviation as ESPN spells it."""
    description: str
    """The entry in ESPN's words."""

    @property
    def moves(self) -> tuple[str, ...]:
        """Each sentence of the entry."""
        return tuple(_NEXT_MOVE.split(self.description.strip()))


@dataclass(frozen=True, slots=True)
class NflTransactions:
    items: tuple[NflTransaction, ...]
    """Newest first."""
    age: float
    """Seconds since the provider served the feed these were read from."""


def _transaction(entry: Any) -> NflTransaction | None:
    if not isinstance(entry, dict):
        return None
    team, description, filed = (
        entry.get("team"),
        entry.get("description"),
        entry.get("date"),
    )
    if not isinstance(team, dict) or not isinstance(description, str):
        return None
    club_id, club = team.get("id"), team.get("abbreviation")
    if not isinstance(club_id, str) or not club_id.isdigit():
        return None
    if not isinstance(club, str) or not isinstance(filed, str):
        return None
    when = _timestamp(filed)
    if when is None:
        return None
    return NflTransaction(
        day=when.date(),
        club_id=int(club_id),
        club=club,
        description=description,
    )


def parse_nfl_transactions(document: str) -> tuple[NflTransaction, ...]:
    """Every readable entry the feed carried, in its own newest-first order."""
    try:
        entries = json.loads(document).get("transactions")
    except (ValueError, AttributeError):
        entries = None
    if not isinstance(entries, list):
        raise SourceUnreadableError(
            "read_nfl_transactions", "the provider's answer was not the feed"
        )
    return tuple(
        transaction
        for transaction in map(_transaction, entries)
        if transaction is not None
    )


def transaction_days(now: datetime) -> tuple[date, ...]:
    """Every filing day still recent at `now`, oldest first."""
    today = now.astimezone(_FILING_ZONE).date()
    return tuple(
        today - timedelta(days=ago) for ago in reversed(range(TRANSACTION_WINDOW.days))
    )


async def read_nfl_transactions(
    client: PageClient, *, now: datetime, max_age: float = TRANSACTIONS_MAX_AGE
) -> NflTransactions:
    """The entries ESPN filed in the window ending on the filing day `now`
    falls in."""
    days = transaction_days(now)
    page = await client.get_page(
        operation="read_nfl_transactions",
        dataset=NFL_TRANSACTIONS,
        url=f"{SITE}/transactions?dates={days[0]:%Y%m%d}-{days[-1]:%Y%m%d}&limit={_PAGE}",
        max_age=max_age,
    )
    return NflTransactions(items=parse_nfl_transactions(page.text), age=page.age)
