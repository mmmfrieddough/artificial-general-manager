"""Record when ESPN changes each player's weekly projection.

Supplies the observations behind ADR 0080.
"""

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

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36"
)
POLL_INTERVAL = 300
WEEKS = 3
LAST_PROJECTED_WEEK = 18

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
    points         REAL
);
"""


class Recorder:
    """A row per week read, and a row only where a projection changed.

    Null is a projection ESPN withdrew.
    """

    def __init__(self, path: str) -> None:
        self._connection = sqlite3.connect(path, isolation_level=None)
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)
        self._latest: dict[tuple[int, int, int], float | None] = {
            (season, period, player_id): points
            for season, period, player_id, points in self._connection.execute(
                "SELECT season, scoring_period, player_id, points"
                " FROM projections ORDER BY rowid"
            )
        }

    def record(
        self,
        *,
        season: int,
        scoring_period: int,
        points: Mapping[int, float | None],
        at: float,
    ) -> int:
        # An unseen player compares as None, so one first seen unprojected
        # keeps no row.
        changed = [
            (player_id, value)
            for player_id, value in points.items()
            if self._latest.get((season, scoring_period, player_id)) != value
        ]
        with self._connection:
            self._connection.execute("BEGIN")
            self._connection.executemany(
                "INSERT INTO projections"
                " (seen_at, season, scoring_period, player_id, points)"
                " VALUES (?, ?, ?, ?, ?)",
                [
                    (at, season, scoring_period, player_id, value)
                    for player_id, value in changed
                ],
            )
            self._connection.execute(
                "INSERT INTO polls (polled_at, season, scoring_period, players)"
                " VALUES (?, ?, ?, ?)",
                (at, season, scoring_period, len(points)),
            )
        for player_id, value in changed:
            self._latest[(season, scoring_period, player_id)] = value
        return len(changed)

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


def projections(payload: Any, stat_id: str) -> dict[int, float | None]:
    """Each player's projection under `stat_id`, None where ESPN has none.

    A record with no stat components carries a total of zero that means no
    projection rather than a projected zero.
    """
    points: dict[int, float | None] = {}
    for entry in payload["players"]:
        player = entry["player"]
        line = next((s for s in player.get("stats") or () if s["id"] == stat_id), None)
        points[player["id"]] = line["appliedTotal"] if line and line["stats"] else None
    return points


def poll(recorder: Recorder) -> None:
    game = fetch(GAME)
    season = game["currentSeason"]["id"]
    first = game["currentSeason"]["currentScoringPeriod"]["id"]
    for week in range(first, min(first + WEEKS, LAST_PROJECTED_WEEK + 1)):
        stat_id = f"11{season}{week}"
        # ESPN refuses a recent-results window of zero, and naming the
        # projection is what keeps it in a response the window otherwise fills.
        fantasy_filter = {
            "players": {
                "filterStatsForTopScoringPeriodIds": {
                    "value": 1,
                    "additionalValue": [stat_id],
                }
            }
        }
        payload = fetch(
            DEFAULTS.format(season=season)
            + f"?view=kona_player_info&scoringPeriodId={week}",
            {"X-Fantasy-Filter": json.dumps(fantasy_filter)},
        )
        points = projections(payload, stat_id)
        changed = recorder.record(
            season=season, scoring_period=week, points=points, at=time.time()
        )
        print(f"week {week}: {len(points)} players, {changed} changed", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", help="SQLite file to record into")
    parser.add_argument(
        "--ping", default=os.environ.get("PING_URL"), help="Healthchecks ping URL"
    )
    parser.add_argument("--once", action="store_true", help="poll once and exit")
    args = parser.parse_args()

    recorder = Recorder(args.database)
    while True:
        try:
            poll(recorder)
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
            # shape: logged and retried on the next poll. A silence long enough
            # to matter is what the ping check is for.
            traceback.print_exc(file=sys.stdout)
            sys.stdout.flush()
        if args.once:
            break
        time.sleep(POLL_INTERVAL)
    recorder.close()


if __name__ == "__main__":
    main()
