"""Record every change ESPN makes to a played game's statistics, and to a league's results."""

import argparse
import gzip
import http.client
import json
import os
import sqlite3
import time
import traceback
import urllib.request
from collections.abc import Mapping
from typing import Any

GAME = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl"
DEFAULTS = GAME + "/seasons/{season}/segments/0/leaguedefaults/3"
"""ESPN's PPR league template, readable without logging in. Its stat lines are
the ones every league scores from."""
LEAGUE = GAME + "/seasons/{season}/segments/0/leagues/{league}"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36"
)
POLL_INTERVAL = 1800
GAMES_BACK = 4
"""How many of each player's most recent games a read carries. A correction to
an older game than that goes unseen."""
ACTUAL, ONE_GAME = 0, 1
"""`statSourceId` and `statSplitTypeId` of a played game's line."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS polls (
    polled_at      REAL NOT NULL,
    season         INTEGER NOT NULL,
    scoring_period INTEGER NOT NULL,
    lines          INTEGER NOT NULL,
    changed        INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS lines (
    seen_at        REAL NOT NULL,
    season         INTEGER NOT NULL,
    scoring_period INTEGER NOT NULL,
    player_id      INTEGER NOT NULL,
    game           TEXT NOT NULL,
    applied_total  REAL,
    stats          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS lines_by_game ON lines (season, player_id, game, seen_at);
CREATE TABLE IF NOT EXISTS matchups (
    seen_at        REAL NOT NULL,
    season         INTEGER NOT NULL,
    matchup        INTEGER NOT NULL,
    result         TEXT NOT NULL
);
"""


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


class Recorder:
    def __init__(self, path: str) -> None:
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)
        self.lines: dict[tuple[int, int, str], str] = {
            (season, player, game): stats
            for season, player, game, stats in self.db.execute(
                "SELECT season, player_id, game, stats FROM lines l WHERE seen_at ="
                " (SELECT MAX(seen_at) FROM lines WHERE season = l.season"
                " AND player_id = l.player_id AND game = l.game)"
            )
        }
        self.matchups: dict[tuple[int, int], str] = {
            (season, matchup): result
            for season, matchup, result in self.db.execute(
                "SELECT season, matchup, result FROM matchups m WHERE seen_at ="
                " (SELECT MAX(seen_at) FROM matchups WHERE season = m.season"
                " AND matchup = m.matchup)"
            )
        }

    def record_lines(self, season: int, payload: Any, at: float) -> tuple[int, int]:
        seen = changed = 0
        for entry in payload["players"]:
            for line in entry["player"].get("stats", []):
                if (
                    line.get("statSourceId") != ACTUAL
                    or line.get("statSplitTypeId") != ONE_GAME
                    or line.get("seasonId") != season
                ):
                    continue
                seen += 1
                key = (season, entry["player"]["id"], str(line.get("externalId")))
                stats = json.dumps(line.get("stats", {}), sort_keys=True)
                if self.lines.get(key) == stats:
                    continue
                self.lines[key] = stats
                changed += 1
                self.db.execute(
                    "INSERT INTO lines VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        at,
                        season,
                        line["scoringPeriodId"],
                        key[1],
                        key[2],
                        line.get("appliedTotal"),
                        stats,
                    ),
                )
        return seen, changed

    def record_matchups(self, season: int, payload: Any, at: float) -> int:
        changed = 0
        for matchup in payload.get("schedule", []):
            sides = {
                side: {
                    "teamId": matchup[side].get("teamId"),
                    "totalPoints": matchup[side].get("totalPoints"),
                    "pointsByScoringPeriod": matchup[side].get("pointsByScoringPeriod"),
                }
                for side in ("home", "away")
                if side in matchup
            }
            result = json.dumps(
                {
                    **sides,
                    "matchupPeriodId": matchup.get("matchupPeriodId"),
                    "winner": matchup.get("winner"),
                },
                sort_keys=True,
            )
            key = (season, matchup["id"])
            if self.matchups.get(key) == result:
                continue
            self.matchups[key] = result
            changed += 1
            self.db.execute(
                "INSERT INTO matchups VALUES (?, ?, ?, ?)", (at, season, key[1], result)
            )
        return changed


def poll(recorder: Recorder, league: int | None, cookie: str | None) -> None:
    game = fetch(GAME)
    season = game["currentSeason"]["id"]
    period = game["currentSeason"]["currentScoringPeriod"]["id"]
    fantasy_filter = {
        "players": {"filterStatsForTopScoringPeriodIds": {"value": GAMES_BACK}}
    }
    payload = fetch(
        DEFAULTS.format(season=season)
        + f"?view=kona_player_info&scoringPeriodId={period}",
        {"X-Fantasy-Filter": json.dumps(fantasy_filter)},
    )
    at = time.time()
    seen, changed = recorder.record_lines(season, payload, at)
    recorder.db.execute(
        "INSERT INTO polls VALUES (?, ?, ?, ?, ?)", (at, season, period, seen, changed)
    )
    print(f"period {period}: {seen} lines, {changed} changed", flush=True)
    recorder.db.commit()
    if league is not None and cookie is not None:
        results = fetch(
            LEAGUE.format(season=season, league=league) + "?view=mMatchupScore",
            {"Cookie": cookie},
        )
        moved = recorder.record_matchups(season, results, time.time())
        print(f"league results: {moved} changed", flush=True)
    recorder.db.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", help="SQLite database, created if missing")
    parser.add_argument("--once", action="store_true", help="poll once and exit")
    parser.add_argument(
        "--league",
        type=int,
        default=os.environ.get("LEAGUE"),
        help="a league whose matchup results to record, read with the ESPN_SWID and ESPN_S2 cookies in the environment",
    )
    parser.add_argument(
        "--ping", default=os.environ.get("PING_URL"), help="Healthchecks ping URL"
    )
    args = parser.parse_args()
    swid, s2 = os.environ.get("ESPN_SWID"), os.environ.get("ESPN_S2")
    cookie = f"SWID={swid}; espn_s2={s2}" if swid and s2 else None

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
            # shape; the next poll tries again.
            traceback.print_exc()
        if args.once:
            return
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
