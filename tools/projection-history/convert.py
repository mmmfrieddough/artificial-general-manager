"""Carry the standalone projection recorder's record into an installation's
history, then that history's own reads after it.

`record` converts the standalone record, up to the given history's first
attempt, into a new file with that history's schema. `append` then adds the
history's attempts after the converted ones. Both keep a row only where its
value differs from the last one kept for its key, as the history does.
"""

import argparse
import json
import sqlite3
import sys
from bisect import bisect_right
from collections.abc import Iterable, Iterator, Mapping
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TEMPLATE = "template"

TABLES: Mapping[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "projections": (("season", "player_id", "split", "week"), ("stats",)),
    "players": (
        ("season", "player_id"),
        (
            "name",
            "pro_team_id",
            "position_id",
            "eligible_slots",
            "injury_status",
            "last_news_at",
        ),
    ),
    "ownership": (("season", "player_id"), ("ownership",)),
}
"""Each history table's key and the values kept for it, as
`packages/fantasy-state/src/fantasy_state/history.py` defines them."""

ATTEMPT_COLUMNS = (
    "source",
    "started_at",
    "finished_at",
    "outcome",
    "failure",
    "season",
    "scope",
    "entries",
)

SEASON_PERIOD = -1
REST_OF_SEASON_PERIOD = 0
"""Where the standalone record files the season and rest-of-season projections."""

POLL_GAP = 50.0
"""Seconds between two rows of the standalone record past which they belong to
two polls. One poll's rows span at most 45 seconds, and polls start at least 63
seconds apart. Each poll writes a period once, in an order that changed between
the recorder's versions, so a period written again also starts a poll."""

type Fact = tuple[str, tuple[Any, ...], tuple[Any, ...]]


@dataclass
class History:
    """A history file being written, with the last value kept for each key."""

    connection: sqlite3.Connection
    latest: dict[str, dict[tuple[Any, ...], tuple[Any, ...]]] = field(
        default_factory=lambda: {table: {} for table in TABLES}
    )
    next_id: int = 1

    def attempt(self, attempt: Mapping[str, Any], facts: Iterable[Fact]) -> int:
        kept: dict[str, list[tuple[Any, ...]]] = {table: [] for table in TABLES}
        for table, key, values in facts:
            last = self.latest[table].get(key, (None,) * len(values))
            if last != values:
                self.latest[table][key] = values
                kept[table].append((*key, *values))
        attempt_id = self.next_id
        self.next_id += 1
        changed = sum(len(rows) for rows in kept.values())
        self.connection.execute(
            f"INSERT INTO attempts (id, {', '.join(ATTEMPT_COLUMNS)}, changed)"
            f" VALUES ({', '.join('?' * (len(ATTEMPT_COLUMNS) + 2))})",
            (attempt_id, *(attempt[column] for column in ATTEMPT_COLUMNS), changed),
        )
        for table, rows in kept.items():
            columns = ("attempt_id", *TABLES[table][0], *TABLES[table][1])
            self.connection.executemany(
                f"INSERT INTO {table} ({', '.join(columns)})"
                f" VALUES ({', '.join('?' * len(columns))})",
                [(attempt_id, *row) for row in rows],
            )
        return changed


def create(path: Path, schema: Path) -> History:
    """A new file holding `schema`'s tables and version and nothing else."""
    if path.exists():
        sys.exit(f"{path} already exists")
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
    if tables != {"attempts", *TABLES}:
        sys.exit(f"{schema} is not a history this converter reads: {sorted(tables)}")
    connection = sqlite3.connect(path, isolation_level=None)
    for sql in statements:
        connection.execute(sql)
    connection.execute(f"PRAGMA user_version = {version}")
    connection.execute("PRAGMA journal_mode = WAL")
    return History(connection)


def first_attempt(history: Path) -> float | None:
    with closing(sqlite3.connect(f"file:{history}?mode=ro", uri=True)) as source:
        started: float | None = source.execute(
            "SELECT started_at FROM attempts ORDER BY id LIMIT 1"
        ).fetchone()
    return started[0] if started else None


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


def converted(
    record: Path, before: float | None
) -> Iterator[tuple[dict[str, Any], list[Fact]]]:
    """Each poll of the standalone record that finished before `before`, as an
    attempt and the facts it gave.

    A projection's points without its stat line, as the record's first hours
    kept them, has nothing the history keeps. Players' details begin with the
    first poll that recorded injury statuses, since a status unrecorded before
    then is unknown rather than none; from there each carries the NFL team the
    record kept beside his latest projection change and his status."""
    teams: dict[tuple[int, int], int] = {}
    statuses: dict[tuple[int, int], str | None] = {}
    statuses_recorded = False
    for poll in polls(record):
        if before is not None and poll.finished_at >= before:
            return
        facts: list[Fact] = []
        touched: set[tuple[int, int]] = set()
        for _, season, period, player_id, points, team, stats in poll.projections:
            if team is not None:
                teams[(season, player_id)] = team
                touched.add((season, player_id))
            if points is not None and stats is None:
                continue
            facts.append(("projections", (season, player_id, *split(period)), (stats,)))
        for _, season, player_id, status in poll.statuses:
            statuses[(season, player_id)] = status
            touched.add((season, player_id))
        if poll.statuses and not statuses_recorded:
            statuses_recorded = True
            touched |= teams.keys() | statuses.keys()
        if statuses_recorded:
            facts.extend(
                (
                    "players",
                    player,
                    (None, teams.get(player), None, None, statuses.get(player), None),
                )
                for player in sorted(touched)
            )
        weeks = [period for period in poll.periods if period > 0]
        yield (
            {
                "source": TEMPLATE,
                "started_at": poll.started_at,
                "finished_at": poll.finished_at,
                "outcome": "read",
                "failure": None,
                "season": poll.season,
                "scope": (
                    json.dumps({"first_week": min(weeks)}, sort_keys=True)
                    if weeks
                    else None
                ),
                "entries": poll.entries,
            },
            facts,
        )


def record(standalone: Path, history: Path, out: Path, *, everything: bool) -> None:
    before = None if everything else first_attempt(history)
    target = create(out, history)
    with target.connection:
        target.connection.execute("BEGIN")
        for attempt, facts in converted(standalone, before):
            target.attempt(attempt, facts)
    count, start, end = target.connection.execute(
        "SELECT COUNT(*), MIN(started_at), MAX(finished_at) FROM attempts"
    ).fetchone()
    target.connection.close()
    print(f"{out}: {count} attempts from the standalone record, {start} to {end}")


def append(out: Path, history: Path) -> None:
    """`history`'s attempts after `out`'s, numbered on from them."""
    target = History(sqlite3.connect(out, isolation_level=None))
    connection = target.connection
    last_id, last_finished = connection.execute(
        "SELECT MAX(id), MAX(finished_at) FROM attempts"
    ).fetchone()
    target.next_id = (last_id or 0) + 1
    for table, (key, values) in TABLES.items():
        columns = ", ".join((*key, *values))
        for row in connection.execute(
            f"SELECT {columns} FROM {table} ORDER BY attempt_id, rowid"
        ):
            target.latest[table][row[: len(key)]] = row[len(key) :]
    with closing(sqlite3.connect(f"file:{history}?mode=ro", uri=True)) as source:
        attempts = source.execute(
            f"SELECT id, {', '.join(ATTEMPT_COLUMNS)} FROM attempts ORDER BY id"
        ).fetchall()
        facts: dict[int, list[Fact]] = {attempt[0]: [] for attempt in attempts}
        for table, (key, values) in TABLES.items():
            for attempt_id, *row in source.execute(
                f"SELECT attempt_id, {', '.join((*key, *values))} FROM {table}"
                " ORDER BY attempt_id, rowid"
            ):
                facts[attempt_id].append(
                    (table, tuple(row[: len(key)]), tuple(row[len(key) :]))
                )
    if attempts and last_finished is not None and attempts[0][2] <= last_finished:
        sys.exit(f"{history}'s first attempt starts before {out}'s last one finished")
    first = next((attempt for attempt in attempts if attempt[4] == "read"), None)
    if first is not None:
        # The history's first read kept every value it saw, its own history
        # being empty, and so no row for a projection it saw as none, which the
        # converted record may still hold. Every player it read has a row.
        read = facts[first[0]]
        players = {key for table, key, _ in read if table == "players"}
        kept = {key for table, key, _ in read if table == "projections"}
        first_week = json.loads(first[7])["first_week"] if first[7] else None
        for key, values in target.latest["projections"].items():
            season, player_id, split, week = key
            covered = split != "week" or (first_week is not None and week >= first_week)
            if (
                values != (None,)
                and covered
                and (season, player_id) in players
                and key not in kept
            ):
                read.append(("projections", key, (None,)))
    with connection:
        connection.execute("BEGIN")
        for attempt_id, *values in attempts:
            target.attempt(dict(zip(ATTEMPT_COLUMNS, values)), facts[attempt_id])
    connection.close()
    print(f"{out}: {len(attempts)} attempts appended from {history}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    convert = commands.add_parser(
        "record", help="convert the standalone record into a new history file"
    )
    convert.add_argument(
        "standalone", type=Path, help="the recorder's projections.sqlite3"
    )
    convert.add_argument(
        "history",
        type=Path,
        help="a history whose schema the new file takes, and before whose first"
        " attempt the conversion stops",
    )
    convert.add_argument("out", type=Path, help="the new history file")
    convert.add_argument(
        "--all",
        action="store_true",
        help="convert the whole standalone record, whatever the history holds",
    )
    after = commands.add_parser(
        "append", help="add a history's attempts after a converted file's"
    )
    after.add_argument("out", type=Path, help="the converted history file")
    after.add_argument("history", type=Path, help="the history whose attempts follow")
    args = parser.parse_args()
    if args.command == "record":
        record(args.standalone, args.history, args.out, everything=args.all)
    else:
        append(args.out, args.history)


if __name__ == "__main__":
    main()
