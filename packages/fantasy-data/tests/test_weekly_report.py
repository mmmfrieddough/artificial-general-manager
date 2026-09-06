"""Report readings that would pass for a fact about a player's availability."""

from datetime import UTC, datetime

import fixtures
from fantasy_data import (
    InjuryReport,
    ReportState,
    find_players,
    normalized_name,
    parse_weekly_report,
)
from fantasy_state import GameDesignation, PracticeParticipation

OBSERVED = datetime(2026, 9, 13, 16, 0, tzinfo=UTC)


def read(document: str) -> InjuryReport:
    return parse_weekly_report(document, season=2026, week=2, observed_at=OBSERVED)


def test_a_page_carrying_no_filing_is_unknown_rather_than_an_empty_report() -> None:
    report = read(fixtures.SCAFFOLD_ONLY)
    assert report.state is ReportState.NOT_PUBLISHED
    assert report.rows == ()
    assert report.teams_awaited == ("Cowboys", "Eagles")


def test_a_page_that_is_not_the_report_is_unreadable_rather_than_unpublished() -> None:
    assert read(fixtures.NOT_THE_REPORT).state is ReportState.UNREADABLE


def test_a_club_with_no_filing_does_not_take_the_next_club_rows() -> None:
    report = read(fixtures.PARTIALLY_PUBLISHED)
    assert report.state is ReportState.PUBLISHED
    assert report.teams_awaited == ("Cowboys",)
    assert {row.team for row in report.rows} == {"Eagles"}


def test_a_blank_game_status_is_no_designation_rather_than_an_unknown_one() -> None:
    report = read(fixtures.PUBLISHED)
    diggs = next(row for row in report.rows if row.player_name == "Trevon Diggs")
    assert diggs.designation is GameDesignation.NONE
    assert diggs.participation is PracticeParticipation.FULL
    assert diggs.injury is None


def test_a_blank_practice_status_is_unknown_and_keeps_the_designation() -> None:
    report = read(fixtures.PUBLISHED)
    smith = next(row for row in report.rows if row.player_name == "DeVonta Smith")
    assert smith.participation is PracticeParticipation.UNKNOWN
    assert smith.designation is GameDesignation.DOUBTFUL


def test_a_non_injury_reason_stays_in_the_reason_it_was_published_in() -> None:
    report = read(fixtures.PUBLISHED)
    brown = next(row for row in report.rows if row.player_name == "A.J. Brown")
    assert brown.designation is GameDesignation.OUT
    assert brown.injury == "Not injury related - personal matter"
    assert brown.source_key == "aj-brown"


def test_every_row_carries_the_week_it_was_published_for() -> None:
    report = read(fixtures.PUBLISHED)
    assert {(row.season, row.week) for row in report.rows} == {(2026, 2)}


def test_a_suffix_or_an_accent_does_not_hide_a_player() -> None:
    assert normalized_name("Marvin Harrison Jr.") == normalized_name("Marvin Harrison")
    assert normalized_name("José Álvarez") == "jose alvarez"


def test_a_surname_alone_is_not_a_match() -> None:
    assert normalized_name("Diggs") != normalized_name("Trevon Diggs")


def test_a_player_the_clubs_did_not_report_comes_back_absent_not_healthy() -> None:
    selection = find_players(read(fixtures.PUBLISHED), ["Dak Prescott"])
    assert selection.rows == ()
    assert selection.absent == ("Dak Prescott",)


def test_an_unpublished_page_reports_every_player_asked_for_as_absent() -> None:
    selection = find_players(read(fixtures.SCAFFOLD_ONLY), ["CeeDee Lamb"])
    assert selection.absent == ("CeeDee Lamb",)


def test_two_players_of_one_name_are_never_resolved_to_one() -> None:
    collision = fixtures.page(
        fixtures.club(
            "Colts",
            fixtures.row(
                player="Jaylon Jones",
                slug="jaylon-jones",
                position="CB",
                injury="Hamstring",
                practice="Did Not Participate In Practice",
                game="Out",
            ),
        )
        + fixtures.club(
            "Giants",
            fixtures.row(
                player="Jaylon Jones",
                slug="jaylon-jones-2",
                position="CB",
                injury="",
                practice="Full Participation in Practice",
                game="",
            ),
        )
    )
    selection = find_players(read(collision), ["Jaylon Jones"])
    assert selection.rows == ()
    assert selection.ambiguous == ("Jaylon Jones",)


def test_a_table_that_is_not_a_club_filing_does_not_land_under_the_last_club() -> None:
    stray = fixtures.page(
        fixtures.club("Cowboys", fixtures.LAMB)
        + "<table><tbody><tr><td>a</td><td>b</td><td>c</td><td>d</td><td>e</td>"
        "</tr></tbody></table>" + fixtures.club("Eagles", fixtures.BROWN)
    )
    report = read(stray)
    assert [(row.team, row.player_name) for row in report.rows] == [
        ("Cowboys", "CeeDee Lamb"),
        ("Eagles", "A.J. Brown"),
    ]


def test_a_table_nested_in_a_row_does_not_discard_the_rows_after_it() -> None:
    nested = fixtures.page(
        fixtures.club(
            "Cowboys",
            "<tr><td><table><tr><td>x</td></tr></table>"
            '<a href="/players/ceedee-lamb/">CeeDee Lamb</a></td>'
            "<td>WR</td><td>Ankle</td><td>Full Participation in Practice</td>"
            "<td></td></tr>",
            fixtures.DIGGS,
        )
    )
    assert [row.player_name for row in read(nested).rows] == [
        "CeeDee Lamb",
        "Trevon Diggs",
    ]


def test_a_name_written_with_initials_matches_one_written_without() -> None:
    assert normalized_name("D.K. Metcalf") == normalized_name("DK Metcalf")
    assert normalized_name("Ja'Marr Chase") == normalized_name("JaMarr Chase")


def test_a_value_split_across_elements_keeps_its_word_boundary() -> None:
    split = fixtures.page(
        fixtures.club(
            "Packers",
            '<tr><td><a href="/players/josh-jacobs/"><span>Josh</span>'
            "<span>Jacobs</span></a></td><td>RB</td><td>Knee<br>Ankle</td>"
            "<td>Limited Participation in Practice</td><td>Questionable</td></tr>",
        )
    )
    row = read(split).rows[0]
    assert row.player_name == "Josh Jacobs"
    assert row.injury == "Knee Ankle"


def test_asking_for_one_player_twice_reports_him_once() -> None:
    selection = find_players(read(fixtures.PUBLISHED), ["CeeDee Lamb", "CeeDee Lamb"])
    assert [row.player_name for row in selection.rows] == ["CeeDee Lamb"]
