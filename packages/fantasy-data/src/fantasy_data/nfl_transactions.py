"""NFL signings, releases, trades and list moves, as ESPN files them.

ESPN files one entry per club per day, in the club's own words, naming each
player with his position. It is not a complete ledger: a move ESPN did not
file is absent, and the entry's day is the only time it carries.
"""

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .transport import PageClient, SourceUnavailableError

NFL_TRANSACTIONS = "nfl-transactions"
"""The cache dataset the feed is held under."""

_FEED = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/transactions"

_PAGE = 1000
"""The most the server returns in one page, and far above the 224 a week of one
entry per club per day can reach."""

_FILING_ZONE = ZoneInfo("America/Los_Angeles")
"""ESPN stamps each entry 07:00Z, which is midnight here, so this is the
calendar its days are counted in."""

TRANSACTION_WINDOW = timedelta(days=7)
"""How far back an entry is still recent: one fantasy week, today included."""

TRANSACTIONS_MAX_AGE = 3600.0
"""Seconds a retrieved feed is reused for. ESPN files entries by day."""


@dataclass(frozen=True, slots=True)
class NflTransaction:
    day: date
    club_id: int
    """ESPN's NFL team id, the same one the fantasy league uses."""
    club: str
    """The NFL abbreviation as ESPN spells it."""
    description: str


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
    try:
        day = datetime.fromisoformat(filed).astimezone(_FILING_ZONE).date()
    except ValueError:
        return None
    return NflTransaction(
        day=day, club_id=int(club_id), club=club, description=description
    )


def parse_nfl_transactions(document: str) -> tuple[NflTransaction, ...]:
    """Every readable entry the feed carried, in its own newest-first order."""
    try:
        entries = json.loads(document).get("transactions")
    except (ValueError, AttributeError):
        entries = None
    if not isinstance(entries, list):
        raise SourceUnavailableError(
            "read_nfl_transactions", "the provider's answer was not the feed"
        )
    return tuple(
        transaction
        for transaction in map(_transaction, entries)
        if transaction is not None
    )


async def read_nfl_transactions(
    client: PageClient, *, now: datetime, max_age: float = TRANSACTIONS_MAX_AGE
) -> NflTransactions:
    """The entries ESPN filed in the window ending on the filing day `now`
    falls in."""
    last = now.astimezone(_FILING_ZONE).date()
    first = last - TRANSACTION_WINDOW + timedelta(days=1)
    page = await client.get_page(
        operation="read_nfl_transactions",
        dataset=NFL_TRANSACTIONS,
        url=f"{_FEED}?dates={first:%Y%m%d}-{last:%Y%m%d}&limit={_PAGE}",
        max_age=max_age,
    )
    return NflTransactions(items=parse_nfl_transactions(page.text), age=page.age)
