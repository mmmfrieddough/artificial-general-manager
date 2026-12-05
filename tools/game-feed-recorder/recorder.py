"""Keep every version of each played game's public data: ESPN's game feed and nflverse play by play."""

import argparse
import csv
import gzip
import hashlib
import http.client
import io
import itertools
import json
import os
import sqlite3
import time
import traceback
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

SITE = "https://site.api.espn.com/apis/site/v2/sports/football/nfl"
RELEASE = "https://api.github.com/repos/nflverse/nflverse-data/releases/tags/pbp"
POLL_INTERVAL = 300
PBP_EVERY = 900
"""Seconds between checks of the nflverse release, inside GitHub's 60 unauthenticated
API requests an hour."""
DISCOVER_EVERY = 6 * 3600
"""Seconds between re-reads of every week's scoreboard, which list older games."""
READS_PER_POLL = 60
READ_PAUSE = 1.0
FAILURES_PER_POLL = 5
"""Failed feed reads after which a poll stops reading, so an outage costs a few
requests a poll rather than every due game's."""
RETRY_AFTER = 1800
"""Seconds before a game whose feed read failed is tried again, unless its own
interval is shorter."""
DAY = 86400
RECENT = 14 * DAY
GAME_LENGTH = 4 * 3600
"""A game not seen going final counts its age from this long after kickoff."""
SCHEDULE = ((DAY, 900), (4 * DAY, 3600), (RECENT, 6 * 3600), (float("inf"), DAY))
"""(age, seconds between reads of a game's feed until it reaches that age)."""
EASTERN = ZoneInfo("America/New_York")
BATCH_DAY, BATCH_START, BATCH_END = 2, 15, 20
"""ESPN republishes corrected games in a batch on Wednesday afternoons, US Eastern:
weekday 2, from 3 PM to 8 PM."""
REGULAR, PLAYOFFS = 2, 3
"""ESPN's season types for the games recorded; preseason games are not."""
WEEKS = [(REGULAR, week) for week in range(1, 19)] + [
    (PLAYOFFS, week) for week in range(1, 6)
]
"""ESPN numbers the Super Bowl as postseason week 5."""
FEED_KEYS = ("boxscore", "drives", "scoringPlays")
"""The parts of a game summary a postgame revision changes, and the only ones digested:
team records, odds, news and injury lists move for reasons unrelated to the game."""
MODEL_COLUMNS = {"ep", "cp", "cpoe", "xpass", "pass_oe", "success"}
FAILURES = (
    OSError,
    http.client.HTTPException,
    EOFError,
    ValueError,
    KeyError,
    TypeError,
    AttributeError,
    StopIteration,
    csv.Error,
    sqlite3.Error,
)
"""A failed or unreadable answer, a changed shape, or a failed database write."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS polls (
    polled_at          REAL NOT NULL,
    games              INTEGER NOT NULL,
    feed_reads         INTEGER NOT NULL,
    feed_changed       INTEGER NOT NULL,
    feed_failed        INTEGER NOT NULL,
    pbp_checked        INTEGER NOT NULL,
    pbp_games_changed  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
    game        TEXT PRIMARY KEY,
    season      INTEGER NOT NULL,
    season_type INTEGER NOT NULL,
    week        INTEGER NOT NULL,
    kickoff     REAL NOT NULL,
    final       INTEGER NOT NULL,
    final_seen  REAL
);
CREATE TABLE IF NOT EXISTS feed_reads (
    game    TEXT NOT NULL,
    read_at REAL NOT NULL,
    digest  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS feed_reads_by_game ON feed_reads (game, read_at);
CREATE TABLE IF NOT EXISTS feed_versions (
    game    TEXT NOT NULL,
    seen_at REAL NOT NULL,
    digest  TEXT NOT NULL,
    summary BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS feed_versions_by_game ON feed_versions (game, seen_at);
CREATE TABLE IF NOT EXISTS pbp_releases (
    checked_at REAL NOT NULL,
    season     INTEGER NOT NULL,
    updated_at TEXT NOT NULL,
    size       INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS pbp_versions (
    game               TEXT NOT NULL,
    seen_at            REAL NOT NULL,
    release_updated_at TEXT NOT NULL,
    digest             TEXT NOT NULL,
    plays              BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS pbp_versions_by_game ON pbp_versions (game, seen_at);
"""


@dataclass(slots=True)
class Game:
    season: int
    kickoff: float
    final: bool
    final_seen: float | None


def fetch(url: str, headers: Mapping[str, str] | None = None) -> bytes:
    request = urllib.request.Request(
        url, headers={"Accept-Encoding": "gzip", **(headers or {})}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        body: bytes = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    return body


def fetch_json(url: str, headers: Mapping[str, str] | None = None) -> Any:
    return json.loads(fetch(url, {"Accept": "application/json", **(headers or {})}))


def factual(column: str) -> bool:
    """False for nflverse's model columns, which change at every rebuild with no stat changing."""
    return not (
        "epa" in column
        or "wp" in column
        or column.endswith("_prob")
        or column.startswith("xyac")
        or column in MODEL_COLUMNS
    )


def in_batch(now: float) -> bool:
    local = datetime.fromtimestamp(now, EASTERN)
    return local.weekday() == BATCH_DAY and BATCH_START <= local.hour < BATCH_END


class Recorder:
    def __init__(self, path: str) -> None:
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)
        self.live: set[str] = set()
        self.last_failed: dict[str, float] = {}
        self.season_type = 0
        self.last_discover = 0.0
        self.last_pbp = 0.0
        self.load()

    def load(self) -> None:
        """Read the recorded state, at start and after a failed unit of work is rolled back."""
        self.games = {
            game: Game(season, kickoff, bool(final), final_seen)
            for game, season, kickoff, final, final_seen in self.db.execute(
                "SELECT game, season, kickoff, final, final_seen FROM games"
            )
        }
        self.active_year = max((game.season for game in self.games.values()), default=0)
        """The latest season recorded, which stays the one read through the offseason."""
        self.last_read: dict[str, float] = dict(
            self.db.execute("SELECT game, MAX(read_at) FROM feed_reads GROUP BY game")
        )
        self.feed_digest: dict[str, str] = dict(
            self.db.execute(
                "SELECT game, digest FROM feed_versions f WHERE seen_at ="
                " (SELECT MAX(seen_at) FROM feed_versions WHERE game = f.game)"
            )
        )
        self.pbp_digest: dict[str, str] = dict(
            self.db.execute(
                "SELECT game, digest FROM pbp_versions p WHERE seen_at ="
                " (SELECT MAX(seen_at) FROM pbp_versions WHERE game = p.game)"
            )
        )
        row = self.db.execute(
            "SELECT updated_at FROM pbp_releases ORDER BY checked_at DESC LIMIT 1"
        ).fetchone()
        self.release = row[0] if row else None

    def recover(self) -> None:
        self.db.rollback()
        self.load()

    def note_events(self, board: Any, now: float) -> None:
        for event in board.get("events", []):
            season = event["season"]
            if season["type"] not in (REGULAR, PLAYOFFS):
                continue
            game_id = str(event["id"])
            kickoff = datetime.fromisoformat(event["date"]).timestamp()
            game = self.games.get(game_id)
            if game is None:
                game = self.games[game_id] = Game(season["year"], kickoff, False, None)
                self.db.execute(
                    "INSERT INTO games VALUES (?, ?, ?, ?, ?, 0, NULL)",
                    (
                        game_id,
                        game.season,
                        season["type"],
                        event["week"]["number"],
                        kickoff,
                    ),
                )
                self.active_year = max(self.active_year, game.season)
            if not event["status"]["type"].get("completed"):
                self.live.add(game_id)
                if game.kickoff != kickoff:
                    game.kickoff = kickoff
                    self.db.execute(
                        "UPDATE games SET kickoff = ? WHERE game = ?",
                        (kickoff, game_id),
                    )
            elif not game.final:
                game.final = True
                if game_id in self.live:
                    game.final_seen = now
                self.db.execute(
                    "UPDATE games SET final = 1, final_seen = ? WHERE game = ?",
                    (game.final_seen, game_id),
                )

    def discover(self, now: float) -> None:
        board = fetch_json(SITE + "/scoreboard")
        # Outside the season the scoreboard can carry no season or week at all.
        season = board.get("season", {})
        self.season_type = season.get("type", 0)
        self.note_events(board, now)
        self.db.commit()
        current = (self.season_type, board.get("week", {}).get("number"))
        before = WEEKS[: WEEKS.index(current)] if current in WEEKS else []
        full = now - self.last_discover >= DISCOVER_EVERY
        missed = 0
        for kind, week in before if full else before[-1:]:
            try:
                self.note_events(
                    fetch_json(
                        SITE
                        + f"/scoreboard?seasontype={kind}&week={week}&dates={season['year']}"
                    ),
                    now,
                )
                self.db.commit()
            except FAILURES:
                # That week's games wait for its next read; the feeds of games already
                # known are still read this poll.
                traceback.print_exc()
                self.recover()
                missed += 1
        if full and not missed:
            self.last_discover = now

    def due(self, now: float) -> list[str]:
        offseason = self.season_type not in (REGULAR, PLAYOFFS)
        batch = in_batch(now)
        ranked = []
        for game_id, game in self.games.items():
            if not game.final or game.season != self.active_year:
                continue
            start = (
                game.kickoff + GAME_LENGTH
                if game.final_seen is None
                else game.final_seen
            )
            age = now - start
            if offseason and age >= RECENT:
                continue
            interval = next(gap for limit, gap in SCHEDULE if age < limit)
            if batch and age < RECENT:
                interval = min(interval, 3600)
            last = self.last_read.get(game_id, 0.0)
            if now - last < interval:
                continue
            if now - self.last_failed.get(game_id, 0.0) < min(interval, RETRY_AFTER):
                continue
            ranked.append((interval, last, game_id))
        return [game_id for _, _, game_id in sorted(ranked)[:READS_PER_POLL]]

    def read_feed(self, game: str) -> bool:
        summary = fetch_json(SITE + f"/summary?event={game}")
        at = time.time()
        core = json.dumps({key: summary.get(key) for key in FEED_KEYS}, sort_keys=True)
        digest = hashlib.sha256(core.encode()).hexdigest()
        changed = self.feed_digest.get(game) != digest
        self.db.execute("INSERT INTO feed_reads VALUES (?, ?, ?)", (game, at, digest))
        if changed:
            self.db.execute(
                "INSERT INTO feed_versions VALUES (?, ?, ?, ?)",
                (game, at, digest, gzip.compress(json.dumps(summary).encode())),
            )
        self.db.commit()
        self.last_read[game] = at
        self.feed_digest[game] = digest
        self.last_failed.pop(game, None)
        return changed

    def check_pbp(self, now: float) -> int:
        release = fetch_json(RELEASE, {"Accept": "application/vnd.github+json"})
        name = f"play_by_play_{self.active_year}.csv.gz"
        asset = next((a for a in release.get("assets", []) if a["name"] == name), None)
        if asset is None or asset["updated_at"] == self.release:
            return 0
        stored = self.store_pbp(
            fetch(asset["browser_download_url"]), asset["updated_at"], time.time()
        )
        self.db.execute(
            "INSERT INTO pbp_releases VALUES (?, ?, ?, ?)",
            (now, self.active_year, asset["updated_at"], asset["size"]),
        )
        self.db.commit()
        self.pbp_digest.update(stored)
        self.release = asset["updated_at"]
        return len(stored)

    def store_pbp(self, blob: bytes, updated_at: str, at: float) -> dict[str, str]:
        """Insert the rows of every game whose rows changed; return those games' digests.

        Relies on nflverse writing each game's rows together."""
        with gzip.open(io.BytesIO(blob), "rt", encoding="utf-8", newline="") as stream:
            rows = csv.reader(stream)
            header = next(rows)
            game_at = header.index("game_id")
            keep = [i for i, column in enumerate(header) if factual(column)]
            complete = (row for row in rows if len(row) == len(header))
            stored: dict[str, str] = {}
            seen: set[str] = set()
            for game, group in itertools.groupby(
                complete, key=lambda row: row[game_at]
            ):
                if game in seen:
                    raise ValueError(f"the rows of {game} are not together in the file")
                seen.add(game)
                plays = list(group)
                text = "".join(
                    "\x1f".join(row[i] for i in keep) + "\n" for row in plays
                )
                digest = hashlib.sha256(text.encode()).hexdigest()
                if self.pbp_digest.get(game) == digest:
                    continue
                buffer = io.StringIO()
                writer = csv.writer(buffer)
                writer.writerow(header)
                writer.writerows(plays)
                self.db.execute(
                    "INSERT INTO pbp_versions VALUES (?, ?, ?, ?, ?)",
                    (
                        game,
                        at,
                        updated_at,
                        digest,
                        gzip.compress(buffer.getvalue().encode()),
                    ),
                )
                stored[game] = digest
        return stored


def poll(recorder: Recorder) -> bool:
    """One poll; True when it is healthy enough to ping."""
    now = time.time()
    recorder.discover(now)
    reads = changed = failed = 0
    for game in recorder.due(now):
        try:
            changed += recorder.read_feed(game)
            reads += 1
        except FAILURES:
            traceback.print_exc()
            recorder.recover()
            recorder.last_failed[game] = time.time()
            failed += 1
            if failed >= FAILURES_PER_POLL:
                break
        time.sleep(READ_PAUSE)
    checked = pbp_changed = 0
    if now - recorder.last_pbp >= PBP_EVERY:
        try:
            pbp_changed = recorder.check_pbp(now)
            recorder.last_pbp = now
            checked = 1
        except FAILURES:
            # Checked again next poll; the poll is recorded but not pinged.
            traceback.print_exc()
            recorder.recover()
            checked = -1
    games = len(recorder.games)
    recorder.db.execute(
        "INSERT INTO polls VALUES (?, ?, ?, ?, ?, ?, ?)",
        (now, games, reads, changed, failed, checked, pbp_changed),
    )
    recorder.db.commit()
    summary = f"{games} games: {reads} feeds read, {changed} changed, {failed} failed"
    if checked == 1:
        summary += f"; play by play checked, {pbp_changed} games changed"
    elif checked == -1:
        summary += "; play by play check failed"
    print(summary, flush=True)
    return checked != -1 and (reads > 0 or not failed)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", help="SQLite database, created if missing")
    parser.add_argument("--once", action="store_true", help="poll once and exit")
    parser.add_argument(
        "--ping",
        default=os.environ.get("PING_URL"),
        help="Healthchecks ping URL (default: PING_URL)",
    )
    args = parser.parse_args()

    recorder = Recorder(args.database)
    while True:
        try:
            if poll(recorder) and args.ping:
                urllib.request.urlopen(args.ping, timeout=10).close()
        except FAILURES:
            # An unreadable scoreboard, a network failure or a changed shape; the
            # next poll tries again.
            traceback.print_exc()
            recorder.recover()
        if args.once:
            return
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
