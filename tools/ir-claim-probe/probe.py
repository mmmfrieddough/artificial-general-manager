"""Find out whether a waiver claim survives its team's IR player turning healthy before the run.

Every team in a test league keeps its IR slots filled with players designated
`INJURY_RESERVE` or `OUT` and one roster spot open, and files a claim whenever
it has none pending. A team with a claim pending is left alone until the claim
is decided, so an occupant whose designation clears in the meantime is still in
the slot when the run reaches the claim.
"""

import argparse
import datetime
import http.client
import json
import os
import sqlite3
import time
import traceback
import urllib.error
import urllib.request
from typing import Any
from zoneinfo import ZoneInfo

GAME = "apis/v3/games/ffl/seasons/{season}/segments/0/leagues/{league}"
READS = "https://lm-api-reads.fantasy.espn.com/" + GAME
WRITES = "https://lm-api-writes.fantasy.espn.com/" + GAME
UA = "Mozilla/5.0"
ACCOUNTS = ("COMMISSIONER", "MANAGER", "THIRD")

POLL_INTERVAL = 300
EASTERN = ZoneInfo("America/New_York")
ACT_HOUR = 6
"""Eastern. Waiver runs have finished by about 4:15 a.m."""

IR, BENCH = 21, 20
ROSTER_LIMIT = 16
MAY_ENTER = ("OUT", "INJURY_RESERVE")
"""In order of preference: an `OUT` designation clears within weeks, `INJURY_RESERVE` often not."""
MAY_STAY = {*MAY_ENTER, "QUESTIONABLE", "DOUBTFUL"}
CANDIDATES_TRIED = 8
READ_AFTER_WRITE = 3
"""Seconds. A roster read straight after a write can miss it."""
FAILURES = (
    OSError,
    http.client.HTTPException,
    ValueError,
    KeyError,
    TypeError,
    sqlite3.Error,
)
"""A failed or unreadable ESPN answer, or a failed database write; the next poll tries again."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS occupants (
    seen_at        REAL NOT NULL,
    team           INTEGER NOT NULL,
    player_id      INTEGER NOT NULL,
    injury_status  TEXT,
    locked         INTEGER,
    in_slot        INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS claims (
    id             TEXT PRIMARY KEY,
    team           INTEGER NOT NULL,
    player_id      INTEGER NOT NULL,
    period         INTEGER NOT NULL,
    filed_at       REAL NOT NULL,
    occupants      TEXT NOT NULL,
    status         TEXT,
    process_date   REAL,
    record         TEXT,
    updated_at     REAL
);
CREATE TABLE IF NOT EXISTS writes (
    at             REAL NOT NULL,
    team           INTEGER NOT NULL,
    kind           TEXT NOT NULL,
    body           TEXT NOT NULL,
    status         INTEGER,
    answer         TEXT
);
CREATE TABLE IF NOT EXISTS acted (
    day            TEXT PRIMARY KEY
);
"""


class League:
    def __init__(self, league: int, season: int, db: sqlite3.Connection) -> None:
        self.reads = READS.format(season=season, league=league)
        self.writes = WRITES.format(season=season, league=league)
        self.db = db
        self.denied = False
        self.cookies = {
            account: (
                os.environ[f"AGM_TEST_{account}_SWID"],
                os.environ[f"AGM_TEST_{account}_ESPN_S2"],
            )
            for account in ACCOUNTS
        }

    def headers(self, account: str) -> dict[str, str]:
        swid, s2 = self.cookies[account]
        return {
            "Cookie": f"SWID={swid}; espn_s2={s2}",
            "User-Agent": UA,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def get(
        self, query: str, fantasy_filter: Any = None, account: str = "COMMISSIONER"
    ) -> Any:
        headers = self.headers(account)
        if fantasy_filter is not None:
            headers["X-Fantasy-Filter"] = json.dumps(fantasy_filter)
        request = urllib.request.Request(self.reads + query, headers=headers)
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)

    def post(self, account: str, team: int, kind: str, body: dict[str, Any]) -> Any:
        swid = self.cookies[account][0]
        body = {"teamId": team, "memberId": swid, "executionType": "EXECUTE", **body}
        request = urllib.request.Request(
            self.writes + "/transactions/",
            data=json.dumps(body).encode(),
            headers=self.headers(account),
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                status, answer = response.status, response.read().decode()
        except urllib.error.HTTPError as error:
            status, answer = error.code, error.read().decode()
            self.denied |= status in (401, 403)
        self.db.execute(
            "INSERT INTO writes VALUES (?, ?, ?, ?, ?, ?)",
            (time.time(), team, kind, json.dumps(body), status, answer),
        )
        self.db.commit()
        return json.loads(answer) if status == 200 else None

    def owners(self, state: dict[str, Any]) -> dict[int, str]:
        accounts = {self.cookies[account][0]: account for account in ACCOUNTS}
        return {t["id"]: accounts[t["owners"][0]] for t in state["teams"]}


def status_of(entry: dict[str, Any]) -> str | None:
    return entry["playerPoolEntry"]["player"].get("injuryStatus")


def locked(entry: dict[str, Any]) -> bool:
    pool = entry["playerPoolEntry"]
    return bool(pool.get("rosterLocked") or pool.get("lineupLocked"))


def observe(league: League) -> dict[str, Any]:
    """Record every change to an IR occupant, and each claim's outcome once decided."""
    now = time.time()
    state = league.get("?view=mRoster&view=mTeam&view=mSettings")
    db = league.db
    last = {
        (team, player): (status, held, in_slot)
        for team, player, status, held, in_slot in db.execute(
            "SELECT team, player_id, injury_status, locked, in_slot FROM occupants o"
            " WHERE seen_at = (SELECT MAX(seen_at) FROM occupants"
            " WHERE team = o.team AND player_id = o.player_id)"
        )
    }
    current = {}
    for team in state["teams"]:
        for entry in team["roster"]["entries"]:
            if entry["lineupSlotId"] == IR:
                key = (team["id"], entry["playerId"])
                current[key] = (status_of(entry), int(locked(entry)), 1)
    for key in last.keys() - current.keys():
        if last[key][2]:
            current[key] = (None, None, 0)
    for key, row in current.items():
        if last.get(key) != row:
            db.execute(
                "INSERT INTO occupants VALUES (?, ?, ?, ?, ?, ?)", (now, *key, *row)
            )

    # A claim's own record never changes. The run, or a withdrawal, writes a
    # new WAIVER record naming it in relatedTransactionId, which every account
    # can read, possibly in a later scoring period than the claim's.
    open_claims = dict(
        db.execute("SELECT id, period FROM claims WHERE status IS NULL").fetchall()
    )
    if open_claims:
        for period in range(min(open_claims.values()), state["scoringPeriodId"] + 1):
            records = league.get(f"?view=mTransactions2&scoringPeriodId={period}")
            for record in records.get("transactions", []):
                claim = record.get("relatedTransactionId")
                if record.get("type") != "WAIVER" or claim not in open_claims:
                    continue
                processed = record.get("processDate")
                db.execute(
                    "UPDATE claims SET status = ?, process_date = ?, record = ?,"
                    " updated_at = ? WHERE id = ?",
                    (
                        record.get("status"),
                        processed / 1000 if processed else None,
                        json.dumps(record),
                        now,
                        claim,
                    ),
                )
    db.commit()
    return state


def act(league: League, state: dict[str, Any]) -> bool:
    """Refill each idle team's IR slots, open one roster spot, and file its claim.

    False where a team could not be finished or ESPN refused an account's login."""
    db = league.db
    period = state["scoringPeriodId"]
    slots = state["settings"]["rosterSettings"]["lineupSlotCounts"][str(IR)]
    owners = league.owners(state)
    pending = db.execute(
        "SELECT team, player_id FROM claims WHERE status IS NULL"
    ).fetchall()
    busy = {team for team, _ in pending}
    targeted = {player for _, player in pending}
    pool = league.get(
        f"?view=kona_player_info&scoringPeriodId={period}",
        {
            "players": {
                "filterStatus": {"value": ["FREEAGENT", "WAIVERS"]},
                "limit": 2000,
                "sortPercOwned": {"sortPriority": 1, "sortAsc": False},
            }
        },
    )["players"]
    taken: set[int] = set()

    def roster(team: int) -> list[dict[str, Any]]:
        time.sleep(READ_AFTER_WRITE)
        teams = league.get("?view=mRoster")["teams"]
        return next(t for t in teams if t["id"] == team)["roster"]["entries"]

    def roster_change(team: int, kind: str, item: dict[str, Any]) -> Any:
        return league.post(
            owners[team],
            team,
            kind,
            {
                "isLeagueManager": False,
                "type": "ROSTER",
                "scoringPeriodId": period,
                "items": [item],
            },
        )

    def drop(team: int, entry: dict[str, Any]) -> None:
        item = {
            "playerId": entry["playerId"],
            "type": "DROP",
            "fromTeamId": team,
            "toTeamId": -1,
            "fromLineupSlotId": entry["lineupSlotId"],
            "toLineupSlotId": -1,
        }
        roster_change(team, "drop", item)

    def add_item(team: int, player: int) -> dict[str, Any]:
        return {
            "playerId": player,
            "type": "ADD",
            "fromTeamId": -1,
            "toTeamId": team,
            "fromLineupSlotId": -1,
            "toLineupSlotId": BENCH,
        }

    def stash(team: int) -> bool:
        """Add an eligible unrostered player as league manager and move him into the slot."""
        candidates = sorted(
            (
                p
                for p in pool
                if p["player"].get("injuryStatus") in MAY_ENTER
                and not (p.get("rosterLocked") or p.get("lineupLocked"))
                and p["player"]["id"] not in taken
                and p["player"]["id"] not in targeted
            ),
            key=lambda p: MAY_ENTER.index(p["player"]["injuryStatus"]),
        )
        for candidate in candidates[:CANDIDATES_TRIED]:
            taken.add(candidate["player"]["id"])
            added = league.post(
                "COMMISSIONER",
                team,
                "stash-add",
                {
                    "isLeagueManager": True,
                    "type": "FREEAGENT",
                    "scoringPeriodId": period,
                    "items": [add_item(team, candidate["player"]["id"])],
                },
            )
            if added is None:
                continue
            move = {
                "playerId": candidate["player"]["id"],
                "type": "LINEUP",
                "fromLineupSlotId": BENCH,
                "toLineupSlotId": IR,
            }
            return roster_change(team, "stash-move", move) is not None
        return False

    finished = True
    for team in sorted(owners):
        if team in busy:
            continue
        try:
            entries = roster(team)
            for entry in entries:
                if (
                    entry["lineupSlotId"] == IR
                    and status_of(entry) not in MAY_STAY
                    and not locked(entry)
                ):
                    drop(team, entry)
            entries = roster(team)
            outside = [e for e in entries if e["lineupSlotId"] != IR]
            spare = sorted(
                (e for e in outside if e["lineupSlotId"] == BENCH and not locked(e)),
                key=lambda e: (
                    e["playerPoolEntry"]["player"]
                    .get("ownership", {})
                    .get("percentOwned", 0)
                ),
            )
            for entry in spare[: max(0, len(outside) - (ROSTER_LIMIT - 1))]:
                drop(team, entry)
            entries = roster(team)
            for _ in range(slots - sum(e["lineupSlotId"] == IR for e in entries)):
                if not stash(team):
                    break
            entries = roster(team)
            occupants = [e for e in entries if e["lineupSlotId"] == IR]
            if (
                len(occupants) < slots
                or any(status_of(e) not in MAY_STAY for e in occupants)
                or len(entries) - len(occupants) != ROSTER_LIMIT - 1
            ):
                continue
            target = next(
                (
                    p["player"]["id"]
                    for p in pool
                    if p.get("status") == "WAIVERS"
                    and p["player"]["id"] not in targeted
                    and p["player"]["id"] not in taken
                ),
                None,
            )
            if target is None:
                continue
            targeted.add(target)
            filed = league.post(
                owners[team],
                team,
                "claim",
                {
                    "isLeagueManager": False,
                    "type": "WAIVER",
                    "bidAmount": 0,
                    "scoringPeriodId": period,
                    "items": [add_item(team, target)],
                },
            )
            if filed is not None:
                db.execute(
                    "INSERT INTO claims (id, team, player_id, period, filed_at, occupants)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        filed["id"],
                        team,
                        target,
                        period,
                        time.time(),
                        json.dumps(
                            [
                                {
                                    "player_id": e["playerId"],
                                    "injury_status": status_of(e),
                                }
                                for e in occupants
                            ]
                        ),
                    ),
                )
                db.commit()
        except FAILURES:
            traceback.print_exc()
            finished = False
    return finished and not league.denied


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", help="SQLite database, created if missing")
    parser.add_argument(
        "--league",
        type=int,
        default=os.environ.get("LEAGUE"),
        required="LEAGUE" not in os.environ,
    )
    parser.add_argument("--season", type=int, default=2026)
    parser.add_argument("--once", action="store_true", help="poll once and exit")
    parser.add_argument(
        "--act-now", action="store_true", help="act on this poll whatever the hour"
    )
    parser.add_argument(
        "--ping", default=os.environ.get("PING_URL"), help="Healthchecks ping URL"
    )
    args = parser.parse_args()

    db = sqlite3.connect(args.db)
    db.executescript(SCHEMA)
    league = League(args.league, args.season, db)
    force = args.act_now
    while True:
        try:
            state = observe(league)
            local = datetime.datetime.now(EASTERN)
            day = local.date().isoformat()
            due = (
                local.hour >= ACT_HOUR
                and not db.execute(
                    "SELECT 1 FROM acted WHERE day = ?", (day,)
                ).fetchone()
            )
            # A day whose action failed is retried every poll, and goes unpinged.
            healthy = True
            if force or due:
                league.denied = False
                healthy = act(league, state)
                if healthy:
                    db.execute("INSERT OR IGNORE INTO acted VALUES (?)", (day,))
                    db.commit()
                observe(league)
                force = False
            if args.ping and healthy:
                urllib.request.urlopen(args.ping, timeout=10).close()
        except FAILURES:
            traceback.print_exc()
        if args.once:
            return
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
