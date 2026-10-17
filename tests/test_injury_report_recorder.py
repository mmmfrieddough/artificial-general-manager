"""The injury report recorder keeping every change to the page and nothing else,
which nothing would notice until the analysis ran on it."""

import importlib.util
import sqlite3
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

RECORDER = (
    Path(__file__).parent.parent / "tools" / "injury-report-recorder" / "recorder.py"
)
WEEK = {"season": 2026, "week": 7}
SERVED = (
    '<select><option value="/injuries/league/2026/reg{week}" selected>WEEK</option>'
)
STRIP = (
    '<span class="nfl-c-matchup-strip__team-abbreviation"> {abbreviation} </span>'
    ' <a class="nfl-c-matchup-strip__team-fullname" href="/teams/x/"> {nickname} </a>'
)
HEADING = '<div class="d3-o-section-sub-title"><span>{nickname}</span></div>'
ROW = (
    '<tr><td scope="row"><a href="/players/{slug}/"> {player} </a></td>'
    "<td>RB</td><td>{injury}</td><td>{practice}</td><td>{designation}</td></tr>"
)


@pytest.fixture(scope="module")
def recorder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("injury_recorder", RECORDER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def page(week: int, filed: dict[str, list[dict[str, str]]]) -> str:
    """A page whose game pairs the Seahawks with the Broncos, under which only
    the clubs in `filed` have a table."""
    units = [
        SERVED.format(week=week),
        '<div class="nfl-o-injury-report__wrap">',
        '<div class="nfl-c-matchup-strip__game">',
        STRIP.format(abbreviation="SEA", nickname="Seahawks"),
        STRIP.format(abbreviation="DEN", nickname="Broncos"),
        "</div>",
    ]
    for nickname in ("Seahawks", "Broncos"):
        units.append(HEADING.format(nickname=nickname))
        if nickname in filed:
            units.append("<table><thead><tr><th>Player</th></tr></thead><tbody>")
            units.extend(ROW.format(**row) for row in filed[nickname])
            units.append("</tbody></table>")
    return "".join(units)


def charbonnet(**changes: str) -> dict[str, str]:
    return {
        "slug": "zach-charbonnet",
        "player": "Zach Charbonnet",
        "injury": "Knee",
        "practice": "Did Not Participate In Practice",
        "designation": "",
        **changes,
    }


def entries(path: Path) -> list[tuple[Any, ...]]:
    with sqlite3.connect(path) as connection:
        return connection.execute(
            "SELECT seen_at, club, slug, practice, designation, listed"
            " FROM entries ORDER BY rowid"
        ).fetchall()


def test_a_club_is_reported_only_under_its_own_heading(recorder: ModuleType) -> None:
    parsed = recorder.parse(page(7, {"Broncos": [charbonnet()]}))
    assert parsed.served == "/injuries/league/2026/reg7"
    assert (parsed.games, parsed.tables, parsed.awaited) == (1, 1, ("SEA",))
    assert parsed.rows == {
        ("DEN", "zach-charbonnet"): (
            "Zach Charbonnet",
            "zach-charbonnet",
            ("RB", "Knee", "Did Not Participate In Practice", ""),
        )
    }


def test_keeps_a_row_only_where_the_page_changed(
    recorder: ModuleType, tmp_path: Path
) -> None:
    path = tmp_path / "log.sqlite3"
    log = recorder.Recorder(str(path))
    filed = {"Seahawks": [charbonnet()]}
    assert log.record(**WEEK, page=recorder.parse(page(7, filed)), at=1.0) == 1
    assert log.record(**WEEK, page=recorder.parse(page(7, filed)), at=2.0) == 0
    limited = {"Seahawks": [charbonnet(practice="Limited Participation in Practice")]}
    assert log.record(**WEEK, page=recorder.parse(page(7, limited)), at=3.0) == 1
    assert log.record(**WEEK, page=recorder.parse(page(7, {})), at=4.0) == 1
    log.close()

    assert entries(path) == [
        (1.0, "SEA", "zach-charbonnet", "Did Not Participate In Practice", "", 1),
        (3.0, "SEA", "zach-charbonnet", "Limited Participation in Practice", "", 1),
        (4.0, "SEA", "zach-charbonnet", None, None, 0),
    ]


def test_another_weeks_page_says_nothing_about_this_one(
    recorder: ModuleType, tmp_path: Path
) -> None:
    path = tmp_path / "log.sqlite3"
    log = recorder.Recorder(str(path))
    filed = {"Seahawks": [charbonnet()]}
    assert log.record(**WEEK, page=recorder.parse(page(7, filed)), at=1.0) == 1
    assert log.record(**WEEK, page=recorder.parse(page(6, {})), at=2.0) == 0
    assert log.record(**WEEK, page=recorder.parse("<html></html>"), at=3.0) == 0
    log.close()

    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT polled_at, served FROM polls ORDER BY rowid"
        ).fetchall() == [
            (1.0, "/injuries/league/2026/reg7"),
            (2.0, "/injuries/league/2026/reg6"),
            (3.0, None),
        ]
    assert len(entries(path)) == 1


def test_a_restart_compares_against_what_was_kept(
    recorder: ModuleType, tmp_path: Path
) -> None:
    path = tmp_path / "log.sqlite3"
    filed = {"Seahawks": [charbonnet()]}
    first = recorder.Recorder(str(path))
    first.record(**WEEK, page=recorder.parse(page(7, filed)), at=1.0)
    first.record(**WEEK, page=recorder.parse(page(7, {})), at=2.0)
    first.close()

    second = recorder.Recorder(str(path))
    assert second.record(**WEEK, page=recorder.parse(page(7, {})), at=3.0) == 0
    assert second.record(**WEEK, page=recorder.parse(page(7, filed)), at=4.0) == 1
    second.close()

    assert [row[0] for row in entries(path)] == [1.0, 2.0, 4.0]


def test_reads_the_weeks_kicking_off_within_the_lookahead(
    recorder: ModuleType,
) -> None:
    day = 86400

    def game(week: int, kickoff: float, tbd: bool = False) -> dict[str, Any]:
        return {
            "scoringPeriodId": week,
            "date": kickoff * 1000,
            "startTimeTBD": tbd,
        }

    schedule = {
        "settings": {
            "proTeams": [
                {
                    "proGamesByScoringPeriod": {
                        "6": [game(6, -day)],
                        "7": [game(7, 3 * day)],
                        "8": [game(8, 5 * day)],
                    }
                },
                {"proGamesByScoringPeriod": {"9": [game(9, day, tbd=True)]}},
                {},
            ]
        }
    }
    assert recorder.weeks_ahead(schedule, 0.0) == [7]
