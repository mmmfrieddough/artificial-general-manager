"""Convert the standalone projection recorder's record into a new file in the
history's format, taking the schema of an existing history file. A row is kept
only where its value differs from the last one kept for its key, as the history
keeps them."""

import argparse
import json
import sqlite3
import sys
from bisect import bisect_right
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TEMPLATE = "template"

COLUMNS = {
    "projections": (("season", "player_id", "split", "week"), ("stats",)),
    "players": (("season", "player_id"), ("pro_team_id", "injury_status")),
}
"""The history's columns the record fills, as each table's key and values, from
`packages/fantasy-state/src/fantasy_state/history.py`. The record kept none of a
player's other details."""

SEASON_PERIOD = -1
REST_OF_SEASON_PERIOD = 0
"""Where the standalone record files the season and rest-of-season projections."""

POLL_GAP = 50.0
"""Seconds between two rows of the standalone record past which they belong to
two polls. One poll's rows span at most 45 seconds, and polls start at least 63
seconds apart. Each poll writes a period once, so a period written again also
starts a poll."""

type Fact = tuple[str, tuple[Any, ...], tuple[Any, ...]]


@dataclass
class Poll:
    started_at: float
    finished_at: float
    season: int
    periods: list[int]
    entries: int
    projections: list[tuple[Any, ...]] = field(default_factory=list)
    statuses: list[tuple[Any, ...]] = field(default_factory=list)


def polls(record: Path) -> list[Poll]:
    """The standalone record's polls, each with the rows it kept."""
    with closing(sqlite3.connect(f"file:{record}?mode=ro", uri=True)) as source:
        rows = source.execute(
            "SELECT polled_at, season, scoring_period, players FROM polls"
            " ORDER BY rowid"
        ).fetchall()
        projections = source.execute(
            "SELECT seen_at, season, scoring_period, player_id, points, pro_team_id,"
            " stats FROM projections ORDER BY rowid"
        ).fetchall()
        statuses = source.execute(
            "SELECT seen_at, season, player_id, injury_status FROM statuses"
            " ORDER BY rowid"
        ).fetchall()
    out: list[Poll] = []
    for at, season, period, players in rows:
        if not out or at - out[-1].finished_at > POLL_GAP or period in out[-1].periods:
            out.append(Poll(at, at, season, [], 0))
        poll = out[-1]
        poll.finished_at = max(poll.finished_at, at)
        poll.periods.append(period)
        poll.entries = max(poll.entries, players)
    starts = [poll.started_at for poll in out]
    for row in projections:
        out[bisect_right(starts, row[0]) - 1].projections.append(row)
    # A poll wrote its statuses after its periods, with no polls row of their own.
    for row in statuses:
        poll = out[bisect_right(starts, row[0]) - 1]
        poll.statuses.append(row)
        poll.finished_at = max(poll.finished_at, row[0])
    return out


def split(period: int) -> tuple[str, int | None]:
    if period == SEASON_PERIOD:
        return "season", None
    if period == REST_OF_SEASON_PERIOD:
        return "rest_of_season", None
    return "week", period


def converted(record: Path) -> Iterator[tuple[tuple[Any, ...], list[Fact]]]:
    """Each poll of the standalone record, as an attempt's started and finished
    times, season, scope and entries, and the facts it gave.

    A projection's points without its stat line, as the record's first hours
    kept them, has nothing the history keeps. Players' rows begin with the first
    poll that recorded injury statuses, since a status unrecorded before then is
    unknown rather than none; from there each carries the NFL team the record
    kept beside his latest projection change and his status."""
    teams: dict[tuple[int, int], int] = {}
    statuses: dict[tuple[int, int], str | None] = {}
    for poll in polls(record):
        facts: list[Fact] = []
        for _, season, period, player_id, points, team, stats in poll.projections:
            if team is not None:
                teams[(season, player_id)] = team
            if points is not None and stats is None:
                continue
            facts.append(("projections", (season, player_id, *split(period)), (stats,)))
        for _, season, player_id, status in poll.statuses:
            statuses[(season, player_id)] = status
        if statuses:
            facts.extend(
                ("players", player, (teams.get(player), statuses.get(player)))
                for player in sorted(teams.keys() | statuses.keys())
            )
        weeks = [period for period in poll.periods if period > 0]
        scope = (
            json.dumps({"first_week": min(weeks)}, sort_keys=True) if weeks else None
        )
        yield (
            (poll.started_at, poll.finished_at, poll.season, scope, poll.entries),
            facts,
        )


def convert(standalone: Path, schema: Path, out: Path) -> None:
    if out.exists():
        sys.exit(f"{out} already exists")
    with closing(sqlite3.connect(f"file:{schema}?mode=ro", uri=True)) as source:
        tables = {
            name
            for (name,) in source.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        statements = [
            sql
            for (sql,) in source.execute(
                "SELECT sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY rowid"
            )
        ]
        version = source.execute("PRAGMA user_version").fetchone()[0]
    missing = {"attempts", *COLUMNS} - tables
    if missing:
        sys.exit(f"{schema} has no {', '.join(sorted(missing))}: not a history")
    connection = sqlite3.connect(out, isolation_level=None)
    for sql in statements:
        connection.execute(sql)
    connection.execute(f"PRAGMA user_version = {version}")
    connection.execute("PRAGMA journal_mode = WAL")
    latest: dict[str, dict[tuple[Any, ...], tuple[Any, ...]]] = {
        table: {} for table in COLUMNS
    }
    with connection:
        connection.execute("BEGIN")
        for attempt, facts in converted(standalone):
            kept: dict[str, list[tuple[Any, ...]]] = {table: [] for table in COLUMNS}
            for table, key, values in facts:
                if latest[table].get(key, (None,) * len(values)) != values:
                    latest[table][key] = values
                    kept[table].append((*key, *values))
            attempt_id = connection.execute(
                "INSERT INTO attempts (source, started_at, finished_at, outcome,"
                " season, scope, entries, changed)"
                " VALUES (?, ?, ?, 'read', ?, ?, ?, ?)",
                (TEMPLATE, *attempt, sum(map(len, kept.values()))),
            ).lastrowid
            for table, rows in kept.items():
                columns = ("attempt_id", *COLUMNS[table][0], *COLUMNS[table][1])
                connection.executemany(
                    f"INSERT INTO {table} ({', '.join(columns)})"
                    f" VALUES ({', '.join('?' * len(columns))})",
                    [(attempt_id, *row) for row in rows],
                )
    count, start, end = connection.execute(
        "SELECT COUNT(*), MIN(started_at), MAX(finished_at) FROM attempts"
    ).fetchone()
    connection.close()
    print(f"{out}: {count} attempts from the standalone record, {start} to {end}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "standalone", type=Path, help="the recorder's projections.sqlite3"
    )
    parser.add_argument("history", type=Path, help="a history whose schema to take")
    parser.add_argument("out", type=Path, help="the new history file")
    args = parser.parse_args()
    convert(args.standalone, args.history, args.out)


if __name__ == "__main__":
    main()
