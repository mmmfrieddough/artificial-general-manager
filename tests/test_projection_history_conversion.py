"""The conversion losing or misdating a change, keeping one twice where the
installation's own reads begin, or writing a file the history cannot read, none
of which anything would notice once the standalone recorder had stopped."""

import importlib.util
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from fantasy_state import (
    REST_OF_SEASON,
    SEASON,
    TEMPLATE,
    WEEK,
    Fact,
    PlayerChange,
    ProjectionChange,
    SourceState,
    open_history_store,
)
from fantasy_state.history import TABLES

CONVERT = Path(__file__).parent.parent / "tools" / "projection-history" / "convert.py"
YEAR = 2026

STANDALONE = """
CREATE TABLE polls (polled_at REAL NOT NULL, season INTEGER NOT NULL,
    scoring_period INTEGER NOT NULL, players INTEGER NOT NULL);
CREATE TABLE projections (seen_at REAL NOT NULL, season INTEGER NOT NULL,
    scoring_period INTEGER NOT NULL, player_id INTEGER NOT NULL, points REAL,
    pro_team_id INTEGER, stats TEXT);
CREATE TABLE statuses (seen_at REAL NOT NULL, season INTEGER NOT NULL,
    player_id INTEGER NOT NULL, injury_status TEXT);
CREATE TABLE ratings (seen_at REAL NOT NULL, season INTEGER NOT NULL,
    scoring_period INTEGER NOT NULL, ratings TEXT NOT NULL);
"""
"""The standalone projection recorder's tables."""


@pytest.fixture(scope="module")
def convert() -> ModuleType:
    spec = importlib.util.spec_from_file_location("convert", CONVERT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Dataclasses look their module up by name while they are built.
    sys.modules["convert"] = module
    spec.loader.exec_module(module)
    return module


def standalone(path: Path) -> Path:
    """Four polls: the first before statuses were recorded, the second where
    they begin, and two run back to back, the second moving a player's team."""
    polls = [
        *(
            (1000.0 + i / 2, YEAR, period, 900)
            for i, period in enumerate([3, 4, -1, 0])
        ),
        *(
            (1300.0 + i / 2, YEAR, period, 901)
            for i, period in enumerate([3, 4, -1, 0])
        ),
        (1600.0, YEAR, 3, 902),
        (1600.4, YEAR, 3, 902),
    ]
    projections = [
        (1000.0, YEAR, 3, 10, 12.5, 7, '{"53":4.0}'),
        # Points without a stat line, as the record's first hours kept them.
        (1000.5, YEAR, 4, 10, 9.0, 7, None),
        (1001.0, YEAR, -1, 11, 150.0, 22, '{"53":70.0}'),
        (1001.5, YEAR, 0, 11, 80.0, 22, '{"53":40.0}'),
        # Withdrawn.
        (1300.0, YEAR, 3, 10, None, 7, None),
        (1300.5, YEAR, 4, 10, 9.5, 7, '{"53":3.0}'),
        (1600.4, YEAR, 3, 11, 5.0, 23, '{"53":2.0}'),
    ]
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript(STANDALONE)
        connection.executemany("INSERT INTO polls VALUES (?, ?, ?, ?)", polls)
        connection.executemany(
            "INSERT INTO projections VALUES (?, ?, ?, ?, ?, ?, ?)", projections
        )
        connection.execute(
            "INSERT INTO statuses VALUES (?, ?, ?, ?)", (1302.0, YEAR, 10, "OUT")
        )
        connection.commit()
    return path


def installation(path: Path, *attempts: tuple[float, list[Fact]]) -> Path:
    history = open_history_store(path)
    for at, facts in attempts:
        history.record_attempt(
            source=TEMPLATE,
            started_at=at,
            finished_at=at + 1,
            outcome="read" if facts else "failed",
            failure=None if facts else "transport",
            season=YEAR if facts else None,
            scope={"first_week": 13} if facts else None,
            entries=len(facts) if facts else None,
            facts=facts,
        )
    history.close()
    return path


def rows(path: Path, sql: str) -> list[tuple[Any, ...]]:
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute(sql).fetchall()


def test_the_record_and_the_installations_reads_become_one_history(
    convert: ModuleType, tmp_path: Path
) -> None:
    live = installation(
        tmp_path / "history.sqlite3",
        (
            2000.0,
            [
                # The same line the record last kept, which is no change.
                Fact("projections", (YEAR, 10, WEEK, 4), ('{"53":3.0}',)),
                Fact("projections", (YEAR, 11, WEEK, 3), ('{"53":2.5}',)),
                Fact("players", (YEAR, 10), ("Player 10", 7, 2, "[2]", "OUT", None)),
                # Read with no season or rest-of-season line, which this read
                # kept no row for, though the record last held one of each.
                Fact("players", (YEAR, 11), ("Player 11", 23, 3, "[4]", None, None)),
                Fact("ownership", (YEAR, 10), ('{"percentOwned":50.0}',)),
            ],
        ),
        (2300.0, []),
    )
    out = tmp_path / "converted.sqlite3"

    convert.record(standalone(tmp_path / "record.sqlite3"), live, out, everything=False)
    convert.append(out, live)

    assert rows(
        out, "SELECT id, started_at, finished_at, scope, entries, changed FROM attempts"
    ) == [
        (1, 1000.0, 1001.5, '{"first_week": 3}', 900, 3),
        (2, 1300.0, 1302.0, '{"first_week": 3}', 901, 4),
        (3, 1600.0, 1600.0, '{"first_week": 3}', 902, 0),
        (4, 1600.4, 1600.4, '{"first_week": 3}', 902, 2),
        (5, 2000.0, 2001.0, '{"first_week": 13}', 5, 6),
        (6, 2300.0, 2301.0, None, None, 0),
    ]
    assert rows(out, "PRAGMA user_version") == rows(live, "PRAGMA user_version")
    history = open_history_store(out, readonly=True)
    assert sorted(
        history.projection_changes(season=YEAR, player_ids=[10, 11]),
        key=lambda change: (change.attempt_id, change.player_id, change.split),
    ) == [
        ProjectionChange(10, WEEK, 3, 1, 1001.5, {53: 4.0}),
        ProjectionChange(11, REST_OF_SEASON, None, 1, 1001.5, {53: 40.0}),
        ProjectionChange(11, SEASON, None, 1, 1001.5, {53: 70.0}),
        ProjectionChange(10, WEEK, 3, 2, 1302.0, None),
        ProjectionChange(10, WEEK, 4, 2, 1302.0, {53: 3.0}),
        ProjectionChange(11, WEEK, 3, 4, 1600.4, {53: 2.0}),
        ProjectionChange(11, REST_OF_SEASON, None, 5, 2001.0, None),
        ProjectionChange(11, SEASON, None, 5, 2001.0, None),
        ProjectionChange(11, WEEK, 3, 5, 2001.0, {53: 2.5}),
    ]
    # Nothing about a player is kept before the record kept statuses, since a
    # status unrecorded then is unknown rather than none.
    assert history.player_changes(season=YEAR, player_ids=[10, 11]) == (
        PlayerChange(10, 2, 1302.0, None, "OUT"),
        PlayerChange(11, 2, 1302.0, None, None),
        PlayerChange(11, 4, 1600.4, None, None),
        PlayerChange(10, 5, 2001.0, 2, "OUT"),
        PlayerChange(11, 5, 2001.0, 3, None),
    )
    assert rows(out, "SELECT player_id, pro_team_id FROM players") == [
        (10, 7),
        (11, 22),
        (11, 23),
        (10, 7),
        (11, 23),
    ]
    assert history.sources() == (SourceState(TEMPLATE, 1001.5, 2301.0, 2001.0),)
    history.close()


def test_the_installations_reads_cannot_go_before_the_record(
    convert: ModuleType, tmp_path: Path
) -> None:
    live = installation(
        tmp_path / "history.sqlite3",
        (1500.0, [Fact("projections", (YEAR, 10, WEEK, 3), ('{"53":1.0}',))]),
    )
    out = tmp_path / "converted.sqlite3"
    convert.record(standalone(tmp_path / "record.sqlite3"), live, out, everything=True)

    with pytest.raises(SystemExit, match="starts before"):
        convert.append(out, live)


def test_the_converter_writes_the_historys_own_layout(convert: ModuleType) -> None:
    assert convert.TABLES == TABLES
