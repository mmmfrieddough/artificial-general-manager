"""Record public Sleeper NFL forecasts, usage, and availability for a regular season."""

import argparse
import gzip
import hashlib
import http.client
import json
import os
import sqlite3
import time
import urllib.error
import urllib.request
import zlib
from email.utils import parsedate_to_datetime

INTERVAL = 300
PLAYERS = "v1/players/nfl"
TEAMS = [
    "ARI",
    "ATL",
    "BAL",
    "BUF",
    "CAR",
    "CHI",
    "CIN",
    "CLE",
    "DAL",
    "DEN",
    "DET",
    "GB",
    "HOU",
    "IND",
    "JAX",
    "KC",
    "LAC",
    "LAR",
    "LV",
    "MIA",
    "MIN",
    "NE",
    "NO",
    "NYG",
    "NYJ",
    "PHI",
    "PIT",
    "SEA",
    "SF",
    "TB",
    "TEN",
    "WAS",
]

SCHEMA = """
PRAGMA page_size = 16384;
CREATE TABLE IF NOT EXISTS bodies(
    hash TEXT PRIMARY KEY, data BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS reads(
    id INTEGER PRIMARY KEY, path TEXT NOT NULL, started REAL NOT NULL, finished REAL NOT NULL,
    status INTEGER, etag TEXT, age TEXT, server_date TEXT, cache_control TEXT, bytes INTEGER,
    hash TEXT, failure TEXT, resume REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS records(
    path TEXT NOT NULL, subject TEXT NOT NULL, read INTEGER NOT NULL REFERENCES reads(id),
    updated INTEGER, value TEXT,
    PRIMARY KEY(path,subject,read)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS by_path ON reads(path,id);
CREATE INDEX IF NOT EXISTS by_resume ON reads(resume);
"""


def sources(season: int, weeks: list[int]):
    for kind in ("projections", "stats"):
        for week in [*weeks, None]:
            suffix = f"/{week}" if week else ""
            yield f"{kind}/nfl/{season}{suffix}?season_type=regular", INTERVAL
    yield "v1/state/nfl", INTERVAL
    yield f"schedule/nfl/regular/{season}", INTERVAL
    for week in weeks:
        yield f"players/nfl/research/regular/{season}/{week}", INTERVAL
    for action in ("add", "drop"):
        yield f"v1/players/nfl/trending/{action}?lookback_hours=24&limit=100", INTERVAL
    yield PLAYERS, 86400
    for team in TEAMS:
        yield f"players/nfl/{team}/depth_chart", 3600


def validate(path: str, value: object) -> None:
    parts = path.split("?")[0].split("/")
    kind = parts[0]
    if kind in ("projections", "stats"):
        category = "proj" if kind == "projections" else "stat"
        week = int(parts[3]) if len(parts) == 4 else None
        if not isinstance(value, list) or any(
            row.get("category") != category
            or row.get("season") != parts[2]
            or row.get("week") != week
            or row.get("season_type") != "regular"
            or not row.get("player_id")
            for row in value
        ):
            raise ValueError("wrong player series")
        # Empty actuals are normal before kickoff. ADP-only entries are not forecasts.
        if kind == "projections" and not any(
            "pts_ppr" in (row.get("stats") or {}) for row in value
        ):
            raise ValueError("no scored projections")
    elif path.startswith("players/nfl/research/") and value is None:
        return  # Future ownership is published as JSON null.
    elif "/trending/" in path or kind == "schedule":
        if not isinstance(value, list) or (kind == "schedule" and not value):
            raise ValueError("expected list")
    elif not isinstance(value, dict) or not value or "error" in value:
        raise ValueError("expected mapping")


def save(
    db: sqlite3.Connection,
    path: str,
    read: int,
    rows: dict[str, tuple[int | None, str]],
    whole: bool,
) -> None:
    """Keep the rows that differ from the last ones held, and any that went away."""
    held = {
        subject: value
        for subject, value, _ in db.execute(
            "SELECT subject,value,max(read) FROM records WHERE path=? GROUP BY subject",
            (path,),
        )
    }
    changed = [
        (path, subject, read, updated, value)
        for subject, (updated, value) in rows.items()
        if held.get(subject) != value
    ]
    if whole:
        changed += [
            (path, subject, read, None, None)
            for subject, value in held.items()
            if value is not None and subject not in rows
        ]
    db.executemany("INSERT INTO records VALUES (?,?,?,?,?)", changed)


def save_series(db: sqlite3.Connection, path: str, read: int, series: list) -> None:
    lines, players = {}, {}
    for row in series:
        subject = row["player_id"]
        # Every job restamps rows it did not change.
        updated = row.pop("updated_at", None)
        row.pop("last_modified", None)
        # Each week's file repeats the player beside his line, some a poll behind.
        if player := row.pop("player", None):
            players[subject] = (
                None,
                json.dumps(player, sort_keys=True, separators=(",", ":")),
            )
        lines[subject] = (
            updated,
            json.dumps(row, sort_keys=True, separators=(",", ":")),
        )
    if len(lines) != len(series):
        print(f"{path}: {len(series) - len(lines)} repeated players", flush=True)
    save(db, path, read, lines, whole=True)
    save(db, "player", read, players, whole=False)


def cooldown(status: int | None, retry: str | None, now: float) -> float:
    delay = 3600 if status in (401, 403, 429) else 0
    if retry:
        try:
            delay = max(
                delay,
                int(retry)
                if retry.isdecimal()
                else parsedate_to_datetime(retry).timestamp() - now,
            )
        except (ValueError, TypeError, OverflowError):
            delay = max(delay, INTERVAL)
    return now + delay


def record(db: sqlite3.Connection, path: str, interval: int) -> tuple[bool, bool]:
    started = time.time()
    previous = db.execute(
        "SELECT finished,etag,hash FROM reads WHERE path=? ORDER BY id DESC LIMIT 1",
        (path,),
    ).fetchone()
    headers = {"Accept-Encoding": "gzip"}
    if previous:
        finished, validator, prior = previous
        if interval > INTERVAL and started < finished + interval:
            # A skipped retry must not clear a previous failure.
            return prior is not None, False
        if validator and prior:
            headers["If-None-Match"] = validator

    request = urllib.request.Request("https://api.sleeper.app/" + path, headers=headers)
    status = size = digest = failure = data = series = None
    response_headers = {}
    try:
        try:
            response = urllib.request.urlopen(request, timeout=20)
        except urllib.error.HTTPError as exc:
            # urllib raises even for a successful cache revalidation (304).
            response = exc
        with response:
            status = response.status
            response_headers = response.headers
            if status == 304 and "If-None-Match" in headers:
                digest = prior
            elif status == 200:
                wire = response.read()
                size = len(wire)
                compressed = response_headers.get("Content-Encoding") == "gzip"
                raw = gzip.decompress(wire) if compressed else wire
                value = json.loads(raw)
                validate(path, value)
                digest = hashlib.sha256(raw).hexdigest()
                if path.startswith(("projections/", "stats/")):
                    series = value
                else:
                    data = wire if compressed else gzip.compress(raw, compresslevel=2)
            else:
                failure = f"HTTP {status}"
    except (
        OSError,
        EOFError,
        http.client.HTTPException,
        zlib.error,
        ValueError,
        TypeError,
        AttributeError,
    ) as exc:
        failure = type(exc).__name__
        digest = None

    finished = time.time()
    resume = (
        cooldown(status, response_headers.get("Retry-After"), finished)
        if failure
        else finished
    )
    etag = response_headers.get("ETag")
    if status == 304 and digest and not etag:
        etag = validator
    with db:
        if data is not None and digest:
            db.execute("INSERT OR IGNORE INTO bodies VALUES (?,?)", (digest, data))
        read = db.execute(
            """INSERT INTO reads
            (path,started,finished,status,etag,age,server_date,cache_control,bytes,hash,failure,resume)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                path,
                started,
                finished,
                status,
                etag,
                response_headers.get("Age"),
                response_headers.get("Date"),
                response_headers.get("Cache-Control"),
                size,
                digest,
                failure,
                resume,
            ),
        ).lastrowid
        if series is not None and read:
            save_series(db, path, read, series)
    if failure:
        print(f"{path}: {failure}", flush=True)
    return failure is None, resume > finished


def poll(db: sqlite3.Connection, season: int, weeks: list[int]) -> bool:
    ok = True
    for path, interval in sources(season, weeks):
        success, stop = record(db, path, interval)
        if stop:
            return False
        ok &= success
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database")
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument(
        "--weeks", type=int, choices=range(1, 19), nargs="+", required=True
    )
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    db = sqlite3.connect(args.database)
    db.executescript(SCHEMA)
    weeks = sorted(set(args.weeks))
    first = next(sources(args.season, weeks))[0]
    while True:
        # The first request marks the poll start. A cooldown on any path
        # delays the whole poll, even across restarts.
        due = db.execute(
            """SELECT max(coalesce((SELECT max(resume) FROM reads),0),
               coalesce((SELECT started FROM reads WHERE path=? ORDER BY id DESC LIMIT 1),0)+?)""",
            (first, INTERVAL),
        ).fetchone()[0]
        if due > time.time():
            if args.once:
                print("Not due yet")
                return 1
            time.sleep(max(0, due - time.time()))
        ok = poll(db, args.season, weeks)
        print("Poll complete" if ok else "Poll incomplete", flush=True)
        if ok and (url := os.getenv("PING_URL")):
            try:
                urllib.request.urlopen(url, timeout=10).close()
            except (OSError, ValueError, http.client.HTTPException):
                print("Healthcheck failed", flush=True)
        if args.once:
            return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
