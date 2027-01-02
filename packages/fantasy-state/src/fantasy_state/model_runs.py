"""What the season model said about the league as it stood: each team's chance
of the playoffs, a bye, and the title, with when the league was read and the
version of the model. Beside them, the odds it gave the current week's matchups.
What is kept of those is never replaced or removed: it is what the model said then.
What each play did to the odds is kept as last worked out, and what each starter was
expected to score as last worked out before his game.
"""

import json
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import groupby
from pathlib import Path
from typing import Any

from fantasy_engine import SeasonOdds, TeamOdds

from .store import open_database

MIGRATIONS = (
    (
        """
        CREATE TABLE runs (
            id        INTEGER PRIMARY KEY,
            season    INTEGER NOT NULL,
            league_id INTEGER NOT NULL,
            as_of     REAL NOT NULL,
            model     TEXT NOT NULL,
            runs      INTEGER NOT NULL,
            seed      INTEGER NOT NULL
        )
        """,
        "CREATE INDEX runs_league ON runs (season, league_id, as_of)",
        """
        CREATE TABLE odds (
            run_id   INTEGER NOT NULL,
            team_id  INTEGER NOT NULL,
            playoffs REAL NOT NULL,
            bye      REAL NOT NULL,
            title    REAL NOT NULL,
            PRIMARY KEY (run_id, team_id)
        ) WITHOUT ROWID
        """,
    ),
    (
        """
        CREATE TABLE week_odds (
            season      INTEGER NOT NULL,
            league_id   INTEGER NOT NULL,
            period      INTEGER NOT NULL,
            computed_at REAL NOT NULL,
            state_at    REAL NOT NULL,
            model       TEXT NOT NULL,
            runs        INTEGER NOT NULL,
            matchups    TEXT NOT NULL,
            PRIMARY KEY (season, league_id, period, computed_at)
        ) WITHOUT ROWID
        """,
    ),
    (
        """
        CREATE TABLE week_plays (
            season    INTEGER NOT NULL,
            league_id INTEGER NOT NULL,
            period    INTEGER NOT NULL,
            game_id   INTEGER NOT NULL,
            play_id   INTEGER NOT NULL,
            at        REAL NOT NULL,
            record    TEXT NOT NULL,
            PRIMARY KEY (season, league_id, period, game_id, play_id)
        ) WITHOUT ROWID
        """,
    ),
    (
        """
        CREATE TABLE week_players (
            season    INTEGER NOT NULL,
            league_id INTEGER NOT NULL,
            period    INTEGER NOT NULL,
            player_id INTEGER NOT NULL,
            expected  REAL NOT NULL,
            PRIMARY KEY (season, league_id, period, player_id)
        ) WITHOUT ROWID
        """,
    ),
)

_SELECTED = (
    "SELECT r.id, r.as_of, r.model, r.runs, r.seed,"
    " o.team_id, o.playoffs, o.bye, o.title"
    " FROM runs r JOIN odds o ON o.run_id = r.id"
)


@dataclass(frozen=True, slots=True)
class KeptRun:
    as_of: datetime
    """When the league it ran on was read."""

    model: str
    odds: SeasonOdds
    """Each team's chance of the playoffs, a bye, and the title, and nothing
    finer."""


@dataclass(frozen=True, slots=True)
class WeekSoFar:
    chances: tuple[tuple[float, Mapping[str, float]], ...]
    """Each moment, and the home team's chance in each matchup, by that team."""

    plays: tuple[Mapping[str, Any], ...]


class SqliteModelRuns:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def record(
        self,
        *,
        season: int,
        league_id: int,
        as_of: datetime,
        model: str,
        odds: SeasonOdds,
    ) -> bool:
        """Keep a run unless the one in force at `as_of` says the same, and
        say whether it was kept."""
        # Under the write lock, so two processes keeping the same run keep it
        # once.
        self._connection.execute("BEGIN IMMEDIATE")
        with self._connection:
            last = self.at(season=season, league_id=league_id, as_of=as_of)
            if last is not None and _same(last, model, odds):
                return False
            cursor = self._connection.execute(
                "INSERT INTO runs (season, league_id, as_of, model, runs, seed)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (season, league_id, as_of.timestamp(), model, odds.runs, odds.seed),
            )
            self._connection.executemany(
                "INSERT INTO odds (run_id, team_id, playoffs, bye, title)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    (
                        cursor.lastrowid,
                        team.team_id,
                        team.playoffs,
                        team.bye,
                        team.title,
                    )
                    for team in odds.teams
                ),
            )
        return True

    def at(self, *, season: int, league_id: int, as_of: datetime) -> KeptRun | None:
        """The run in force at `as_of`: the last kept at or before it."""
        found = _runs(
            self._connection.execute(
                f"{_SELECTED} WHERE r.id = (SELECT id FROM runs"
                "  WHERE season = ? AND league_id = ? AND as_of <= ?"
                "  ORDER BY as_of DESC, id DESC LIMIT 1)"
                " ORDER BY o.team_id",
                (season, league_id, as_of.timestamp()),
            )
        )
        return found[0] if found else None

    def between(
        self, *, season: int, league_id: int, since: datetime, until: datetime
    ) -> tuple[KeptRun, ...]:
        """The run in force at `since`, then each kept after it up to `until`,
        oldest first."""
        first = self.at(season=season, league_id=league_id, as_of=since)
        later = _runs(
            self._connection.execute(
                f"{_SELECTED} WHERE r.season = ? AND r.league_id = ?"
                " AND r.as_of > ? AND r.as_of <= ?"
                " ORDER BY r.as_of, r.id, o.team_id",
                (season, league_id, since.timestamp(), until.timestamp()),
            )
        )
        return (*(() if first is None else (first,)), *later)

    def record_week(
        self,
        *,
        season: int,
        league_id: int,
        period: int,
        state_at: datetime,
        computed_at: datetime,
        model: str,
        runs: int,
        matchups: Sequence[Mapping[str, Any]],
    ) -> None:
        """Keep one answer about the week as it stood at `state_at`. One that is kept
        already, as after a restart, stays as it is."""
        with self._connection:
            self._connection.execute(
                "INSERT OR IGNORE INTO week_odds VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    season,
                    league_id,
                    period,
                    computed_at.timestamp(),
                    state_at.timestamp(),
                    model,
                    runs,
                    json.dumps(matchups, separators=(",", ":")),
                ),
            )

    def record_plays(
        self,
        *,
        season: int,
        league_id: int,
        period: int,
        at: datetime,
        plays: Iterable[tuple[int, int, Mapping[str, Any]]],
    ) -> None:
        """Keep what plays did, by game and play. One kept already stays at the moment
        it was first counted in, and takes the newer record unless that says nothing
        of what it did, as after a restart."""
        with self._connection:
            self._connection.execute("BEGIN IMMEDIATE")
            self._connection.executemany(
                "INSERT INTO week_plays VALUES (?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT DO UPDATE SET record = excluded.record"
                " WHERE excluded.record ->> '$.found' IS NOT '{}'",
                [
                    (
                        season,
                        league_id,
                        period,
                        game_id,
                        play_id,
                        at.timestamp(),
                        json.dumps(record, separators=(",", ":")),
                    )
                    for game_id, play_id, record in plays
                ],
            )

    def record_players(
        self,
        *,
        season: int,
        league_id: int,
        period: int,
        expected: Mapping[int, float],
    ) -> None:
        """Keep what players whose games have not kicked off are expected to score,
        in place of what was kept of them before."""
        with self._connection:
            self._connection.executemany(
                "INSERT OR REPLACE INTO week_players VALUES (?, ?, ?, ?, ?)",
                [
                    (season, league_id, period, player, points)
                    for player, points in expected.items()
                ],
            )

    def players(self, *, season: int, league_id: int, period: int) -> dict[int, float]:
        """What each starter was expected to score, as last kept before his game."""
        if not self._has_table("week_players"):
            return {}
        return dict(
            self._connection.execute(
                "SELECT player_id, expected FROM week_players"
                " WHERE season = ? AND league_id = ? AND period = ?",
                (season, league_id, period),
            ).fetchall()
        )

    def week(self, *, season: int, league_id: int, period: int) -> WeekSoFar:
        """Each matchup's chances at every moment kept, as last worked out for it,
        and what the plays did. A file last written before either was kept has none."""
        where = season, league_id, period
        if not self._has_table("week_odds"):
            return WeekSoFar((), ())
        # SQLite sorts a busy week in a temporary file, which a confined process may not
        # be allowed, so Python sorts. `computed_at` ends the primary key, so that order
        # takes no sort, and it leaves each moment its last answer.
        latest = dict(
            self._connection.execute(
                "SELECT state_at, matchups FROM week_odds"
                " WHERE season = ? AND league_id = ? AND period = ?"
                " ORDER BY computed_at",
                where,
            )
        )
        plays = (
            self._connection.execute(
                "SELECT at, game_id, play_id, record FROM week_plays"
                " WHERE season = ? AND league_id = ? AND period = ?",
                where,
            )
            if self._has_table("week_plays")
            else ()
        )
        return WeekSoFar(
            tuple(
                (
                    at,
                    {
                        str(one["home"]): one["win_chance"]
                        for one in json.loads(matchups)
                    },
                )
                for at, matchups in sorted(latest.items())
            ),
            tuple(
                {"game": game_id, "play": play_id, "at": at, **json.loads(record)}
                for at, game_id, play_id, record in sorted(plays)
            ),
        )

    def opening(
        self, *, season: int, league_id: int, period: int, at: float
    ) -> dict[str, Any]:
        """Each pairing's forecast for the latest state before `at`, even if
        the model finished computing it later."""
        if not self._has_table("week_odds"):
            return {}
        found: dict[str, Any] = {}
        for seen, computed, model, runs, matchups in self._connection.execute(
            "SELECT state_at, computed_at, model, runs, matchups FROM week_odds"
            " WHERE season = ? AND league_id = ? AND period = ? AND state_at < ?"
            " ORDER BY computed_at",
            (season, league_id, period, at),
        ):
            for one in json.loads(matchups):
                key = str(one["home"])
                if key not in found or seen >= found[key]["at"]:
                    found[key] = {
                        **one,
                        "at": seen,
                        "computed": computed,
                        "version": model,
                        "runs": runs,
                    }
        return found

    def projected_before(
        self, *, season: int, league_id: int, period: int, at: float
    ) -> dict[str, list[float]]:
        """The home and away totals projected in the last answer about the week as it
        stood before a time, by each matchup's home team."""
        if not self._has_table("week_odds"):
            return {}
        found = self._connection.execute(
            "SELECT matchups FROM week_odds"
            " WHERE season = ? AND league_id = ? AND period = ? AND state_at < ?"
            " ORDER BY state_at DESC, computed_at DESC LIMIT 1",
            (season, league_id, period, at),
        ).fetchone()
        return {
            str(one["home"]): one["projected"]
            for one in (json.loads(found[0]) if found else ())
            if "projected" in one
        }

    def _has_table(self, name: str) -> bool:
        """A file opened to be read can be from before a table was added."""
        return bool(
            self._connection.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE name = ?", (name,)
            ).fetchone()[0]
        )

    def close(self) -> None:
        self._connection.close()


def _same(run: KeptRun, model: str, odds: SeasonOdds) -> bool:
    return (run.model, run.odds.runs, run.odds.seed, _headline(run.odds)) == (
        model,
        odds.runs,
        odds.seed,
        _headline(odds),
    )


def _headline(odds: SeasonOdds) -> list[tuple[int, float, float, float]]:
    return [(team.team_id, team.playoffs, team.bye, team.title) for team in odds.teams]


def _runs(rows: Iterable[tuple[Any, ...]]) -> tuple[KeptRun, ...]:
    return tuple(
        KeptRun(
            as_of=datetime.fromtimestamp(as_of, UTC),
            model=model,
            odds=SeasonOdds(
                runs=runs,
                seed=seed,
                teams=tuple(TeamOdds(*row[5:]) for row in teams),
            ),
        )
        for (_, as_of, model, runs, seed), teams in groupby(
            rows, key=lambda row: tuple(row[:5])
        )
    )


def open_model_runs_store(path: Path, *, readonly: bool = False) -> SqliteModelRuns:
    return SqliteModelRuns(open_database(path, MIGRATIONS, readonly=readonly))
