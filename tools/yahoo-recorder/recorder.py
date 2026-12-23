"""Record revisions to Yahoo Fantasy Football's public player pool and weekly lines."""

import argparse
import gzip
import http.client
import json
import math
import os
import re
import sqlite3
import time
import urllib.request
import zlib
from datetime import UTC
from email.utils import parsedate_to_datetime
from typing import Any

HOST = "pub-api-ro.fantasysports.yahoo.com"
INTERVAL = 300
POOL_LIMIT = 5000
# One week can occupy several megabytes after decompression.
BATCH = 3
Key = tuple[str, int, str]
Facts = dict[Key, Any]


class BadRead(ValueError):
    """A reason safe to log without reproducing any part of a response body."""


def encoded(value: Any) -> str:
    # SQLite compares version values as text, so key order must be stable.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def retry_delay(value: str) -> float:
    if value.isdigit():
        return float(value)
    try:
        at = parsedate_to_datetime(value)
        if at.tzinfo is None:
            at = at.replace(tzinfo=UTC)
        return at.timestamp() - time.time()
    except (TypeError, ValueError, OverflowError):
        return 0


class Reader:
    def __init__(self) -> None:
        self.cache: dict[str, tuple[dict[str, str], bytes]] = {}
        self.reads: list[dict[str, Any]] = []
        self.delay = INTERVAL

    def read(self, path: str) -> dict:
        headers = {"Accept-Encoding": "gzip"}
        if path in self.cache:
            headers.update(self.cache[path][0])
        log: dict[str, Any] = {"start": time.time()}
        self.reads.append(log)
        connection = http.client.HTTPSConnection(HOST, timeout=40)
        try:
            connection.request(
                "GET", "/fantasy/v2/" + path + "?format=json_f", headers=headers
            )
            response = connection.getresponse()
            age = response.getheader("Age", "")
            log.update(
                status=response.status, age=int(age) if age.isdecimal() else None
            )
            if response.status == 304 and path in self.cache:
                raw = gzip.decompress(self.cache[path][1])
                log["wire"] = 0
            elif response.status == 200:
                body = response.read()
                log["wire"] = len(body)
                compressed = response.getheader("Content-Encoding") == "gzip"
                raw = gzip.decompress(body) if compressed else body
                validators = {}
                for field, condition in (
                    ("ETag", "If-None-Match"),
                    ("Last-Modified", "If-Modified-Since"),
                ):
                    if tag := response.getheader(field):
                        validators[condition] = tag
                if validators:
                    self.cache[path] = (
                        validators,
                        body if compressed else gzip.compress(raw, 1),
                    )
                else:
                    self.cache.pop(path, None)
            else:
                if response.status in (401, 403, 429, 999):
                    self.delay = 3600
                self.delay = max(
                    self.delay, retry_delay(response.getheader("Retry-After", ""))
                )
                raise BadRead(f"HTTP {response.status}")
            log["decoded"] = len(raw)
            return json.loads(raw)["fantasy_content"]["league"]
        finally:
            connection.close()
            log["end"] = time.time()


def fields(item: dict, names: str) -> dict:
    return {name: item[name] for name in names.split() if name in item}


def pool(league: dict) -> dict[str, dict]:
    rows = league["players"]
    if not rows or len(rows) >= POOL_LIMIT:
        raise BadRead("empty pool or response limit reached")
    players = {}
    for row in rows:
        player = row["player"]
        key = player["player_key"]
        if key in players or not re.fullmatch(r"[0-9]+\.p\.[0-9]+", key):
            raise BadRead("duplicate or invalid player key")
        players[key] = player
    return players


def profile(player: dict) -> dict:
    data = fields(
        player,
        "editorial_team_key editorial_team_abbr display_position primary_position "
        "eligible_positions bye_weeks status status_full injury_note player_notes_last_timestamp "
        "percent_owned percent_started ranks player_ranks is_undroppable",
    )
    data["name"] = player["name"]["full"]
    if "ownership" in player:
        data["ownership"] = fields(
            player["ownership"],
            "ownership_type owner_team_key waiver_date display_date",
        )
    return data


def number(value: Any) -> float | None:
    if value in (None, "", "-"):
        return None
    result = float(value)
    if not math.isfinite(result):
        raise BadRead("non-finite stat")
    return result


def weekly(player: dict, weeks: list[int]) -> dict[int, dict]:
    # An empty line supersedes any earlier projection for that player and week.
    lines: dict[int, dict] = {week: {} for week in weeks}
    for group in player["player_stats_collection"]:
        for kind, value in group.items():
            if kind not in (
                "player_projected_points",
                "player_projected_stats",
                "player_stats",
                "player_points",
            ):
                continue
            week = int(value["week"])
            if (
                value["coverage_type"] != "week"
                or week not in lines
                or kind in lines[week]
            ):
                raise BadRead("unexpected or repeated weekly line")
            if kind.endswith("_points"):
                lines[week][kind] = number(value["total"])
            else:
                stats = {}
                for entry in value["stats"]:
                    stat = entry["stat"]
                    key = str(stat["stat_id"])
                    if key in stats:
                        raise BadRead("duplicate stat")
                    stats[key] = number(stat["value"])
                lines[week][kind] = stats
    return lines


def competition(league: dict, rosters: dict, week: int) -> Facts:
    """Keep team keys and playing decisions without manager profiles or messages."""
    facts: Facts = {}
    teams = set()
    for entry in league["standings"]["teams"]:
        team = entry["team"]
        key = team["team_key"]
        teams.add(key)
        facts["standing", week, key] = fields(
            team, "team_standings waiver_priority faab_balance number_of_moves"
        )
    roster_keys = set()
    for entry in rosters["teams"]:
        team = entry["team"]
        key = team["team_key"]
        roster_keys.add(key)
        lineup = {}
        for row in team["roster"]["players"]:
            player = row["player"]
            if int(player["selected_position"]["week"]) != week:
                raise BadRead("wrong roster week")
            lineup[player["player_key"]] = fields(
                player,
                "selected_position is_editable player_points "
                "player_projected_points player_live_projected_points player_stats player_projected_stats",
            )
        facts["roster", week, key] = lineup
    if teams != roster_keys or len(teams) != int(league["num_teams"]):
        raise BadRead("incomplete team list")
    games = []
    for entry in league["scoreboard"]["matchups"]:
        game = entry["matchup"]
        if int(game["week"]) != week:
            raise BadRead("wrong scoreboard week")
        result = fields(
            game, "week status is_playoffs is_consolation is_tied winner_team_key"
        )
        result["teams"] = [
            fields(
                side["team"],
                "team_key team_points team_projected_points win_probability",
            )
            for side in game["teams"]
        ]
        games.append(result)
    facts["scoreboard", week, "league"] = games
    moves = []
    for entry in league["transactions"]:
        tx = entry["transaction"]
        move = fields(tx, "transaction_key type status timestamp faab_bid")
        move["players"] = {}
        for row in tx.get("players", []):
            player = row["player"]
            change = player["transaction_data"]
            move["players"][player["player_key"]] = [
                fields(
                    part,
                    "type source_type source_team_key destination_type destination_team_key",
                )
                for part in (change if isinstance(change, list) else [change])
            ]
        moves.append(move)
    facts["transactions", 0, "league"] = moves
    return facts


def collect(reader: Reader, league_key: str, requested: list[int] | None) -> Facts:
    base = "league/" + league_key
    specific = not league_key.endswith(".public")
    extras = ",standings,scoreboard,transactions" if specific else ""
    league = reader.read(base + ";out=settings" + extras)
    resolved = league["league_key"]
    game = league_key.split(".")[0]
    if (specific and resolved != league_key) or not resolved.startswith(game + ".l."):
        raise BadRead("wrong league")
    if league.get("game_code", "nfl") != "nfl":
        raise BadRead("expected football")
    current = int(league["current_week"])
    first = max(1, int(league.get("start_week", 1)))
    last = min(18, int(league.get("end_week", 18)))
    if not 1 <= current <= 18:
        raise BadRead("outside the NFL regular season")
    weeks = requested or list(range(max(first, current - 1), last + 1))
    if not weeks or any(not first <= week <= last for week in weeks):
        raise BadRead("requested week outside the fantasy season")
    facts: Facts = {
        ("rules", 0, "league"): {
            "league_key": resolved,
            "season": league["season"],
            "current_week": current,
            "settings": fields(
                league["settings"],
                "stat_categories stat_modifiers roster_positions scoring_type "
                "waiver_rule waiver_type waiver_time uses_faab waiver_process_days trade_end_date "
                "trade_reject_time playoff_start_week uses_playoff_reseeding uses_median_score",
            ),
        }
    }

    def read(suffix: str) -> dict:
        data = reader.read(base + suffix)
        if data["league_key"] != resolved or int(data["current_week"]) != current:
            raise BadRead("league or week changed during poll")
        return data

    players = f"/players;start=0;count={POOL_LIMIT}"
    extra = "ownership," if specific else ""
    market = pool(
        read(
            players
            + ";out="
            + extra
            + "percent_owned,percent_started,ranks;ranks=season,projected_week,projected_season_remaining,o-rank"
        )
    )
    keys = sorted(market)
    facts["members", 0, "league"] = keys
    for key in keys:
        if not key.startswith(game + ".p."):
            raise BadRead("wrong player season")
        facts["player", 0, key] = profile(market[key])
    for start in range(0, len(weeks), BATCH):
        batch = weeks[start : start + BATCH]
        selection = ",".join(map(str, batch))
        players_by_key = pool(
            read(
                players
                + f"/stats_collection;types=week;week={selection};show_projected_stats=1"
            )
        )
        if market.keys() != players_by_key.keys():
            raise BadRead("pool and weekly player lists differ")
        for player, info in players_by_key.items():
            for week, line in weekly(info, batch).items():
                facts["week", week, player] = line
        for week in batch:
            for required in ("player_projected_points", "player_projected_stats"):
                if not any(required in facts["week", week, k] for k in keys):
                    raise BadRead(f"no {required} returned for week {week}")
        del players_by_key
    if specific:
        # The roster must match the scoreboard even when the NFL week has
        # advanced past the league's final matchup.
        roster_week = min(last, max(first, current))
        rosters = read(
            f"/teams/roster;week={roster_week}/players;show_is_editable=1/stats;type=week;week={roster_week};show_projected_stats=1;show_live_projected_points=1"
        )
        facts.update(competition(league, rosters, roster_week))
    return facts


SCHEMA = """
CREATE TABLE IF NOT EXISTS polls(
    id INTEGER PRIMARY KEY, league TEXT NOT NULL, started REAL NOT NULL, finished REAL NOT NULL,
    reads TEXT NOT NULL, players INTEGER, weeks TEXT, changes INTEGER, failure TEXT, next_poll REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS versions(
    league TEXT NOT NULL, kind TEXT NOT NULL, week INTEGER NOT NULL, subject TEXT NOT NULL,
    poll INTEGER NOT NULL REFERENCES polls(id), value TEXT NOT NULL,
    PRIMARY KEY(league,kind,week,subject,poll)
) WITHOUT ROWID;
"""


def save(
    db: sqlite3.Connection,
    league_key: str,
    reader: Reader,
    started: float,
    facts: Facts,
    failure: str | None,
) -> int:
    finished = time.time()
    weeks = sorted({week for kind, week, _ in facts if kind == "week"})
    with db:
        poll = db.execute(
            "INSERT INTO polls (league,started,finished,reads,players,weeks,failure,next_poll) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                league_key,
                started,
                finished,
                encoded(reader.reads),
                len(facts["members", 0, "league"]) if facts else None,
                encoded(weeks),
                failure,
                max(
                    started + INTERVAL, finished + reader.delay if failure else finished
                ),
            ),
        ).lastrowid
        if failure:
            return 0
        before = db.total_changes
        db.executemany(
            """
            INSERT INTO versions
            SELECT :league,:kind,:week,:subject,:poll,:value
            WHERE :value IS NOT (
                SELECT value FROM versions
                WHERE league=:league AND kind=:kind AND week=:week AND subject=:subject
                ORDER BY poll DESC LIMIT 1)
        """,
            (
                {
                    "league": league_key,
                    "kind": kind,
                    "week": week,
                    "subject": subject,
                    "poll": poll,
                    "value": encoded(value),
                }
                for (kind, week, subject), value in facts.items()
            ),
        )
        changes = db.total_changes - before
        db.execute("UPDATE polls SET changes=? WHERE id=?", (changes, poll))
        return changes


def poll(
    db: sqlite3.Connection, reader: Reader, league_key: str, weeks: list[int] | None
) -> bool:
    started = time.time()
    reader.reads = []
    reader.delay = INTERVAL
    try:
        facts = collect(reader, league_key, weeks)
        count = save(db, league_key, reader, started, facts, None)
    except (
        OSError,
        EOFError,
        http.client.HTTPException,
        zlib.error,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        OverflowError,
    ) as exc:
        # A 304 could otherwise replay the body that failed validation.
        reader.cache.clear()
        failure = str(exc) if isinstance(exc, BadRead) else type(exc).__name__
        save(db, league_key, reader, started, {}, failure)
        print(f"Poll failed: {failure}", flush=True)
        return False
    print(
        f"{len(reader.reads)} reads, {len(facts)} records, {count} changed", flush=True
    )
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database")
    parser.add_argument(
        "--league",
        required=True,
        help="football league key, e.g. 470.l.public for default scoring",
    )
    parser.add_argument(
        "--weeks",
        type=int,
        nargs="+",
        choices=range(1, 19),
        help="target NFL weeks (default: previous through the league's final week)",
    )
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]+\.l\.(public|[0-9]+)", args.league):
        parser.error(
            "expected a numeric game key followed by .l.public or .l.<league number>"
        )
    weeks = sorted(set(args.weeks)) if args.weeks else None
    os.umask(0o077)
    db = sqlite3.connect(args.database)
    db.executescript(SCHEMA)
    reader = Reader()
    while True:
        due = db.execute(
            "SELECT next_poll FROM polls WHERE league=? ORDER BY id DESC LIMIT 1",
            (args.league,),
        ).fetchone()
        if due and due[0] > time.time():
            if args.once:
                print("Not due yet", flush=True)
                return 1
            time.sleep(max(0, due[0] - time.time()))
        ok = poll(db, reader, args.league, weeks)
        if ok and (url := os.getenv("PING_URL")):
            try:
                urllib.request.urlopen(url, timeout=10).close()
            except (OSError, ValueError, http.client.HTTPException):
                print("Healthcheck failed", flush=True)
        if args.once:
            return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
