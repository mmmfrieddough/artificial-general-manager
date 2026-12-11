"""A page kept word for word that drifts from what it printed, or keeps another
week's filings under this one's, reads like a right record until it is used."""

import anyio
import fixtures
import httpx
import pytest
from fantasy_data import (
    PageClient,
    ReportState,
    WeeklyFilings,
    parse_weekly_filings,
    read_weekly_filings,
)


def read(document: str) -> WeeklyFilings:
    return parse_weekly_filings(document, season=2026, week=2)


def test_each_club_s_rows_are_kept_as_printed_under_the_page_s_own_club() -> None:
    filings = read(fixtures.PUBLISHED)

    assert filings.state is ReportState.PUBLISHED
    assert filings.clubs == {
        "DAL": {
            "trevon-diggs": (
                "Trevon Diggs",
                "CB",
                "",
                "Full Participation in Practice",
                "",
            ),
            "ceedee-lamb": (
                "CeeDee Lamb",
                "WR",
                "Ankle",
                "Limited Participation in Practice",
                "Questionable",
            ),
        },
        "PHI": {
            "aj-brown": (
                "A.J. Brown",
                "WR",
                "Not injury related - personal matter",
                "Did Not Participate In Practice",
                "Out",
            ),
            "devonta-smith": ("DeVonta Smith", "WR", "Knee", "", "Doubtful"),
        },
        # The page's own spelling, which ESPN writes ARI.
        "AZ": {
            "marvin-harrison-jr": (
                "Marvin Harrison Jr.",
                "WR",
                "Concussion",
                "Did Not Participate In Practice",
                "Out",
            )
        },
        "KC": {
            "chris-jones": (
                "Chris Jones",
                "DT",
                "Calf",
                "Limited Participation in Practice",
                "Questionable",
            )
        },
    }


def test_a_club_yet_to_file_differs_from_one_that_filed_nobody() -> None:
    filings = read(
        fixtures.page(
            fixtures.DALLAS_PHILADELPHIA
            + fixtures.awaited("Cowboys")
            + fixtures.club("Eagles")
        )
    )

    assert filings.state is ReportState.PUBLISHED
    assert filings.clubs == {"DAL": None, "PHI": {}}


def test_a_page_where_nobody_has_filed_still_names_every_club() -> None:
    filings = read(fixtures.SCAFFOLD_ONLY)

    assert filings.state is ReportState.NOT_PUBLISHED
    assert filings.clubs == {"DAL": None, "PHI": None}


def test_the_previous_week_served_at_this_week_s_address_keeps_no_club() -> None:
    filings = read(fixtures.LAST_WEEK)

    assert filings.state is ReportState.NOT_PUBLISHED
    assert filings.clubs == {}


def test_a_row_with_no_profile_is_kept_under_the_player_s_name() -> None:
    unlinked = fixtures.LAMB.replace(
        '<a href="/players/ceedee-lamb/"', "<span"
    ).replace("</a>", "</span>")
    filings = read(
        fixtures.page(fixtures.DALLAS_PHILADELPHIA + fixtures.club("Cowboys", unlinked))
    )

    dallas = filings.clubs["DAL"]
    assert dallas is not None
    assert list(dallas) == ["CeeDee Lamb"]


@pytest.mark.parametrize(
    "changed",
    [
        # The selector naming the week in a form the address check never saw.
        fixtures.PUBLISHED.replace(
            '"/injuries/league/2026/reg2"',
            '"https://www.nfl.com/injuries/league/2026/reg2"',
        ),
        # A column added to every row.
        fixtures.PUBLISHED.replace("</td></tr>", "</td><td>Week 2</td></tr>"),
        # The club headings renamed, so none is found.
        fixtures.PUBLISHED.replace("d3-o-section-sub-title", "club-title"),
    ],
    ids=["selector", "column", "headings"],
)
def test_a_page_that_changed_shape_is_unreadable_rather_than_unfiled(
    changed: str,
) -> None:
    """Read as a week nobody filed, or a club with no rows, it would stand as
    one in the record until the page changed back."""
    filings = read(changed)

    assert filings.state is ReportState.UNREADABLE
    assert filings.clubs == {}


def test_a_heading_no_strip_pairs_is_unreadable_rather_than_kept_by_nickname() -> None:
    """Kept under its nickname, one club's filings would split between two
    names whenever the pairing came and went."""
    unpaired = fixtures.page(
        fixtures.strip(("DAL", "Dallas Cowboys"))
        + fixtures.club("Cowboys", fixtures.LAMB)
    )

    assert read(unpaired).state is ReportState.UNREADABLE


@pytest.mark.parametrize(
    ("location", "state"),
    [
        ("/injuries/league/2026/reg1", ReportState.NOT_PUBLISHED),
        ("/injuries/league/2026/reg2", ReportState.UNREADABLE),
        ("/", ReportState.UNREADABLE),
    ],
)
def test_a_redirect_is_a_week_not_reached_only_when_it_leads_to_another_week(
    location: str, state: ReportState
) -> None:
    asked: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(302, headers={"Location": location})

    client = PageClient(httpx.AsyncClient(transport=httpx.MockTransport(answer)))

    filings = anyio.run(lambda: read_weekly_filings(client, season=2026, week=2))

    assert filings == WeeklyFilings(state, {})
    assert len(asked) == 1
