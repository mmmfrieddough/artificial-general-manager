"""What the installation's recorder saw: every attempt each source made, and
each value a source gave, kept where it changed.

A value is kept with the attempt that first saw it, and every attempt is kept
whatever came of it, so `attempts` dates each value and shows when each source
was and was not read. Values are kept exactly as the source gave them, and
anything derived from them is worked out when they are read.
"""

import json
import math
import sqlite3
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from fantasy_engine.projection_steps import Change

from .store import open_database

POLL_INTERVAL = 300
"""Seconds between the recorder's polls, which is how closely a change is
dated. ESPN's batches land at any hour of any day, so no schedule would catch
them."""

MISSED = 2
"""How many of a source's own intervals may pass before its latest read is no
longer current: one read running late is not news."""

TEMPLATE = "template"
"""The source reading ESPN's PPR league template, with no login: every
player's projections, results so far, details, and ownership, and the NFL's
clubs."""

SIMULATION = "simulation"
"""The source reading ESPN's simulation of the bound league's season, with the
installation's login: each team's results from the latest run and the draft's."""

INJURY_REPORT = "injury_report"
"""The source reading NFL.com's weekly injury report, with no login: each
club's filing, word for word."""

INACTIVES = "inactives"
"""The source reading NFL.com's game-day inactive lists, with no login: each
club's list for a game."""

INJURY_LISTINGS = "injury_listings"
"""The source reading ESPN's NFL injury listings, with no login: each player
ESPN lists, with his status, the injury, ESPN's estimate of his return, and its
note."""

HEADLINES = "headlines"
"""The source reading ESPN's NFL news feed, with no login: its top headlines
and the order ESPN ranks them in."""

HEADLINES_EVERY = 3 * POLL_INTERVAL
"""Seconds between reads of the headlines, each of which is about a megabyte."""

NFL_TRANSACTIONS = "nfl_transactions"
"""The source reading the NFL transactions ESPN files, with no login: each
club's entry for each day."""

NFL_TRANSACTIONS_EVERY = 12 * POLL_INTERVAL
"""Seconds between reads of the NFL transactions, which ESPN files by day."""

WEATHER = "weather"
"""The source reading Open-Meteo's forecasts, with no login: each open-air
game's, hour by hour across its window, and nothing for a game under a roof."""

LEAGUE = "league"
"""The source reading the bound league, with the installation's login: its
settings, status, teams, transactions, and pending items, its rosters, and the
players on its waivers."""

MATCHUPS = "matchups"
"""The source reading the bound league's matchups, with the installation's
login: who plays whom in each matchup period, and each score and result."""

ACTIVITY = "activity"
"""The source reading the bound league's activity feed, with the installation's
login: every add, drop, and trade event, and every settings change."""

PLAYS = "plays"
"""The source reading ESPN's play list for each game, with no login: every
play, with each player in it and his role, and his own line for a play whose
net yards can differ from his."""

LIVE = "live"
"""The source following every game of the week as ESPN pushes it, with no login:
its plays, where it stands, and each player's line and injury report. An attempt
is kept when something changed, and otherwise often enough to say the last
state stands."""

STOPPAGES = frozenset({"2", "21", "65", "66", "70", "74", "75", "79"})
"""ESPN's types for the entries in a game's plays where nobody moves the ball: the
end of a quarter, a half, regulation, or the game, a coin toss, a timeout, and the
two-minute warning."""

ROSTERS = "rosters"
"""The part of the league's read that gives every roster."""

WAIVERS = "waivers"
"""The part of the league's read that gives the players on waivers."""

NFL_SCHEDULE = "NFL schedule"
"""The part of the template's read that gives the NFL's season schedule."""

NFL_CLUB = "club"
"""An NFL club's record in the season schedule: its bye week, without its
games."""

NFL_GAME = "game"
"""An NFL game's record in the season schedule: its clubs, week, and kickoff."""

type Run = Literal["current", "draft_day"]
CURRENT: Run = "current"
DRAFT_DAY: Run = "draft_day"

type Split = Literal["week", "season", "rest_of_season"]
WEEK: Split = "week"
SEASON: Split = "season"
"""ESPN's season projection, which totals the weeks still to come."""
REST_OF_SEASON: Split = "rest_of_season"
"""ESPN's own rest-of-season record."""

type Outcome = Literal["read", "not_due", "failed"]
"""`not_due` is a source with nothing to read yet, such as the injury report
out of season."""

REFUSED = "refused"
"""The failure of an attempt ESPN refused the installation's login for."""

MIGRATIONS = (
    (
        """
        CREATE TABLE attempts (
            id          INTEGER PRIMARY KEY,
            source      TEXT NOT NULL,
            started_at  REAL NOT NULL,
            finished_at REAL NOT NULL,
            outcome     TEXT NOT NULL,
            failure     TEXT,
            season      INTEGER,
            scope       TEXT,
            entries     INTEGER,
            changed     INTEGER
        )
        """,
        "CREATE INDEX attempts_source ON attempts (source, outcome, finished_at)",
        """
        CREATE TABLE projections (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            player_id  INTEGER NOT NULL,
            split      TEXT NOT NULL,
            week       INTEGER,
            stats      TEXT
        )
        """,
        """
        CREATE INDEX projections_player
            ON projections (season, player_id, split, week, attempt_id)
        """,
        """
        CREATE TABLE players (
            attempt_id     INTEGER NOT NULL,
            season         INTEGER NOT NULL,
            player_id      INTEGER NOT NULL,
            name           TEXT,
            pro_team_id    INTEGER,
            position_id    INTEGER,
            eligible_slots TEXT,
            injury_status  TEXT,
            last_news_at   REAL
        )
        """,
        "CREATE INDEX players_player ON players (season, player_id, attempt_id)",
        """
        CREATE TABLE ownership (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            player_id  INTEGER NOT NULL,
            ownership  TEXT
        )
        """,
        "CREATE INDEX ownership_player ON ownership (season, player_id, attempt_id)",
    ),
    (
        """
        CREATE TABLE simulations (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            league_id  INTEGER NOT NULL,
            team_id    INTEGER NOT NULL,
            run        TEXT NOT NULL,
            run_at     REAL,
            results    TEXT
        )
        """,
        """
        CREATE INDEX simulations_team
            ON simulations (season, league_id, team_id, run, attempt_id)
        """,
    ),
    (
        """
        CREATE TABLE injury_reports (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            week       INTEGER NOT NULL,
            club       TEXT NOT NULL,
            filing     TEXT
        )
        """,
        """
        CREATE INDEX injury_reports_club
            ON injury_reports (season, week, club, attempt_id)
        """,
    ),
    (
        """
        CREATE TABLE forecasts (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            game_id    INTEGER NOT NULL,
            venue_id   INTEGER,
            model      TEXT,
            forecast   TEXT
        )
        """,
        "CREATE INDEX forecasts_game ON forecasts (season, game_id, attempt_id)",
    ),
    (
        """
        CREATE TABLE plays (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            game_id    INTEGER NOT NULL,
            play_id    INTEGER NOT NULL,
            play       TEXT,
            lines      TEXT
        )
        """,
        "CREATE INDEX plays_game ON plays (season, game_id, attempt_id)",
    ),
    (
        # `id` takes no type, so a team's number and a transaction's id are
        # each kept as given.
        """
        CREATE TABLE league_state (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            league_id  INTEGER NOT NULL,
            kind       TEXT NOT NULL,
            id         NOT NULL,
            record     TEXT
        )
        """,
        """
        CREATE INDEX league_state_record
            ON league_state (season, league_id, kind, id, attempt_id)
        """,
    ),
    (
        """
        CREATE TABLE pro_teams (
            attempt_id  INTEGER NOT NULL,
            season      INTEGER NOT NULL,
            pro_team_id INTEGER NOT NULL,
            abbrev      TEXT
        )
        """,
        "CREATE INDEX pro_teams_team ON pro_teams (season, pro_team_id, attempt_id)",
    ),
    (
        """
        CREATE TABLE inactives (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            week       INTEGER NOT NULL,
            club       TEXT NOT NULL,
            listing    TEXT
        )
        """,
        "CREATE INDEX inactives_club ON inactives (season, week, club, attempt_id)",
    ),
    (
        """
        CREATE TABLE nfl_schedule (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            kind       TEXT NOT NULL,
            id         INTEGER NOT NULL,
            record     TEXT
        )
        """,
        """
        CREATE INDEX nfl_schedule_record
            ON nfl_schedule (season, kind, id, attempt_id)
        """,
    ),
    (
        """
        CREATE TABLE injury_listings (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            player_id  INTEGER NOT NULL,
            listing    TEXT
        )
        """,
        """
        CREATE INDEX injury_listings_player
            ON injury_listings (season, player_id, attempt_id)
        """,
    ),
    (
        """
        CREATE TABLE results (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            player_id  INTEGER NOT NULL,
            week       INTEGER NOT NULL,
            stats      TEXT
        )
        """,
        "CREATE INDEX results_player ON results (season, player_id, week, attempt_id)",
    ),
    (
        """
        CREATE TABLE headlines (
            attempt_id  INTEGER NOT NULL,
            season      INTEGER NOT NULL,
            headline_id INTEGER NOT NULL,
            record      TEXT
        )
        """,
        """
        CREATE INDEX headlines_headline
            ON headlines (season, headline_id, attempt_id)
        """,
        """
        CREATE TABLE headline_rankings (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            ranking    TEXT
        )
        """,
        "CREATE INDEX headline_rankings_season ON headline_rankings (season, attempt_id)",
        """
        CREATE TABLE nfl_transactions (
            attempt_id  INTEGER NOT NULL,
            season      INTEGER NOT NULL,
            day         TEXT NOT NULL,
            pro_team_id INTEGER NOT NULL,
            club        TEXT,
            description TEXT
        )
        """,
        """
        CREATE INDEX nfl_transactions_entry
            ON nfl_transactions (season, day, pro_team_id, attempt_id)
        """,
    ),
    (
        """
        CREATE TABLE live_games (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            game_id    INTEGER NOT NULL,
            state      TEXT
        )
        """,
        "CREATE INDEX live_games_game ON live_games (season, game_id, attempt_id)",
        """
        CREATE TABLE live_stats (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            game_id    INTEGER NOT NULL,
            player_id  INTEGER NOT NULL,
            stats      TEXT
        )
        """,
        """
        CREATE INDEX live_stats_player
            ON live_stats (season, game_id, player_id, attempt_id)
        """,
    ),
    ("ALTER TABLE players ADD COLUMN droppable INTEGER",),
    (
        """
        CREATE TABLE live_injuries (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            game_id    INTEGER NOT NULL,
            player_id  INTEGER NOT NULL,
            report     TEXT
        )
        """,
        """
        CREATE INDEX live_injuries_player
            ON live_injuries (season, game_id, player_id, attempt_id)
        """,
    ),
    (
        """
        CREATE TABLE play_reports (
            attempt_id INTEGER NOT NULL,
            season     INTEGER NOT NULL,
            game_id    INTEGER NOT NULL,
            source     TEXT NOT NULL,
            play_id    INTEGER NOT NULL,
            text       TEXT
        )
        """,
        "CREATE INDEX play_reports_game ON play_reports (season, game_id, attempt_id)",
    ),
)

TABLES: Mapping[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "projections": (("season", "player_id", "split", "week"), ("stats",)),
    "results": (("season", "player_id", "week"), ("stats",)),
    "players": (
        ("season", "player_id"),
        (
            "name",
            "pro_team_id",
            "position_id",
            "eligible_slots",
            "injury_status",
            "last_news_at",
            "droppable",
        ),
    ),
    "ownership": (("season", "player_id"), ("ownership",)),
    "simulations": (("season", "league_id", "team_id", "run"), ("run_at", "results")),
    "injury_reports": (("season", "week", "club"), ("filing",)),
    "inactives": (("season", "week", "club"), ("listing",)),
    "forecasts": (("season", "game_id"), ("venue_id", "model", "forecast")),
    "plays": (("season", "game_id", "play_id"), ("play", "lines")),
    "league_state": (("season", "league_id", "kind", "id"), ("record",)),
    "pro_teams": (("season", "pro_team_id"), ("abbrev",)),
    "nfl_schedule": (("season", "kind", "id"), ("record",)),
    "injury_listings": (("season", "player_id"), ("listing",)),
    "headlines": (("season", "headline_id"), ("record",)),
    "headline_rankings": (("season",), ("ranking",)),
    "nfl_transactions": (
        ("season", "day", "pro_team_id"),
        ("club", "description"),
    ),
    "live_games": (("season", "game_id"), ("state",)),
    "live_stats": (("season", "game_id", "player_id"), ("stats",)),
    "live_injuries": (("season", "game_id", "player_id"), ("report",)),
    "play_reports": (("season", "game_id", "source", "play_id"), ("text",)),
}
"""Each table's key, and the values kept for it. Every key holds the season,
so a season's first read keeps everything it sees afresh, and what stood at a
season's start is in its own rows."""


@dataclass(frozen=True, slots=True)
class Fact:
    """What a source gave for one key of a table. Nothing for every value is
    the source giving nothing for it, such as a projection ESPN withdrew."""

    table: str
    key: tuple[Any, ...]
    values: tuple[Any, ...]


@dataclass(frozen=True, slots=True)
class Listing:
    """The keys a source listed in a scope it read whole, such as one game's
    plays. A key kept before in the scope and listed no longer is kept as
    given nothing."""

    table: str
    scope: tuple[Any, ...]
    """The first values of every key in it, such as a season and a game."""

    keys: frozenset[tuple[Any, ...]]


@dataclass(frozen=True, slots=True)
class ProjectionChange:
    player_id: int
    split: Split
    week: int | None
    """The week a weekly projection is for, and nothing for the others."""

    attempt_id: int
    seen_at: float
    """The read that first saw it, so it changed after the read before."""

    stats: Mapping[int, float] | None
    """The projected stat line by ESPN stat id, the same in every league, and
    nothing where ESPN published no projection."""


@dataclass(frozen=True, slots=True)
class WeeklyChange:
    player_id: int
    week: int
    seen_at: float
    stats: Mapping[int, float] | None
    """None where ESPN published no stat line for the projection or result."""


@dataclass(frozen=True, slots=True)
class WeeklyLine:
    stats: Mapping[int, float]
    seen_at: float
    pro_team_id: int | None
    """The club kept with the player as of the read that saw the line, or the
    first one kept for him where none was kept yet."""


@dataclass(frozen=True, slots=True)
class PlayerChange:
    player_id: int
    attempt_id: int
    seen_at: float
    position_id: int | None
    injury_status: str | None


@dataclass(frozen=True, slots=True)
class PlayerDetails:
    name: str | None
    pro_team_id: int | None
    position_id: int | None
    injury_status: str | None
    eligible_slots: tuple[int, ...]
    droppable: bool | None
    """Nothing where no flag was kept for him by then."""


@dataclass(frozen=True, slots=True)
class LiveInjuryChange:
    player_id: int
    attempt_id: int
    finished_at: float
    report: Mapping[str, Any] | None
    """The report as received, or nothing when it disappeared."""


@dataclass(frozen=True, slots=True)
class PlayReportChange:
    play_id: int
    source: str
    attempt_id: int
    finished_at: float
    text: str | None
    """The play description with the announcement, or nothing on withdrawal."""


@dataclass(frozen=True, slots=True)
class LiveRecord:
    """What the pushes and the play lists gave for one NFL game."""

    state: Mapping[str, Any] | None
    plays: Mapping[int, Mapping[str, Any]]
    stats: Mapping[int, Mapping[int, float]]
    """Each player's line in the game, by the fantasy game's stat ids."""

    injuries: Mapping[int, Mapping[str, Any]]
    """FantasyCast's reports by player, separate from the fantasy player pool's status."""


@dataclass(frozen=True, slots=True)
class Attempt:
    attempt_id: int
    finished_at: float
    outcome: Outcome
    failure: str | None
    scope: Mapping[str, Any] | None


_ATTEMPT = "id, finished_at, outcome, failure, scope"


def _attempt(row: tuple[Any, ...]) -> Attempt:
    attempt_id, finished_at, outcome, failure, scope = row
    return Attempt(
        attempt_id,
        finished_at,
        outcome,
        failure,
        None if scope is None else json.loads(scope),
    )


@dataclass(frozen=True, slots=True)
class SimulationChange:
    team_id: int
    run: Run
    run_at: float
    """When ESPN ran it."""

    results: Mapping[str, Any]
    """The team's results from the run, as ESPN sent them."""


@dataclass(frozen=True, slots=True)
class SourceState:
    source: str
    latest: float
    """The latest attempt, whatever came of it."""

    last_read: float | None
    due_since: float | None
    """The first attempt since the source was last not due, whatever came of
    it, and nothing while it is not due."""


def _stat_line(stats: str) -> dict[int, float]:
    return {int(stat): value for stat, value in json.loads(stats).items()}


class SqliteHistory:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection
        self._latest: dict[str, dict[tuple[Any, ...], tuple[Any, ...]]] = {}
        self._seen: dict[str, int] = {}
        """The last row of each table folded into `_latest`."""

    def _load(self, tables: Iterable[str]) -> None:
        """What was kept last for each key of each table's latest season, which
        a new read is compared against, since no source reads a season past.
        Loaded for a table on the first write to it, so a reader, or a writer
        to one table, never pays for the rest."""
        for table in tables:
            if table in self._latest:
                continue
            key, values = TABLES[table]
            columns = ", ".join((*key, *values))
            # Bounded by a rowid taken first, so a row written during the load
            # is left to `_catch_up` rather than skipped.
            seen = self._connection.execute(
                f"SELECT COALESCE(MAX(rowid), 0) FROM {table}"
            ).fetchone()[0]
            self._latest[table] = {
                row[: len(key)]: row[len(key) :]
                for row in self._connection.execute(
                    f"SELECT {columns} FROM {table}"
                    f" WHERE season = (SELECT MAX(season) FROM {table}) AND rowid <= ?"
                    " ORDER BY attempt_id, rowid",
                    (seen,),
                )
            }
            self._seen[table] = seen

    def _catch_up(self) -> None:
        """Fold in what other processes kept since this one last looked, since
        any of them may write and a read is judged against the file."""
        for table, kept in self._latest.items():
            key, values = TABLES[table]
            columns = ", ".join((*key, *values))
            for rowid, *row in self._connection.execute(
                f"SELECT rowid, {columns} FROM {table} WHERE rowid > ? ORDER BY rowid",
                (self._seen[table],),
            ):
                kept[tuple(row[: len(key)])] = tuple(row[len(key) :])
                self._seen[table] = rowid

    def record_attempt(
        self,
        *,
        source: str,
        started_at: float,
        finished_at: float,
        outcome: Outcome,
        failure: str | None = None,
        season: int | None = None,
        scope: Mapping[str, Any] | None = None,
        entries: int | None = None,
        facts: Iterable[Fact] = (),
        listed: Iterable[Listing] = (),
    ) -> int:
        """Keep the attempt, and each fact that is its key's first or whose
        values differ from the last kept for its key, returning how many facts
        were kept. A first fact that found nothing is kept too, so a read that
        found nothing for a key is told apart from no read of it."""
        facts, listed = tuple(facts), tuple(listed)
        self._load({fact.table for fact in facts} | {one.table for one in listed})
        with self._connection:
            # Held from the comparison to the write, so no other process keeps
            # a fact between the two.
            self._connection.execute("BEGIN IMMEDIATE")
            self._catch_up()
            # A read begun before one already kept of the same source saw an
            # older state, and keeping it would undo the newer one's.
            superseded = (
                bool(facts or listed)
                and self._connection.execute(
                    "SELECT 1 FROM attempts WHERE source = ? AND outcome IN ('read', 'failed')"
                    " AND finished_at > ? AND started_at > ? AND scope IS NOT NULL LIMIT 1",
                    (source, started_at, started_at),
                ).fetchone()
                is not None
            )
            changed = (
                []
                if superseded
                else [
                    fact
                    for fact in (
                        *facts,
                        *(
                            Fact(
                                listing.table,
                                key,
                                (None,) * len(TABLES[listing.table][1]),
                            )
                            for listing in listed
                            for key in self._latest[listing.table]
                            if key[: len(listing.scope)] == listing.scope
                            and key not in listing.keys
                        ),
                    )
                    if self._latest[fact.table].get(fact.key) != fact.values
                ]
            )
            attempt_id = self._connection.execute(
                "INSERT INTO attempts (source, started_at, finished_at, outcome,"
                " failure, season, scope, entries, changed)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    source,
                    started_at,
                    finished_at,
                    outcome,
                    failure,
                    season,
                    # The reading period in a discarded scope would otherwise
                    # date the newer facts with an older week.
                    None
                    if scope is None or superseded
                    else json.dumps(scope, sort_keys=True),
                    entries,
                    len(changed),
                ),
            ).lastrowid
            for fact in changed:
                key, values = TABLES[fact.table]
                columns = ("attempt_id", *key, *values)
                self._connection.execute(
                    f"INSERT INTO {fact.table} ({', '.join(columns)})"
                    f" VALUES ({', '.join('?' * len(columns))})",
                    (attempt_id, *fact.key, *fact.values),
                )
        return len(changed)

    def latest_values(self, table: str, key: tuple[Any, ...]) -> tuple[Any, ...] | None:
        """What was kept last for a key of the table's latest season."""
        self._load((table,))
        self._catch_up()
        return self._latest[table].get(key)

    def projection_changes(
        self, *, season: int, player_ids: Iterable[int]
    ) -> tuple[ProjectionChange, ...]:
        """Each change kept for these players' projections this season, oldest
        first."""
        wanted = sorted(set(player_ids))
        marks = ", ".join("?" * len(wanted))
        return tuple(
            ProjectionChange(
                player_id,
                split,
                week,
                attempt_id,
                seen_at,
                None if stats is None else _stat_line(stats),
            )
            for player_id, split, week, attempt_id, seen_at, stats in (
                self._connection.execute(
                    "SELECT p.player_id, p.split, p.week, p.attempt_id,"
                    " a.finished_at, p.stats"
                    " FROM projections p JOIN attempts a ON a.id = p.attempt_id"
                    f" WHERE p.season = ? AND p.player_id IN ({marks})"
                    " ORDER BY p.attempt_id, p.rowid",
                    (season, *wanted),
                )
            )
        )

    def weekly_changes(
        self,
        *,
        season: int,
        player_ids: Iterable[int],
        weeks: Iterable[int],
        until: int | None = None,
    ) -> tuple[WeeklyChange, ...]:
        """Each change kept for these players' projections for these weeks, up
        to attempt `until` where one is given, each player's week oldest
        first."""
        wanted, named = sorted(set(player_ids)), sorted(set(weeks))
        players, weeks_named = ", ".join("?" * len(wanted)), ", ".join("?" * len(named))
        return tuple(
            WeeklyChange(
                player_id,
                week,
                seen_at,
                None if stats is None else _stat_line(stats),
            )
            for player_id, week, seen_at, stats in self._connection.execute(
                "SELECT p.player_id, p.week, a.finished_at, p.stats"
                " FROM projections p JOIN attempts a ON a.id = p.attempt_id"
                f" WHERE p.season = ? AND p.split = ? AND p.player_id IN ({players})"
                f" AND p.week IN ({weeks_named})"
                " AND p.attempt_id <= COALESCE(?, p.attempt_id)"
                " ORDER BY p.player_id, p.week, p.attempt_id, p.rowid",
                (season, WEEK, *wanted, *named, until),
            )
        )

    def weekly_lines(
        self, *, season: int, at: float, weeks: range
    ) -> dict[tuple[int, int], WeeklyLine]:
        """Every player's weekly projection for `weeks` as it stood at `at`, by
        player and week, leaving out the ones ESPN had withdrawn by then."""
        lines: dict[tuple[int, int], WeeklyLine] = {}
        for player_id, week, stats, seen_at, club in self._connection.execute(
            "SELECT p.player_id, p.week, p.stats, a.finished_at,"
            " COALESCE("
            "  (SELECT pl.pro_team_id FROM players pl WHERE pl.season = p.season"
            "   AND pl.player_id = p.player_id AND pl.attempt_id <= p.attempt_id"
            "   ORDER BY pl.attempt_id DESC LIMIT 1),"
            "  (SELECT pl.pro_team_id FROM players pl WHERE pl.season = p.season"
            "   AND pl.player_id = p.player_id ORDER BY pl.attempt_id LIMIT 1))"
            " FROM projections p JOIN attempts a ON a.id = p.attempt_id"
            " JOIN (SELECT q.player_id, q.week, MAX(q.attempt_id) AS kept"
            "  FROM projections q JOIN attempts b ON b.id = q.attempt_id"
            "  WHERE q.season = ? AND q.split = ? AND q.week >= ? AND q.week < ?"
            "  AND b.finished_at <= ?"
            "  GROUP BY q.player_id, q.week) latest"
            " ON latest.player_id = p.player_id AND latest.week = p.week"
            " AND latest.kept = p.attempt_id"
            " WHERE p.season = ? AND p.split = ?",
            (season, WEEK, weeks.start, weeks.stop, at, season, WEEK),
        ):
            if stats is not None:
                line = _stat_line(stats)
                lines[(player_id, week)] = WeeklyLine(line, seen_at, club)
        return lines

    def weekly_rewrites(
        self, *, season: int, since: float, until: float
    ) -> tuple[Change, ...]:
        """Each change to a weekly projection first seen from `since` to
        `until`, oldest first, leaving out a player's first projection for a
        week, which changes nothing."""
        return tuple(
            Change(*row)
            for row in self._connection.execute(
                "SELECT p.player_id, p.week, a.finished_at"
                " FROM projections p JOIN attempts a ON a.id = p.attempt_id"
                " WHERE p.season = ? AND p.split = ? AND a.finished_at >= ?"
                " AND a.finished_at <= ? AND EXISTS (SELECT 1 FROM projections e"
                "  WHERE e.season = p.season AND e.player_id = p.player_id"
                "  AND e.split = p.split AND e.week = p.week"
                "  AND e.attempt_id < p.attempt_id)"
                " ORDER BY p.attempt_id, p.rowid",
                (season, WEEK, since, until),
            )
        )

    def player_changes(
        self,
        *,
        season: int,
        player_ids: Iterable[int],
        after: int = 0,
        until: int | None = None,
    ) -> tuple[PlayerChange, ...]:
        """Each change kept for these players' details this season, after
        attempt `after` and up to `until` where one is given, oldest first."""
        wanted = sorted(set(player_ids))
        marks = ", ".join("?" * len(wanted))
        return tuple(
            PlayerChange(*row)
            for row in self._connection.execute(
                "SELECT p.player_id, p.attempt_id, a.finished_at, p.position_id,"
                " p.injury_status"
                " FROM players p JOIN attempts a ON a.id = p.attempt_id"
                f" WHERE p.season = ? AND p.player_id IN ({marks})"
                " AND p.attempt_id > ? AND p.attempt_id <= COALESCE(?, p.attempt_id)"
                " ORDER BY p.attempt_id, p.rowid",
                (season, *wanted, after, until),
            )
        )

    def players_at(
        self, *, season: int, player_ids: Iterable[int] | None = None, at: int
    ) -> dict[int, PlayerDetails]:
        """These players' details as they stood at attempt `at`, by player,
        leaving out any with none kept by then, and every player's where none
        is named."""
        wanted = None if player_ids is None else sorted(set(player_ids))
        named = (
            ""
            if wanted is None
            else f" AND player_id IN ({', '.join('?' * len(wanted))})"
        )
        return {
            player_id: PlayerDetails(
                name,
                club,
                position,
                injury,
                tuple(json.loads(slots or "[]")),
                None if droppable is None else bool(droppable),
            )
            for player_id, name, club, position, injury, slots, droppable in (
                self._connection.execute(
                    "SELECT p.player_id, p.name, p.pro_team_id, p.position_id,"
                    " p.injury_status, p.eligible_slots, p.droppable FROM players p"
                    " JOIN (SELECT player_id, MAX(attempt_id) AS kept FROM players"
                    f"  WHERE season = ? AND attempt_id <= ?{named}"
                    "  GROUP BY player_id) latest"
                    " ON latest.player_id = p.player_id AND latest.kept = p.attempt_id"
                    " WHERE p.season = ?",
                    (season, at, *(wanted or ()), season),
                )
            )
        }

    def projections_at(
        self, *, season: int, player_ids: Iterable[int], weeks: Iterable[int], at: int
    ) -> dict[tuple[int, int], dict[int, float]]:
        """These players' projected stat lines for these weeks as they stood at
        attempt `at`, by player and week, leaving out the ones ESPN had not
        published or had withdrawn by then."""
        return self._stats_at(
            "projections",
            {"season": season, "split": WEEK},
            player_ids=player_ids,
            weeks=weeks,
            at=at,
        )

    def results_at(
        self, *, season: int, player_ids: Iterable[int], weeks: Iterable[int], at: int
    ) -> dict[tuple[int, int], dict[int, float]]:
        """What these players had done in these weeks as it stood at attempt
        `at`, by player and week, a line being empty for a week he did not play
        in."""
        return self._stats_at(
            "results", {"season": season}, player_ids=player_ids, weeks=weeks, at=at
        )

    def finished_results(
        self, *, season: int, player_ids: Iterable[int], weeks: Iterable[int], at: int
    ) -> dict[tuple[int, int], dict[int, float]]:
        """What these players did in weeks finished by attempt `at`, as
        `results_at` gives it, with the first line kept after `at` for a week
        none was kept for by then: a finished week's is the same whenever it was
        read."""
        players, named = tuple(player_ids), tuple(weeks)
        return self._stats_at(
            "results", {"season": season}, player_ids=players, weeks=named, at=None
        ) | self.results_at(season=season, player_ids=players, weeks=named, at=at)

    def _stats_at(
        self,
        table: str,
        scope: Mapping[str, Any],
        *,
        player_ids: Iterable[int],
        weeks: Iterable[int],
        at: int | None,
    ) -> dict[tuple[int, int], dict[int, float]]:
        """Each line as it stood at attempt `at`, or as first kept without one."""
        kept = "MIN(attempt_id)" if at is None else "MAX(attempt_id)"
        wanted, named = sorted(set(player_ids)), sorted(set(weeks))
        where = " AND ".join(f"{column} = ?" for column in scope)
        return {
            (player_id, week): _stat_line(stats)
            # SQLite runs a CROSS JOIN in the order written, so each line is
            # looked up by the index instead of the whole season being scanned.
            for player_id, week, stats in self._connection.execute(
                "SELECT s.player_id, s.week, s.stats"
                f" FROM (SELECT player_id, week, {kept} AS kept"
                f"  FROM {table} WHERE {where} AND attempt_id <= COALESCE(?, attempt_id)"
                f"  AND player_id IN ({', '.join('?' * len(wanted))})"
                f"  AND week IN ({', '.join('?' * len(named))})"
                "  GROUP BY player_id, week) latest"
                f" CROSS JOIN {table} s ON s.player_id = latest.player_id"
                " AND s.week = latest.week AND s.attempt_id = latest.kept"
                f" WHERE {' AND '.join(f's.{column} = ?' for column in scope)}",
                (*scope.values(), at, *wanted, *named, *scope.values()),
            )
            if stats is not None
        }

    def pro_teams(self, *, season: int) -> dict[int, str]:
        """Each NFL club's abbreviation this season, by ESPN's id for it."""
        return {
            pro_team_id: abbrev
            for pro_team_id, abbrev in self._connection.execute(
                "SELECT pro_team_id, abbrev FROM pro_teams WHERE season = ?"
                " ORDER BY attempt_id, rowid",
                (season,),
            )
        }

    def league_state(
        self, *, season: int, league_id: int, kind: str, at: int
    ) -> dict[Any, Any]:
        """Each record of one kind as it stood at attempt `at`, by its id,
        leaving out those removed by then."""
        return self._records_at(
            "league_state", {"season": season, "league_id": league_id, "kind": kind}, at
        )

    def nfl_schedule(self, *, season: int, kind: str, at: int) -> dict[Any, Any]:
        """Each NFL club's record, or each game's, as it stood at attempt `at`,
        by its id, leaving out those removed by then."""
        return self._records_at("nfl_schedule", {"season": season, "kind": kind}, at)

    def _has_table(self, table: str) -> bool:
        # A read-only replay opens a history as it was, without migrating it.
        return (
            self._connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                (table,),
            ).fetchone()
            is not None
        )

    def live_game_at(self, *, season: int, game_id: int, at: int) -> LiveRecord:
        """An NFL game as it stood at attempt `at`."""
        scope = {"season": season, "game_id": game_id}
        states = self._records_at("live_games", scope, at)
        lines = self._records_at("live_stats", scope, at)
        return LiveRecord(
            state=states.get(game_id),
            plays=self._records_at("plays", scope, at),
            injuries=self._records_at("live_injuries", scope, at)
            if self._has_table("live_injuries")
            else {},
            stats={
                player: {int(stat): value for stat, value in line.items()}
                for player, line in lines.items()
            },
        )

    def live_injury_changes(
        self, *, season: int, game_id: int, until: int
    ) -> tuple[LiveInjuryChange, ...]:
        """Reports and withdrawals through attempt `until`, in receipt order.
        A report's own date can precede the first time it was seen."""
        if not self._has_table("live_injuries"):
            return ()
        return tuple(
            LiveInjuryChange(
                player,
                attempt,
                finished,
                None if report is None else json.loads(report),
            )
            for player, attempt, finished, report in self._connection.execute(
                "SELECT i.player_id, i.attempt_id, a.finished_at, i.report"
                " FROM live_injuries i JOIN attempts a ON a.id = i.attempt_id"
                " WHERE i.season = ? AND i.game_id = ? AND i.attempt_id <= ?"
                " ORDER BY i.attempt_id, i.rowid",
                (season, game_id, until),
            )
        )

    def play_report_changes(
        self, *, season: int, game_id: int, until: int | None = None
    ) -> tuple[PlayReportChange, ...]:
        """Injury and return wording in receipt order, up to `until` if given.
        Several sources can describe the same play, each with its own corrections."""
        if not self._has_table("play_reports"):
            return ()
        return tuple(
            PlayReportChange(*row)
            for row in self._connection.execute(
                "SELECT p.play_id, p.source, p.attempt_id, a.finished_at, p.text"
                " FROM play_reports p JOIN attempts a ON a.id = p.attempt_id"
                " WHERE p.season = ? AND p.game_id = ?"
                " AND p.attempt_id <= COALESCE(?, p.attempt_id)"
                " ORDER BY p.attempt_id, p.rowid",
                (season, game_id, until),
            )
        )

    def play_arrivals(self, *, season: int, game_id: int, until: int) -> dict[int, int]:
        """Map each play ID to its first attempt ID, even if later corrected."""
        return dict(
            self._connection.execute(
                "SELECT play_id, MIN(attempt_id) FROM plays"
                " WHERE season = ? AND game_id = ? AND attempt_id <= ?"
                " AND play IS NOT NULL GROUP BY play_id",
                (season, game_id, until),
            )
        )

    def live_changes(
        self, *, season: int, game_ids: Iterable[int], after: int, until: int
    ) -> tuple[set[int], set[int]]:
        """Which of these NFL games had a play, a stat line, an injury report,
        a new score, or a break in play kept after attempt `after` and up to
        `until`, and which started or ended. A game whose clock alone moved is in neither."""
        tables = ["plays", "live_stats"]
        tables.extend(
            t for t in ("play_reports", "live_injuries") if self._has_table(t)
        )
        moved, turned = set(), set()
        for game_id in game_ids:
            if any(
                self._connection.execute(
                    f"SELECT 1 FROM {table} WHERE season = ? AND game_id = ?"
                    " AND attempt_id > ? AND attempt_id <= ? LIMIT 1",
                    (season, game_id, after, until),
                ).fetchone()
                for table in tables
            ):
                moved.add(game_id)
            before, now = (
                self._connection.execute(
                    "SELECT state ->> 'status', state ->> 'type',"
                    " state ->> 'competitors'"
                    " FROM live_games WHERE season = ?"
                    " AND game_id = ? AND attempt_id <= ?"
                    " ORDER BY attempt_id DESC LIMIT 1",
                    (season, game_id, at),
                ).fetchone()
                or (None, None, None)
                for at in (after, until)
            )
            if before[0] != now[0]:
                turned.add(game_id)
            if before[1:] != now[1:]:
                moved.add(game_id)
        return moved, turned

    def plays_since(
        self, *, season: int, game_id: int, after: float, until: int
    ) -> tuple[float, ...]:
        """When each play of the game was first read, for those first read later than
        `after` and by attempt `until`."""
        counted = self.latest_attempt(by=after)
        return tuple(
            at
            for (at,) in self._connection.execute(
                "SELECT MIN(a.finished_at) FROM plays p"
                " JOIN attempts a ON a.id = p.attempt_id"
                " WHERE p.season = :season AND p.game_id = :game"
                " AND p.attempt_id > :counted AND p.attempt_id <= :until"
                " AND p.play_id NOT IN (SELECT play_id FROM plays"
                "  WHERE season = :season AND game_id = :game"
                "  AND attempt_id <= :counted)"
                " AND p.play ->> '$.type.id' NOT IN (SELECT value FROM json_each(:but))"
                " GROUP BY p.play_id",
                {
                    "season": season,
                    "game": game_id,
                    "counted": 0 if counted is None else counted.attempt_id,
                    "until": until,
                    "but": json.dumps(sorted(STOPPAGES)),
                },
            )
        )

    def play_times(self, *, season: int, game_id: int, by: float) -> Iterator[float]:
        """The finish times, latest first, of the reads up to `by` that gave a
        play of the game."""
        for (at,) in self._connection.execute(
            "SELECT a.finished_at FROM attempts a WHERE a.finished_at <= ? AND a.id IN"
            " (SELECT attempt_id FROM plays WHERE season = ? AND game_id = ?)"
            " ORDER BY a.id DESC",
            (by, season, game_id),
        ):
            yield at

    def _records_at(
        self, table: str, scope: Mapping[str, Any], at: int
    ) -> dict[Any, Any]:
        (*_, key), (value, *_) = TABLES[table]
        where = " AND ".join(f"{column} = ?" for column in scope)
        return {
            name: json.loads(record)
            for name, record in self._connection.execute(
                f"SELECT r.{key}, r.{value} FROM {table} r"
                f" JOIN (SELECT {key}, MAX(attempt_id) AS kept FROM {table}"
                f"  WHERE {where} AND attempt_id <= ? GROUP BY {key}) latest"
                f" ON latest.{key} = r.{key} AND latest.kept = r.attempt_id"
                f" WHERE {' AND '.join(f'r.{column} = ?' for column in scope)}",
                (*scope.values(), at, *scope.values()),
            )
            if record is not None
        }

    def league_state_added(
        self, *, season: int, league_id: int, kind: str, after: int, until: int
    ) -> tuple[Any, ...]:
        """Each record of one kind kept for the first time after attempt
        `after` and up to `until`, oldest first."""
        return tuple(
            json.loads(record)
            for (record,) in self._connection.execute(
                "SELECT l.record FROM league_state l"
                " WHERE l.season = ? AND l.league_id = ? AND l.kind = ?"
                " AND l.attempt_id > ? AND l.attempt_id <= ? AND l.record IS NOT NULL"
                " AND NOT EXISTS (SELECT 1 FROM league_state e"
                "  WHERE e.season = l.season AND e.league_id = l.league_id"
                "  AND e.kind = l.kind AND e.id = l.id AND e.attempt_id < l.attempt_id)"
                " ORDER BY l.attempt_id, l.rowid",
                (season, league_id, kind, after, until),
            )
        )

    def filings_kept(self, *, season: int, after: int, until: int) -> dict[int, float]:
        """Each week a club's injury report filing was kept for after attempt
        `after` and up to `until`, with when the latest of them was."""
        return dict(
            self._connection.execute(
                "SELECT r.week, MAX(a.finished_at) FROM injury_reports r"
                " JOIN attempts a ON a.id = r.attempt_id"
                " WHERE r.season = ? AND r.attempt_id > ? AND r.attempt_id <= ?"
                " GROUP BY r.week",
                (season, after, until),
            )
        )

    def filing_times(
        self, *, season: int, week: int, at: int
    ) -> dict[str, tuple[float, float]]:
        """When each club's first injury report filing for a week was kept, and
        when its filing as it stood at attempt `at` was, by NFL.com's
        abbreviation for the club."""
        return {
            club: (first, latest)
            for club, first, latest in self._connection.execute(
                "SELECT r.club, MIN(a.finished_at), MAX(a.finished_at)"
                " FROM injury_reports r JOIN attempts a ON a.id = r.attempt_id"
                " WHERE r.season = ? AND r.week = ? AND r.attempt_id <= ?"
                " AND r.filing IS NOT NULL GROUP BY r.club",
                (season, week, at),
            )
        }

    def ownership_at(
        self, *, season: int, player_ids: Iterable[int], at: int
    ) -> dict[int, float]:
        """The percentage of ESPN's leagues each of these players was on a roster in
        as of attempt `at`, by player, leaving out any none was kept for."""
        wanted = sorted(set(player_ids))
        marks = ", ".join("?" * len(wanted))
        return {
            player_id: owned
            for player_id, owned in self._connection.execute(
                "SELECT o.player_id, json_extract(o.ownership, '$.percentOwned')"
                " FROM ownership o JOIN (SELECT player_id, MAX(attempt_id) AS kept"
                f"  FROM ownership WHERE season = ? AND player_id IN ({marks})"
                "  AND attempt_id <= ? GROUP BY player_id) latest"
                " ON latest.player_id = o.player_id AND latest.kept = o.attempt_id"
                " WHERE o.season = ?",
                (season, *wanted, at, season),
            )
            if owned is not None
        }

    def injury_listings_at(
        self, *, season: int, player_ids: Iterable[int], at: int
    ) -> dict[int, dict[str, Any]]:
        """These players' entries on ESPN's injury listings as they stood at
        attempt `at`, by player, leaving out any ESPN did not list then."""
        wanted = sorted(set(player_ids))
        marks = ", ".join("?" * len(wanted))
        return {
            player_id: json.loads(listing)
            for player_id, listing in self._connection.execute(
                "SELECT l.player_id, l.listing FROM injury_listings l"
                " JOIN (SELECT player_id, MAX(attempt_id) AS kept"
                f"  FROM injury_listings WHERE season = ? AND player_id IN ({marks})"
                "  AND attempt_id <= ? GROUP BY player_id) latest"
                " ON latest.player_id = l.player_id AND latest.kept = l.attempt_id"
                " WHERE l.season = ?",
                (season, *wanted, at, season),
            )
            if listing is not None
        }

    def inactive_lists(
        self, *, season: int, week: int, at: int
    ) -> dict[str, list[list[list[str]]]]:
        """Each club's inactive list for a week in every version kept up to
        attempt `at`, oldest first, by ESPN's abbreviation for the club: each
        player's name and position."""
        lists: dict[str, list[list[list[str]]]] = {}
        for club, listing in self._connection.execute(
            "SELECT club, listing FROM inactives"
            " WHERE season = ? AND week = ? AND attempt_id <= ?"
            " AND listing IS NOT NULL ORDER BY attempt_id",
            (season, week, at),
        ):
            lists.setdefault(club, []).append(json.loads(listing))
        return lists

    def headlines_at(self, *, season: int, at: int) -> list[tuple[int, Any]]:
        """The headlines as ESPN ranked them at attempt `at`, first to last: each
        one's id and its record as it stood then."""

        def standing(column: str, table: str, *key: int) -> Any:
            keys = " AND ".join(f"{name} = ?" for name in TABLES[table][0])
            row = self._connection.execute(
                f"SELECT {column} FROM {table} WHERE {keys} AND attempt_id <= ?"
                " ORDER BY attempt_id DESC LIMIT 1",
                (*key, at),
            ).fetchone()
            return None if row is None else json.loads(row[0])

        return [
            (headline_id, standing("record", "headlines", season, headline_id))
            for headline_id in standing("ranking", "headline_rankings", season) or ()
        ]

    def nfl_transactions_at(
        self, *, season: int, since: str, at: int
    ) -> list[tuple[str, int, str, str]]:
        """Each club's entry filed on or after the day `since`, as it stood at
        attempt `at`, newest first: its day, the club's id and abbreviation,
        and what it says."""
        return self._connection.execute(
            "SELECT t.day, t.pro_team_id, t.club, t.description"
            # SQLite runs a CROSS JOIN in the order written, and would otherwise
            # read every entry of the season.
            " FROM (SELECT day, pro_team_id, MAX(attempt_id) AS kept"
            "  FROM nfl_transactions WHERE season = ? AND day >= ?"
            "  AND attempt_id <= ? GROUP BY day, pro_team_id) latest"
            " CROSS JOIN nfl_transactions t ON latest.day = t.day AND latest.pro_team_id = t.pro_team_id"
            " AND latest.kept = t.attempt_id"
            " WHERE t.season = ? AND t.description IS NOT NULL"
            " ORDER BY t.day DESC, t.pro_team_id",
            (season, since, at, season),
        ).fetchall()

    def filings_at(self, *, season: int, week: int, at: int) -> dict[str, Any]:
        """Each club's injury report filing for a week as it stood at attempt
        `at`, by NFL.com's abbreviation for the club, and nothing for a club
        whose heading carried no table."""
        return {
            club: None if filing is None else json.loads(filing)
            for club, filing in self._connection.execute(
                "SELECT r.club, r.filing FROM injury_reports r"
                " JOIN (SELECT club, MAX(attempt_id) AS kept FROM injury_reports"
                "  WHERE season = ? AND week = ? AND attempt_id <= ?"
                "  GROUP BY club) latest"
                " ON latest.club = r.club AND latest.kept = r.attempt_id"
                " WHERE r.season = ? AND r.week = ?",
                (season, week, at, season, week),
            )
        }

    def attempt(self, attempt_id: int) -> Attempt | None:
        row = self._connection.execute(
            f"SELECT {_ATTEMPT} FROM attempts WHERE id = ?", (attempt_id,)
        ).fetchone()
        return None if row is None else _attempt(row)

    def latest_attempt(
        self, *, by: float = math.inf, but: str | None = None
    ) -> Attempt | None:
        """The latest attempt any source had made by a time, passing over
        source `but`'s where one is named."""
        row = self._connection.execute(
            f"SELECT {_ATTEMPT} FROM attempts WHERE finished_at <= ?"
            " AND source IS NOT ? ORDER BY id DESC LIMIT 1",
            (by, but),
        ).fetchone()
        return None if row is None else _attempt(row)

    def first_kept(self, table: str, **scope: Any) -> Attempt | None:
        """The attempt that first kept anything in a table under these keys."""
        where = " AND ".join(f"{column} = ?" for column in scope)
        first = self._connection.execute(
            f"SELECT MIN(attempt_id) FROM {table} WHERE {where}",
            tuple(scope.values()),
        ).fetchone()[0]
        return None if first is None else self.attempt(first)

    # `+source` keeps SQLite off the index by source, which would sort every
    # attempt the source ever made to find these.

    def attempts(self, *, source: str, after: int, until: int) -> tuple[Attempt, ...]:
        """The source's attempts after attempt `after` and up to `until`, oldest
        first."""
        return tuple(
            _attempt(row)
            for row in self._connection.execute(
                f"SELECT {_ATTEMPT} FROM attempts"
                " WHERE +source = ? AND id > ? AND id <= ? ORDER BY id",
                (source, after, until),
            )
        )

    def kept_between(self, after: int, until: int, *, but: Collection[str]) -> bool:
        """Whether an attempt after `after` and up to `until` kept anything new,
        passing over the sources in `but`."""
        return bool(
            self._connection.execute(
                "SELECT EXISTS(SELECT 1 FROM attempts WHERE id > ? AND id <= ?"
                f" AND changed > 0 AND source NOT IN ({', '.join('?' * len(but))}))",
                (after, until, *but),
            ).fetchone()[0]
        )

    def roster_weeks(self, *, season: int, league_id: int, at: int) -> set[int]:
        """Weeks with a successful roster read, including unchanged lineups."""
        return {
            week
            for (week,) in self._connection.execute(
                "SELECT DISTINCT scope ->> 'scoring_period' FROM attempts"
                " WHERE source = ? AND season = ? AND id <= ?"
                " AND scope ->> 'league_id' = ? AND scope ->> 'scoring_period' IS NOT NULL"
                " AND NOT EXISTS (SELECT 1 FROM json_each(scope, '$.failed') WHERE key = ?)",
                (LEAGUE, season, at, league_id, ROSTERS),
            )
        }

    def lineup_reads(
        self, *, season: int, league_id: int, week: int, at: int
    ) -> Iterator[Attempt]:
        """Roster observations in one week in the order they arrived."""
        for row in self._connection.execute(
            f"SELECT {_ATTEMPT} FROM attempts WHERE source = ? AND season = ? AND id <= ?"
            " AND scope ->> 'league_id' = ? AND scope ->> 'scoring_period' = ?"
            " AND NOT EXISTS (SELECT 1 FROM json_each(scope, '$.failed') WHERE key = ?)"
            " ORDER BY id",
            (LEAGUE, season, at, league_id, week, ROSTERS),
        ):
            yield _attempt(row)

    def matchup_changes(
        self, *, season: int, league_id: int, matchup: int, at: int
    ) -> Iterator[tuple[float, Any]]:
        """Earlier reads may have weekly scores that disappear after settlement."""
        for seen, record in self._connection.execute(
            "SELECT a.finished_at, l.record FROM league_state l JOIN attempts a ON a.id = l.attempt_id"
            " WHERE l.season = ? AND l.league_id = ? AND l.kind = 'matchup'"
            " AND l.id = ? AND l.attempt_id <= ? AND l.record IS NOT NULL"
            " ORDER BY l.attempt_id",
            (season, league_id, matchup, at),
        ):
            yield seen, json.loads(record)

    def result_changes(
        self, *, season: int, player_ids: Iterable[int], week: int, at: int
    ) -> Iterator[WeeklyChange]:
        """Each revision of the week's actual lines, at the time it was read."""
        players = tuple(player_ids)
        marks = ", ".join("?" * len(players))
        for player, seen, stats in self._connection.execute(
            "SELECT r.player_id, a.finished_at, r.stats FROM results r"
            " JOIN attempts a ON a.id = r.attempt_id"
            f" WHERE r.season = ? AND r.player_id IN ({marks})"
            " AND r.week = ? AND r.attempt_id <= ? ORDER BY r.attempt_id",
            (season, *players, week, at),
        ):
            yield WeeklyChange(
                player, week, seen, None if stats is None else _stat_line(stats)
            )

    def play_observations(
        self, *, season: int, game_id: int, at: int
    ) -> dict[int, tuple[float, float]]:
        """When each play first appeared and when it last changed."""
        return {
            play: (first, last)
            for play, first, last in self._connection.execute(
                "SELECT p.play_id, MIN(a.finished_at), MAX(a.finished_at)"
                " FROM plays p JOIN attempts a ON a.id = p.attempt_id"
                " WHERE p.season = ? AND p.game_id = ? AND p.attempt_id <= ?"
                " AND p.play IS NOT NULL GROUP BY p.play_id",
                (season, game_id, at),
            )
        }

    def last_attempt(self, *, source: str, at: int) -> Attempt | None:
        """The source's latest attempt at or before attempt `at`."""
        row = self._connection.execute(
            f"SELECT {_ATTEMPT} FROM attempts"
            " WHERE +source = ? AND id <= ? ORDER BY id DESC LIMIT 1",
            (source, at),
        ).fetchone()
        return None if row is None else _attempt(row)

    def last_kept(
        self, *, source: str, season: int, at: int, part: str | None = None
    ) -> Attempt | None:
        """The source's latest attempt this season at or before attempt `at`
        that kept what it read, whole or with a part of it failed. Naming a
        `part` passes over the attempts that part failed in."""
        row = self._connection.execute(
            f"SELECT {_ATTEMPT} FROM attempts"
            " WHERE +source = ? AND season = ? AND scope IS NOT NULL AND id <= ?"
            " AND NOT EXISTS"
            "  (SELECT 1 FROM json_each(attempts.scope, '$.failed') WHERE key = ?)"
            " ORDER BY id DESC LIMIT 1",
            (source, season, at, part),
        ).fetchone()
        return None if row is None else _attempt(row)

    def simulation_changes(
        self, *, season: int, league_id: int, team_ids: Iterable[int]
    ) -> tuple[SimulationChange, ...]:
        """Each run kept for these teams of the league this season, in the order
        kept."""
        wanted = sorted(set(team_ids))
        marks = ", ".join("?" * len(wanted))
        return tuple(
            SimulationChange(team_id, run, run_at, json.loads(results))
            for team_id, run, run_at, results in self._connection.execute(
                "SELECT team_id, run, run_at, results FROM simulations"
                f" WHERE season = ? AND league_id = ? AND team_id IN ({marks})"
                " ORDER BY attempt_id, rowid",
                (season, league_id, *wanted),
            )
        )

    def read_between(
        self, *, source: str, season: int, until: int | None = None
    ) -> tuple[float, float] | None:
        """The first and the latest successful read this season, up to attempt
        `until` where one is given, and nothing before one."""
        first, latest = self._connection.execute(
            "SELECT MIN(finished_at), MAX(finished_at) FROM attempts"
            " WHERE source = ? AND season = ? AND outcome = 'read'"
            " AND id <= COALESCE(?, id)",
            (source, season, until),
        ).fetchone()
        return None if first is None else (first, latest)

    def gaps(
        self, *, source: str, season: int, longer_than: float
    ) -> tuple[tuple[float, float], ...]:
        """Each stretch this season longer than `longer_than` seconds between
        one successful read and the next, as the two reads' times. A change
        first seen at a stretch's end may have come at any point during it."""
        return tuple(
            (before, after)
            for before, after in self._connection.execute(
                "SELECT before, finished_at FROM ("
                " SELECT finished_at,"
                " LAG(finished_at) OVER (ORDER BY finished_at) AS before"
                " FROM attempts WHERE source = ? AND season = ? AND outcome = 'read')"
                " WHERE finished_at - before > ? ORDER BY finished_at",
                (source, season, longer_than),
            )
        )

    def sources(self) -> tuple[SourceState, ...]:
        """Where each source that has made an attempt stands."""
        return tuple(
            SourceState(*row)
            for row in self._connection.execute(
                "WITH not_due AS (SELECT source, MAX(id) AS id FROM attempts"
                "  WHERE outcome = 'not_due' GROUP BY source)"
                " SELECT a.source, MAX(a.finished_at),"
                " MAX(CASE WHEN a.outcome = 'read' THEN a.finished_at END),"
                " MIN(CASE WHEN a.id > COALESCE(n.id, 0) THEN a.finished_at END)"
                " FROM attempts a LEFT JOIN not_due n ON n.source = a.source"
                " GROUP BY a.source ORDER BY a.source"
            )
        )

    def close(self) -> None:
        self._connection.close()


def open_history_store(path: Path, *, readonly: bool = False) -> SqliteHistory:
    return SqliteHistory(open_database(path, MIGRATIONS, readonly=readonly))
