"""Report readings that would pass for a fact about a player's availability."""

from datetime import UTC, datetime

import fixtures
from fantasy_data import (
    InjuryReport,
    ReportState,
    find_players,
    parse_weekly_report,
)
from fantasy_engine import Evidence, Identity
from fantasy_state import GameDesignation, PracticeParticipation

OBSERVED = datetime(2026, 9, 13, 16, 0, tzinfo=UTC)

LAMB = Identity(name="CeeDee Lamb", club="DAL", position="WR")


def read(document: str) -> InjuryReport:
    return parse_weekly_report(document, season=2026, week=2, observed_at=OBSERVED)


def test_a_page_carrying_no_filing_is_unknown_rather_than_an_empty_report() -> None:
    report = read(fixtures.SCAFFOLD_ONLY)
    assert report.state is ReportState.NOT_PUBLISHED
    assert report.rows == ()
    assert report.teams_awaited == ("DAL", "PHI")


def test_a_page_that_is_not_the_report_is_unreadable_rather_than_unpublished() -> None:
    assert read(fixtures.NOT_THE_REPORT).state is ReportState.UNREADABLE


def test_the_previous_week_served_at_this_week_address_is_not_this_week() -> None:
    report = read(fixtures.LAST_WEEK)
    assert report.state is ReportState.NOT_PUBLISHED
    assert report.rows == ()
    assert report.teams_awaited == ()
    assert find_players(report, [LAMB]).absent == ("CeeDee Lamb",)


def test_a_report_whose_header_names_no_week_is_unreadable() -> None:
    headless = fixtures.PUBLISHED.replace("WEEK 2", "")
    report = read(headless)
    assert report.state is ReportState.UNREADABLE
    assert report.rows == ()


def test_a_club_with_no_filing_does_not_take_the_next_club_rows() -> None:
    report = read(fixtures.PARTIALLY_PUBLISHED)
    assert report.state is ReportState.PUBLISHED
    assert report.teams_awaited == ("DAL",)
    assert {row.team for row in report.rows} == {"PHI"}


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


def test_a_player_the_clubs_did_not_report_comes_back_absent_not_healthy() -> None:
    selection = find_players(
        read(fixtures.PUBLISHED), [Identity("Dak Prescott", "DAL", "QB")]
    )
    assert selection.matched == ()
    assert selection.absent == ("Dak Prescott",)


def test_an_unpublished_page_reports_every_player_asked_for_as_absent() -> None:
    selection = find_players(read(fixtures.SCAFFOLD_ONLY), [LAMB])
    assert selection.absent == ("CeeDee Lamb",)


def test_a_club_is_recorded_under_the_abbreviation_the_strip_paired_with_it() -> None:
    report = read(fixtures.PUBLISHED)
    assert {row.team for row in report.rows} == {"DAL", "PHI", "ARI", "KC"}


def test_a_heading_the_strip_never_named_is_no_evidence_against_a_player() -> None:
    # The nickname the page falls back to cannot agree with any ESPN
    # abbreviation, and scoring that as a disagreement would let one further
    # position mismatch refuse a real row.
    unpaired = fixtures.page(fixtures.club("Cowboys", fixtures.LAMB))
    report = read(unpaired)
    selection = find_players(report, [Identity("CeeDee Lamb", "DAL", "TE")])

    assert [row.team for row in report.rows] == ["Cowboys"]
    assert selection.matched[0].corroborated.club is Evidence.UNKNOWN


def test_a_strip_that_never_closes_does_not_swallow_the_rows_beneath_it() -> None:
    # The provider's markup is expected to move, and a capture buffer left
    # open would read a filing as part of a club name.
    unclosed = fixtures.page(
        '<div class="nfl-c-matchup-strip"><p>'
        '<span class="nfl-c-matchup-strip__team-abbreviation"> DAL </span>'
        '<span class="nfl-c-matchup-strip__team-fullname"> Cowboys </span></p></div>'
        + fixtures.club("Cowboys", fixtures.LAMB)
    )
    assert [row.player_name for row in read(unclosed).rows] == ["CeeDee Lamb"]


def test_a_second_player_of_the_same_name_is_answered_rather_than_dropped() -> None:
    # Collapsing the two on the name alone would lose the one the report
    # actually carries, which is the failure the corroborators exist to avoid.
    selection = find_players(
        read(fixtures.PUBLISHED),
        [Identity("Chris Jones", "MIN", "WR"), Identity("Chris Jones", "KC", "DT")],
    )

    assert [match.row.team for match in selection.matched] == ["KC"]
    assert selection.contradicted == ("Chris Jones",)


def test_a_player_reported_by_his_own_club_is_joined_on_every_attribute() -> None:
    selection = find_players(read(fixtures.PUBLISHED), [LAMB])
    match = selection.matched[0]

    assert match.row.player_name == "CeeDee Lamb"
    assert match.corroborated.disagreed == ()


def test_a_club_this_provider_spells_differently_still_agrees() -> None:
    selection = find_players(
        read(fixtures.PUBLISHED), [Identity("Marvin Harrison", "ARI", "WR")]
    )
    match = selection.matched[0]

    assert (match.row.team, match.corroborated.disagreed) == ("ARI", ())


def test_a_traded_player_is_still_reported_and_says_the_club_disagreed() -> None:
    selection = find_players(
        read(fixtures.PUBLISHED), [Identity("CeeDee Lamb", "PHI", "WR")]
    )
    match = selection.matched[0]

    assert match.row.designation is GameDesignation.QUESTIONABLE
    assert match.corroborated.disagreed == ("club",)


def test_a_defensive_player_of_the_same_name_is_refused_rather_than_reported() -> None:
    selection = find_players(
        read(fixtures.PUBLISHED), [Identity("Chris Jones", "MIN", "WR")]
    )

    assert selection.matched == ()
    assert selection.contradicted == ("Chris Jones",)
    assert selection.absent == ()


def test_two_players_of_one_name_are_never_resolved_to_one() -> None:
    collision = fixtures.page(
        fixtures.strip(("IND", "Colts"), ("NYG", "Giants"))
        + fixtures.club(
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
    selection = find_players(read(collision), [Identity("Jaylon Jones", "LV", "CB")])
    assert selection.matched == ()
    assert selection.ambiguous == ("Jaylon Jones",)


def test_a_table_that_is_not_a_club_filing_does_not_land_under_the_last_club() -> None:
    stray = fixtures.page(
        fixtures.DALLAS_PHILADELPHIA
        + fixtures.club("Cowboys", fixtures.LAMB)
        + "<table><tbody><tr><td>a</td><td>b</td><td>c</td><td>d</td><td>e</td>"
        "</tr></tbody></table>" + fixtures.club("Eagles", fixtures.BROWN)
    )
    report = read(stray)
    assert [(row.team, row.player_name) for row in report.rows] == [
        ("DAL", "CeeDee Lamb"),
        ("PHI", "A.J. Brown"),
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
    selection = find_players(read(fixtures.PUBLISHED), [LAMB, LAMB])
    assert [match.row.player_name for match in selection.matched] == ["CeeDee Lamb"]
