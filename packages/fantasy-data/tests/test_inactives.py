"""Article readings that would pass for a fact about who is playing."""

from datetime import UTC, datetime

import inactive_fixtures as fixtures
import pytest
from fantasy_data import (
    InactiveReport,
    InactiveState,
    current_state,
    games_for,
    parse_inactives,
    parse_index,
)
from fantasy_state import AvailabilityAuthority

OBSERVED = datetime(2026, 1, 4, 18, 0, tzinfo=UTC)


def read(document: str) -> InactiveReport:
    return parse_inactives(document, observed_at=OBSERVED)


def test_an_article_listing_nobody_is_unknown_rather_than_everybody_playing() -> None:
    report = read(fixtures.NOBODY_LISTED)
    assert report.state is InactiveState.NOT_PUBLISHED
    assert report.players == ()
    assert [(game.away, game.home) for game in report.games] == [("TEN", "JAX")]


def test_a_page_that_is_not_an_article_is_unreadable_rather_than_unpublished() -> None:
    assert read(fixtures.NOT_AN_ARTICLE).state is InactiveState.UNREADABLE


def test_nothing_published_is_unknown_rather_than_an_article_listing_nobody() -> None:
    """The ordinary state outside the ninety minutes before a kickoff, and the
    one a caller must not read as everybody being available."""
    assert current_state(()) is InactiveState.NOT_PUBLISHED
    assert current_state((read(fixtures.PUBLISHED),)) is InactiveState.PUBLISHED


def test_the_fixture_strip_is_not_read_as_games_the_article_listed() -> None:
    """Its addresses are shaped like the article's own, and reading them would
    scope inactives to a game nobody filed for."""
    report = read(fixtures.PUBLISHED)
    assert (2026, 3) not in {(game.season, game.week) for game in report.games}
    assert len(report.games) == 2


def test_a_heading_naming_neither_club_ends_the_club_it_follows() -> None:
    report = read(fixtures.STRAY_HEADING)
    assert [player.player_name for player in report.players] == [
        "Amani Hooker",
        "Keith Taylor",
    ]


@pytest.mark.parametrize(
    "earlier",
    ["panthers-at-buccaneers-2026-reg-12", "cowboys-at-giants-2026-reg-12"],
)
def test_an_earlier_games_address_in_the_header_does_not_hide_the_game(
    earlier: str,
) -> None:
    report = read(fixtures.earlier_game_in_header(earlier))
    assert report.state is InactiveState.PUBLISHED
    assert [
        (game.season, game.week, game.away, game.home) for game in report.games
    ] == [(2026, 13, "DAL", "SEA")]
    assert [(player.club, player.player_name) for player in report.players] == [
        ("DAL", "KaVontae Turpin"),
        ("DAL", "Jake Ferguson"),
        ("SEA", "Jadarian Price"),
    ]


def test_a_player_listed_in_two_roles_is_kept() -> None:
    players = read(
        fixtures.earlier_game_in_header("panthers-at-buccaneers-2026-reg-12")
    ).players
    assert ("WR/KR", "KaVontae Turpin") in {
        (player.position, player.player_name) for player in players
    }


def test_the_page_after_the_article_is_not_read_as_the_last_clubs_list() -> None:
    assert read(fixtures.PAGE_AFTER_ARTICLE).players == read(fixtures.PUBLISHED).players


def test_a_list_filed_as_one_item_is_read_a_player_per_line() -> None:
    report = read(fixtures.ONE_ITEM_PER_CLUB)
    assert [(player.position, player.player_name) for player in report.players] == [
        ("S", "Amani Hooker"),
        ("LB", "Arden Key"),
    ]


def test_a_club_is_recorded_under_the_spelling_espn_uses() -> None:
    """The article spells three clubs its own way, and a club ESPN does not use
    joins to nobody."""
    game = read(fixtures.PUBLISHED).games[1]
    assert (game.away, game.home) == ("ARI", "LAR")
    assert {player.club for player in game.listed} == {"ARI", "LAR"}


def test_a_list_item_that_is_not_a_player_is_dropped() -> None:
    """Each game carries a venue and a kickoff in the same kind of list."""
    assert all(player.position.isupper() for player in read(fixtures.PUBLISHED).players)
    assert len(read(fixtures.PUBLISHED).players) == 5


def test_a_fact_is_attributed_to_the_game_day_authority() -> None:
    source = read(fixtures.PUBLISHED).players[0].source
    assert source.authority is AvailabilityAuthority.OFFICIAL_GAME_DAY


def test_an_earlier_weeks_article_does_not_speak_for_a_later_game() -> None:
    reports = [read(fixtures.PUBLISHED), read(fixtures.LATER_WEEK)]
    week_one = games_for(reports, season=2026, week=1)
    assert [(game.away, game.home) for game in week_one] == [("DAL", "NYG")]
    assert "Amani Hooker" not in {
        player.player_name for game in week_one for player in game.listed
    }


def test_the_index_lists_inactive_articles_newest_first() -> None:
    published = parse_index(fixtures.INDEX)
    assert [one.url.rsplit("/", 1)[-1].split("-")[0] for one in published] == [
        "nfl",
        "chiefs",
    ]
    assert all("inactives" in one.url for one in published)


def test_an_index_that_does_not_parse_names_nothing_rather_than_raising() -> None:
    assert parse_index(fixtures.MALFORMED_INDEX) == ()
