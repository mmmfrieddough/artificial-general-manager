"""Record revisions to Yahoo Fantasy Football's public player pool and weekly lines."""

import argparse
import gzip
import html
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
# NFL stat IDs returned by game/stat_categories, including categories the league does not score.
STAT_IDS = ",".join(map(str, range(108)))
PLAYER_STATS = (
    "player_stats",
    "player_points",
    "player_projected_stats",
    "player_projected_points",
    "player_live_stats",
    "player_live_points",
    "player_live_projected_stats",
    "player_live_projected_points",
)
POOL_EXTRAS = (
    "opponent",
    "transactions",
    "matchup_rating",
    "player_notes",
    "percent_owned",
    "percent_started",
)
# A league scores these its own way. The stats behind them are the same in every one.
PLAYER_POINTS = tuple(name for name in PLAYER_STATS if name.endswith("_points"))
PAGE_FIELDS = {
    "Lock Benched Players",
    "Lock Eliminated Teams",
    "Keeper Settings",
    "Keeper Deadline Date",
    "Playoff Tie-Breaker",
    "Playoff Seeding Options",
    "Playoff Reseeding",
    "Playoffs",
    "Play Against Median Score",
    "Play Against a Second Opponent",
    "Weekly Waivers",
    "Apply Injured Status For Postponed Games",
    "Fractional Points",
    "Negative Points",
    "Allow Draft Pick Trades",
    "Max Trades for Entire Season",
    "Max Acquisitions per Week",
    "Max Acquisitions for Entire Season",
    "Waiver Type",
    "Waiver Time",
    "Auto-renew Enabled",
}
Key = tuple[str, int, str]
Facts = dict[Key, Any]


class BadRead(ValueError):
    """A reason safe to log without reproducing any part of a response body."""


class RetryableRead(BadRead):
    """Even HTTP 400 can be transient when Yahoo looks up a valid player key."""


def missing_player(response: http.client.HTTPResponse) -> str | None:
    # Keep only the public player key. Errors can echo the whole request.
    try:
        data = response.read(4096)
        if response.getheader("Content-Encoding") == "gzip":
            data = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(data, 4096)
        message = json.loads(data)["error"]["description"]
        match = re.fullmatch(
            r"Player key ([0-9]+\.p\.[0-9]+) does not exist\.", message
        )
        return match[1] if match else None
    except (ValueError, KeyError, TypeError, zlib.error):
        return None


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
        self.next_settings = 0.0

    def read(self, path: str) -> dict:
        resource = "/fantasy/v2/" + path + "?format=json_f"
        attempt = 0
        while True:
            try:
                raw = self.download(HOST, resource)
                break
            except RetryableRead:
                # Multiple reads can hit the same missing-player error. Bound
                # both the wait for one resource and the skew across the poll.
                retries = sum("retry_seconds" in row for row in self.reads)
                last = self.reads[-1]
                if retries >= 4 or attempt >= 3:
                    raise
                if retries and "missing_player" not in last:
                    raise
                attempt += 1
                last["retry_seconds"] = 10 * attempt
                time.sleep(last["retry_seconds"])
        content = json.loads(raw)["fantasy_content"]
        found = content["league"] if "league" in content else content["game"]
        if found.get("exceptions"):
            raise BadRead("incomplete response")
        return found

    def download(self, host: str, path: str) -> bytes:
        headers = {"Accept-Encoding": "gzip"}
        if path in self.cache:
            headers.update(self.cache[path][0])
        log: dict[str, Any] = {"start": time.time()}
        self.reads.append(log)
        log["resource"] = path.split("?")[0]
        connection = http.client.HTTPSConnection(host, timeout=40)
        try:
            connection.request("GET", path, headers=headers)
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
                if validators and host == HOST:
                    self.cache[path] = (
                        validators,
                        body if compressed else gzip.compress(raw, 1),
                    )
                else:
                    self.cache.pop(path, None)
            else:
                if host == HOST and response.getheader("Retry-After") is None:
                    if response.status == 400 and (key := missing_player(response)):
                        log["missing_player"] = key
                    if response.status in (400, 500, 502, 503, 504):
                        raise RetryableRead(f"HTTP {response.status}")
                if response.status in (401, 403, 429, 999):
                    self.delay = 3600
                self.delay = max(
                    self.delay, retry_delay(response.getheader("Retry-After", ""))
                )
                raise BadRead(f"HTTP {response.status}")
            log["decoded"] = len(raw)
            return raw
        finally:
            connection.close()
            log["end"] = time.time()


def site_settings(page: str, league_key: str) -> dict[str, str]:
    # The settings URL omits the season, so it can match a different year.
    if not re.search(r"leagueKey=" + re.escape(league_key) + r"(?![0-9])", page):
        return {}
    result = {}
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, re.IGNORECASE | re.DOTALL):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.IGNORECASE | re.DOTALL)
        if len(cells) != 2:
            continue
        label = html.unescape(cells[0]).strip().rstrip(":")
        if label in PAGE_FIELDS:
            result[label] = " ".join(
                html.unescape(re.sub(r"<[^>]+>", " ", cells[1])).split()
            )
    return result


def fields(item: dict, names: str, *extra: str) -> dict:
    return {name: item[name] for name in (*names.split(), *extra) if name in item}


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


def restrictions(player: dict) -> dict:
    data = fields(
        player, "is_editable is_undroppable eligible_positions_to_add is_eliminated"
    )
    if "allowed_actions" in player:
        actions = player["allowed_actions"]
        data["allowed_actions"] = (
            [fields(item, "action reason") for item in actions.values()]
            if actions
            else []
        )
    if "is_keeper" in player:
        data["is_keeper"] = fields(player["is_keeper"], "status kept cost")
    return data


def league_player(player: dict) -> dict:
    """Describe the player's place in one league."""
    data = fields(player, "primary_position eligible_positions")
    data.update(restrictions(player))
    if "ownership" in player:
        data["ownership"] = fields(
            player["ownership"],
            "ownership_type owner_team_key waiver_date display_date",
        )
    return data


def profile(player: dict) -> dict:
    """Describe the player as every league sees him."""
    data = fields(
        player,
        "editorial_team_key editorial_team_abbr display_position primary_position "
        "eligible_positions bye_weeks status status_full injury_note player_notes_last_timestamp "
        "percent_owned percent_started editorial_player_key "
        "opponent opponent_points_against starting_status has_recent_player_notes",
    )
    data["name"] = player["name"]["full"]
    data.update(restrictions(player))
    if "matchup_rating" in player:
        data["matchup_rating"] = fields(player["matchup_rating"], "week rating")
    if "player_notes" in player:
        data["player_notes"] = [
            fields(row["player_note"], "id provider time date headline")
            for row in player["player_notes"]
        ]
    return data


def describe(key: str, player: dict) -> Facts:
    facts: Facts = {("player", 0, key): profile(player)}
    # Ranks and counts move far more often than the rest, and would repeat it.
    if ranks := player.get("player_ranks"):
        facts["ranks", 0, key] = ranks
    if counts := player.get("transactions"):
        facts["moves", 0, key] = [
            counts.get(name) for name in ("adds", "drops", "trades")
        ]
    return facts


def number(value: Any) -> float | None:
    if value in (None, "", "-"):
        return None
    result = float(value)
    if not math.isfinite(result):
        raise BadRead("non-finite stat")
    return result


def weekly(
    player: dict, weeks: list[int], kinds: tuple[str, ...] = PLAYER_STATS
) -> dict[int, dict]:
    # An empty line supersedes any earlier projection for that player and week.
    lines: dict[int, dict] = {week: {} for week in weeks}
    for group in player["player_stats_collection"]:
        for kind, value in group.items():
            if kind not in kinds:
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


def schedule(league: dict, defenses: set[str]) -> Facts:
    facts: Facts = {}
    rows = pool(league)
    if rows.keys() != defenses:
        raise BadRead("schedule and player pool defenses differ")
    for key, player in rows.items():
        for row in player["player_schedule"]["opponents"]:
            game = row["opponent"]
            week = int(game["week"])
            slot = ("schedule", week, key)
            if slot in facts:
                raise BadRead("duplicate schedule week")
            facts[slot] = fields(
                game,
                "game_id team_key team_abbr team_game_status team_game_start_time "
                "currently_playing minutes_remaining is_home_game points_against",
            )
    if {key for _, _, key in facts} != defenses:
        raise BadRead("missing schedule")
    return facts


def scoreboards(board: dict, weeks: list[int], current: int) -> Facts:
    games: dict[int, list] = {week: [] for week in weeks}
    for entry in board["matchups"]:
        game = entry["matchup"]
        week = int(game["week"])
        if week not in games:
            raise BadRead("wrong scoreboard week")
        result = fields(
            game,
            "week week_start week_end status is_playoffs is_consolation is_tied winner_team_key",
        )
        result["teams"] = [
            fields(
                side["team"],
                "team_key team_points team_projected_points win_probability "
                "team_live_projected_points team_live_points team_remaining_games team_stats",
            )
            for side in game["teams"]
        ]
        games[week].append(result)
    # Yahoo can take a quarter of an hour to create a new week's matchups.
    if any(not rows for week, rows in games.items() if week < current):
        raise BadRead("missing weekly matchups")
    return {("scoreboard", w, "league"): rows for w, rows in games.items()}


def competition(league: dict, rosters: dict, week: int) -> Facts:
    """Keep team keys and playing decisions without manager profiles or messages."""
    facts: Facts = {}
    teams = set()
    for entry in league["standings"]["teams"]:
        team = entry["team"]
        key = team["team_key"]
        teams.add(key)
        facts["standing", week, key] = fields(
            team,
            "team_standings waiver_priority faab_balance number_of_moves number_of_trades "
            "roster_adds clinched_playoffs team_points division_id is_eliminated",
        )
    roster_keys = set()
    for entry in rosters["teams"]:
        team = entry["team"]
        key = team["team_key"]
        roster_keys.add(key)
        roster = team["roster"]
        if int(roster.get("week", week)) != week:
            raise BadRead("wrong roster week")
        facts["roster_state", week, key] = fields(roster, "is_prescoring is_editable")
        lineup = []
        for row in roster["players"]:
            player = row["player"]
            if int(player["selected_position"]["week"]) != week:
                raise BadRead("wrong roster week")
            lineup.append(player["player_key"])
            facts["slot", week, f"{key} {player['player_key']}"] = restrictions(
                player
            ) | fields(
                player,
                "selected_position opponent_points_against",
                *PLAYER_POINTS,
            )
        facts["roster", week, key] = sorted(lineup)
    if teams != roster_keys or len(teams) != int(league["num_teams"]):
        raise BadRead("incomplete team list")
    facts["draft", 0, "league"] = [
        fields(row["draft_result"], "pick round cost team_key player_key")
        for row in league["draft_results"]
    ]
    moves = []
    for entry in league["transactions"]:
        tx = entry["transaction"]
        move = fields(
            tx,
            "transaction_key type status timestamp faab_bid trader_team_key tradee_team_key",
        )
        if "picks" in tx:
            move["picks"] = [
                fields(
                    row["pick"],
                    "round source_team_key destination_team_key original_team_key",
                )
                for row in tx["picks"]
            ]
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
    extras = ",standings,transactions,draftresults" if specific else ""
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
    # An empty list selects league-only mode. Only None follows the rolling window.
    weeks = (
        list(range(max(first, min(current - 1, last)), last + 1))
        if requested is None
        else requested
    )
    if first > last or any(not first <= week <= last for week in weeks):
        raise BadRead("requested week outside the fantasy season")
    facts: Facts = {
        ("rules", 0, "league"): {
            "league_key": resolved,
            "season": league["season"],
            **fields(
                league,
                "start_week end_week start_date end_date draft_status edit_key matchup_week "
                "weekly_deadline allow_add_to_dl_extra_pos renew renewed league_update_timestamp",
            ),
            "current_week": current,
            "settings": fields(
                league["settings"],
                "stat_categories stat_modifiers roster_positions scoring_type "
                "waiver_rule waiver_type waiver_time uses_faab waiver_process_days trade_end_date "
                "trade_reject_time playoff_start_week uses_playoff_reseeding uses_median_score "
                "trade_ratify_type draft_type is_auction_draft draft_time post_draft_players "
                "uses_playoff num_playoff_teams has_playoff_consolation_games num_playoff_consolation_teams "
                "has_multiweek_championship uses_lock_eliminated_teams cant_cut_list max_adds max_weekly_adds",
            ),
        }
    }

    def read(suffix: str) -> dict:
        data = reader.read(base + suffix)
        if data["league_key"] != resolved or int(data["current_week"]) != current:
            raise BadRead("league or week changed during poll")
        return data

    players = f"/players;start=0;count={POOL_LIMIT}"
    if specific:
        options = ";hide_ownership_team_nesting=1;show_is_editable=1"
        pool_extras = ["ownership", "roster_actions"]
    else:
        options = ";show_starting_status=1"
        pool_extras = list(POOL_EXTRAS)
        if weeks:
            pool_extras.append(
                "ranks;ranks=season,projected_week,projected_season_remaining,o-rank"
            )
    market = pool(read(players + options + ";out=" + ",".join(pool_extras)))
    keys = sorted(market)
    for key in keys:
        if not key.startswith(game + ".p."):
            raise BadRead("wrong player season")
        if specific:
            facts["player", 0, key] = league_player(market[key])
        else:
            facts.update(describe(key, market[key]))
    del market
    # No league with the default rules lists individual defenders.
    listed = set(keys)
    defender_keys: list[str] = []

    def defenders(suffix: str) -> dict[str, dict]:
        path = f"game/{game}/players;position=D;start=0;count={POOL_LIMIT}"
        found = pool(reader.read(path + suffix))
        return {key: found[key] for key in found if key not in listed}

    if not specific:
        others = defenders(";out=" + ",".join(POOL_EXTRAS))
        defender_keys = sorted(others)
        for key, player in others.items():
            facts.update(describe(key, player))
        del others
    facts["members", 0, "league"] = sorted(keys + defender_keys)

    def lines(players: dict[str, dict], expected: list[str], batch: list[int]) -> None:
        if expected != sorted(players):
            raise BadRead("pool and weekly player lists differ")
        for key, player in players.items():
            kinds = PLAYER_POINTS if specific else PLAYER_STATS
            for week, line in weekly(player, batch, kinds).items():
                facts["week", week, key] = line

    extra_stats = "" if specific else f";extra_stat_ids={STAT_IDS}"
    for start in range(0, len(weeks), BATCH):
        batch = weeks[start : start + BATCH]
        selection = (
            f"/stats_collection;types=week;week={','.join(map(str, batch))}"
            ";show_projected_stats=1;show_live_projected_points=1"
        )
        lines(pool(read(players + selection + extra_stats)), keys, batch)
        if not specific:
            lines(defenders(selection), defender_keys, batch)
        for week in batch:
            if defender_keys and not any(
                "player_projected_stats" in facts["week", week, k]
                for k in defender_keys
            ):
                raise BadRead(f"no defender projections returned for week {week}")
            for required in ("player_projected_points", "player_projected_stats"):
                if specific and required not in PLAYER_POINTS:
                    continue
                if not any(required in facts["week", week, k] for k in keys):
                    raise BadRead(f"no {required} returned for week {week}")
    if specific:
        # The roster must match the scoreboard even when the NFL week has
        # advanced past the league's final matchup.
        roster_week = min(last, max(first, current))
        # A correction to the previous matchup can change a playoff result.
        board_weeks = list(range(max(first, roster_week - 1), roster_week + 1))
        board = read("/scoreboard;week=" + ",".join(map(str, board_weeks)))
        facts.update(scoreboards(board["scoreboard"], board_weeks, current))
        rosters = read(
            f"/teams/roster;week={roster_week}/players;show_is_editable=1;out=roster_actions,opponent"
            f"/stats;type=week;week={roster_week};show_projected_stats=1;show_live_projected_points=1"
        )
        facts.update(competition(league, rosters, roster_week))
        if time.time() >= reader.next_settings:
            reader.next_settings = time.time() + 86400
            page = reader.download(
                "football.fantasysports.yahoo.com",
                f"/f1/{league_key.split('.')[-1]}/settings",
            )
            settings = site_settings(page.decode(), league_key)
            if settings:
                facts["site_rules", 0, "league"] = settings
            else:
                reader.reads[-1]["failure"] = "no matching settings table"
    else:
        defenses = {
            k for k in keys if facts["player", 0, k].get("primary_position") == "DEF"
        }
        facts.update(
            schedule(
                read("/players;position=DEF;start=0;count=32;out=schedule"), defenses
            )
        )
    return facts


# A value over about a kilobyte spills out of a 4 KB page and leaves most of
# another empty.
SCHEMA = """
PRAGMA page_size = 16384;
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
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--league-only",
        action="store_true",
        help="follow a league without full-pool weekly projections and ranks",
    )
    group.add_argument(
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
    if args.league_only:
        if args.league.endswith(".public"):
            parser.error("--league-only requires a numeric league")
        weeks = []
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
