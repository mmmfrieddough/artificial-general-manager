"""Record when ESPN changes each player's projections and injury status."""

import argparse
import gzip
import http.client
import json
import os
import sqlite3
import sys
import time
import traceback
import urllib.request
from collections.abc import Mapping
from typing import Any

GAME = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl"
DEFAULTS = GAME + "/seasons/{season}/segments/0/leaguedefaults/3"
"""ESPN's PPR league template, readable without logging in. Its projections
share their stat lines with every league's, so they change at the same moment."""
LEAGUE = GAME + "/seasons/{season}/segments/0/leagues/{league}"
"""Opponent ratings come only from a league, and only to one of its members."""

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36"
)
POLL_INTERVAL = 300
RATED_WEEKS = 4
LAST_PROJECTED_WEEK = 18
REST_OF_SEASON = 0
"""The scoring period ESPN files the rest-of-season projection under, and the
one it is recorded under here."""
SEASON = -1
"""Where the season projection is recorded. ESPN files it under period 0 too,
so it needs a key of its own."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS polls (
    polled_at      REAL NOT NULL,
    season         INTEGER NOT NULL,
    scoring_period INTEGER NOT NULL,
    players        INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS projections (
    seen_at        REAL NOT NULL,
    season         INTEGER NOT NULL,
    scoring_period INTEGER NOT NULL,
    player_id      INTEGER NOT NULL,
    points         REAL,
    pro_team_id    INTEGER,
    stats          TEXT
);
CREATE TABLE IF NOT EXISTS statuses (
    seen_at        REAL NOT NULL,
    season         INTEGER NOT NULL,
    player_id      INTEGER NOT NULL,
    injury_status  TEXT
);
CREATE TABLE IF NOT EXISTS ratings (
    seen_at        REAL NOT NULL,
    season         INTEGER NOT NULL,
    scoring_period INTEGER NOT NULL,
    ratings        TEXT NOT NULL
);
"""
ADDED_COLUMNS = {"pro_team_id": "INTEGER", "stats": "TEXT"}

type Line = tuple[int | None, float | None, str | None]
"""A player's NFL team, projected points, and projected stat components as
JSON, at one read."""


class Recorder:
    """A row per week read, and a row only where a projection or the ratings
    changed.

    Null points are a projection ESPN withdrew.
    """

    def __init__(self, path: str) -> None:
        self._connection = sqlite3.connect(path, isolation_level=None)
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)
        present = {
            row[1] for row in self._connection.execute("PRAGMA table_info(projections)")
        }
        for column, kind in ADDED_COLUMNS.items():
            if column not in present:
                self._connection.execute(
                    f"ALTER TABLE projections ADD COLUMN {column} {kind}"
                )
        self._latest: dict[tuple[int, int, int], tuple[float | None, str | None]] = {
            (season, period, player_id): (points, stats)
            for season, period, player_id, points, stats in self._connection.execute(
                "SELECT season, scoring_period, player_id, points, stats"
                " FROM projections ORDER BY rowid"
            )
        }
        self._statuses: dict[tuple[int, int], str | None] = {
            (season, player_id): status
            for season, player_id, status in self._connection.execute(
                "SELECT season, player_id, injury_status FROM statuses ORDER BY rowid"
            )
        }
        self._ratings: dict[tuple[int, int], str] = {
            (season, period): ratings
            for season, period, ratings in self._connection.execute(
                "SELECT season, scoring_period, ratings FROM ratings ORDER BY rowid"
            )
        }

    def record(
        self,
        *,
        season: int,
        scoring_period: int,
        lines: Mapping[int, Line],
        at: float,
    ) -> int:
        # Only points and stats decide a change; the team is stored with one
        # but never makes one. An unseen player compares as no projection, so
        # one first seen unprojected keeps no row.
        changed = [
            (player_id, line)
            for player_id, line in lines.items()
            if self._latest.get((season, scoring_period, player_id), (None, None))
            != line[1:]
        ]
        with self._connection:
            self._connection.execute("BEGIN")
            self._connection.executemany(
                "INSERT INTO projections (seen_at, season, scoring_period,"
                " player_id, points, pro_team_id, stats)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (at, season, scoring_period, player_id, points, team, stats)
                    for player_id, (team, points, stats) in changed
                ],
            )
            self._connection.execute(
                "INSERT INTO polls (polled_at, season, scoring_period, players)"
                " VALUES (?, ?, ?, ?)",
                (at, season, scoring_period, len(lines)),
            )
        for player_id, line in changed:
            self._latest[(season, scoring_period, player_id)] = line[1:]
        return len(changed)

    def record_statuses(
        self, *, season: int, statuses: Mapping[int, str | None], at: float
    ) -> int:
        # As with projections, an unseen player compares as no status.
        changed = [
            (player_id, status)
            for player_id, status in statuses.items()
            if self._statuses.get((season, player_id)) != status
        ]
        with self._connection:
            self._connection.execute("BEGIN")
            self._connection.executemany(
                "INSERT INTO statuses (seen_at, season, player_id, injury_status)"
                " VALUES (?, ?, ?, ?)",
                [(at, season, player_id, status) for player_id, status in changed],
            )
        for player_id, status in changed:
            self._statuses[(season, player_id)] = status
        return len(changed)

    def record_ratings(
        self, *, season: int, scoring_period: int, ratings: str, at: float
    ) -> bool:
        if self._ratings.get((season, scoring_period)) == ratings:
            return False
        self._connection.execute(
            "INSERT INTO ratings (seen_at, season, scoring_period, ratings)"
            " VALUES (?, ?, ?, ?)",
            (at, season, scoring_period, ratings),
        )
        self._ratings[(season, scoring_period)] = ratings
        return True

    def close(self) -> None:
        self._connection.close()


def fetch(url: str, headers: Mapping[str, str] | None = None) -> Any:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            **(headers or {}),
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    return json.loads(body)


def projections(payload: Any, stat_id: str) -> dict[int, Line]:
    """Each player's line under `stat_id`, with no projection where ESPN has none.

    A record with no stat components carries a total of zero that means no
    projection rather than a projected zero.
    """
    lines: dict[int, Line] = {}
    for entry in payload["players"]:
        player = entry["player"]
        record = next(
            (s for s in player.get("stats") or () if s["id"] == stat_id), None
        )
        if record and record["stats"]:
            points, stats = record["appliedTotal"], canonical(record["stats"])
        else:
            points, stats = None, None
        lines[player["id"]] = (player.get("proTeamId"), points, stats)
    return lines


def statuses(payload: Any) -> dict[int, str | None]:
    return {
        entry["player"]["id"]: entry["player"].get("injuryStatus")
        for entry in payload["players"]
    }


def canonical(value: Any) -> str:
    """One spelling per value, so an unchanged block compares equal."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def poll(recorder: Recorder, league: int | None, cookie: str | None) -> None:
    game = fetch(GAME)
    season = game["currentSeason"]["id"]
    first = game["currentSeason"]["currentScoringPeriod"]["id"]
    # Source 1 (projected), then split and its id: split 1 a week, 0 the
    # season, 2 the rest of it.
    wanted = {
        week: f"11{season}{week}" for week in range(first, LAST_PROJECTED_WEEK + 1)
    }
    wanted |= {SEASON: f"10{season}", REST_OF_SEASON: f"12{season}"}
    # The template answers every id named in one read, where a league answers
    # only the week asked for. ESPN refuses a recent-results window of zero,
    # and naming the projections is what keeps them in a response the window
    # otherwise fills.
    fantasy_filter = {
        "players": {
            "filterStatsForTopScoringPeriodIds": {
                "value": 1,
                "additionalValue": list(wanted.values()),
            }
        }
    }
    payload = fetch(
        DEFAULTS.format(season=season)
        + f"?view=kona_player_info&scoringPeriodId={first}",
        {"X-Fantasy-Filter": json.dumps(fantasy_filter)},
    )
    for period, stat_id in wanted.items():
        lines = projections(payload, stat_id)
        changed = recorder.record(
            season=season, scoring_period=period, lines=lines, at=time.time()
        )
        print(f"period {period}: {len(lines)} players, {changed} changed", flush=True)
    changed = recorder.record_statuses(
        season=season, statuses=statuses(payload), at=time.time()
    )
    print(f"injury status: {changed} changed", flush=True)
    # Last, because the projections need no login: cookies ESPN has stopped
    # accepting then fail only the ratings.
    if league is not None and cookie is not None:
        for week in range(first, min(first + RATED_WEEKS, LAST_PROJECTED_WEEK + 1)):
            answer = fetch(
                LEAGUE.format(season=season, league=league)
                + f"?view=mPositionalRatings&scoringPeriodId={week}",
                {"Cookie": cookie},
            )
            if recorder.record_ratings(
                season=season,
                scoring_period=week,
                ratings=canonical(answer["positionAgainstOpponent"]),
                at=time.time(),
            ):
                print(f"week {week}: ratings changed", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", help="SQLite file to record into")
    parser.add_argument(
        "--ping", default=os.environ.get("PING_URL"), help="Healthchecks ping URL"
    )
    parser.add_argument("--once", action="store_true", help="poll once and exit")
    parser.add_argument("--league", type=int, help="league to read ratings from")
    parser.add_argument(
        "--cookies", help='JSON file of a member\'s {"swid": ..., "espn_s2": ...}'
    )
    args = parser.parse_args()
    if (args.league is None) != (args.cookies is None):
        parser.error("--league and --cookies go together")
    cookie = None
    if args.cookies:
        with open(args.cookies, encoding="utf-8") as file:
            pair = json.load(file)
        cookie = f"SWID={pair['swid']}; espn_s2={pair['espn_s2']}"

    recorder = Recorder(args.database)
    while True:
        try:
            poll(recorder, args.league, cookie)
            if args.ping:
                urllib.request.urlopen(args.ping, timeout=10).close()
        except (
            OSError,
            http.client.HTTPException,
            EOFError,
            ValueError,
            KeyError,
            TypeError,
            sqlite3.Error,
        ):
            # Network failures, a cut-off or unreadable answer, or a changed
            # shape. The ping check is what notices these persisting.
            traceback.print_exc(file=sys.stdout)
            sys.stdout.flush()
        if args.once:
            break
        time.sleep(POLL_INTERVAL)
    recorder.close()


if __name__ == "__main__":
    main()
