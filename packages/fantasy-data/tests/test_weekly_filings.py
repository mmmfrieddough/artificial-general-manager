"""A page kept word for word that drifts from what it printed, or keeps another
week's filings under this one's, reads like a right record until it is used."""

import fixtures
from fantasy_data import ReportState, WeeklyFilings, parse_weekly_filings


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
