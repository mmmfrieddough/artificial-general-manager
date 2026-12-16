"""What a league's cursor keeps across the restart that is the point of it."""

from pathlib import Path

from fantasy_state import Cursor, open_event_cursors

LEAGUE = {"season": 2026, "league_id": 12345}


def test_a_league_nothing_has_delivered_for_has_no_cursor(tmp_path: Path) -> None:
    cursors = open_event_cursors(tmp_path / "durable.sqlite3")

    assert cursors.cursor(**LEAGUE) is None


def test_a_cursor_survives_reopening_the_file_where_it_was_last_advanced(
    tmp_path: Path,
) -> None:
    path = tmp_path / "durable.sqlite3"
    first = open_event_cursors(path)
    first.advance(**LEAGUE, cursor=Cursor(7, 1.0))
    first.advance(**LEAGUE, cursor=Cursor(9, 2.0))
    first.close()

    assert open_event_cursors(path).cursor(**LEAGUE) == Cursor(9, 2.0)


def test_each_league_and_season_keeps_a_cursor_of_its_own(tmp_path: Path) -> None:
    # A league bound in its place would otherwise start where this one left
    # off, and announce whatever its first read kept.
    cursors = open_event_cursors(tmp_path / "durable.sqlite3")

    cursors.advance(**LEAGUE, cursor=Cursor(9, 2.0))

    assert cursors.cursor(season=2026, league_id=54321) is None
    assert cursors.cursor(season=2027, league_id=12345) is None
