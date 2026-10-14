"""Transaction readings that would lose a move or misdate one."""

from datetime import UTC, date, datetime

import anyio
import httpx
import pytest
import site_fixtures as fixtures
from fantasy_data import (
    NflTransaction,
    PageClient,
    SourceUnavailableError,
    parse_nfl_transactions,
    read_nfl_transactions,
)


def test_an_entry_keeps_its_club_its_day_and_espn_s_own_words() -> None:
    (browns,) = parse_nfl_transactions(fixtures.transactions(fixtures.BROWNS))

    assert browns == NflTransaction(
        day=date(2026, 10, 13),
        club_id=5,
        club="CLE",
        description=fixtures.BROWNS["description"],
    )


def test_the_read_asks_for_the_seven_filing_days_ending_today() -> None:
    """An evening in the East is already tomorrow in UTC and still today on
    ESPN's calendar, which is the one its entries are dated in."""
    asked: list[httpx.URL] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url)
        return httpx.Response(200, text=fixtures.transactions(fixtures.BROWNS))

    client = PageClient(httpx.AsyncClient(transport=httpx.MockTransport(answer)))
    sunday_night = datetime(2026, 10, 19, 1, 0, tzinfo=UTC)

    anyio.run(lambda: read_nfl_transactions(client, now=sunday_night))

    (url,) = asked
    assert url.params["dates"] == "20261012-20261018"


def test_an_entry_shaped_unexpectedly_is_dropped_rather_than_the_feed() -> None:
    teamless = dict(fixtures.CHIEFS)
    del teamless["team"]

    kept = parse_nfl_transactions(fixtures.transactions(teamless, fixtures.BROWNS))

    assert [move.club for move in kept] == ["CLE"]


@pytest.mark.parametrize("body", ["<html>Access Denied</html>", '{"status": "x"}'])
def test_a_body_that_is_not_the_feed_is_a_source_failure(body: str) -> None:
    """The browser identity is refused with an HTML page, which must not read
    as a quiet week."""
    with pytest.raises(SourceUnavailableError):
        parse_nfl_transactions(body)
