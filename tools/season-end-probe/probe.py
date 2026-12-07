"""Record what ESPN lets a team and its league manager do through the playoffs and after the season.

Once a day every team in a test league tries one of each ordinary move: a
lineup change, a free agent add with a drop, a waiver claim, and a trade offer
withdrawn at once. The league manager adds a player to one team and changes one
setting. Every answer is kept, beside each team's standing and elimination
fields as they change, so what a move drew can be set against the state of the
team that made it.
"""

import argparse
import datetime
import gzip
import hashlib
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
ACT_HOUR = 10
"""Eastern. After the night's waiver run, before any day's first kickoff."""

IR, BENCH = 21, 20
KEPT = 15
"""Players outside the IR slots, one short of the roster limit, so a claim has room."""
READ_AFTER_WRITE = 3
"""Seconds. A roster read straight after a write can miss it."""
RECENT_DROPS = 200
"""How many of the players the probe dropped most recently the day's snapshot looks up."""
STALE_CLAIM_DAYS = 8
"""A claim with no outcome seen this long after filing stops holding its team back."""
TRIES = 3
"""Times a day one team's moves are attempted before the day goes down as failed."""
LEAGUE_MANAGER, SNAPSHOT = 0, -1
"""Values of `attempts.who` for the league manager's moves and the day's
snapshot; every other value there is a team id."""
STANDING = (
    "playoffSeed",
    "rankCalculatedFinal",
    "rankFinal",
    "eliminated",
    "eliminationMatchupPeriod",
    "isTransactionLocked",
    "waiverRank",
)
FAILURES = (
    OSError,
    http.client.HTTPException,
    ValueError,
    KeyError,
    TypeError,
    StopIteration,
    sqlite3.Error,
)
"""A failed or unreadable ESPN answer, or a failed database write; the next poll tries again."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS writes (
    at             REAL NOT NULL,
    team           INTEGER NOT NULL,
    kind           TEXT NOT NULL,
    account        TEXT NOT NULL,
    body           TEXT NOT NULL,
    status         INTEGER,
    answer         TEXT
);
CREATE TABLE IF NOT EXISTS records (
    first_seen     REAL NOT NULL,
    account        TEXT NOT NULL,
    id             TEXT NOT NULL,
    digest         TEXT NOT NULL,
    data           TEXT NOT NULL,
    PRIMARY KEY (account, id, digest)
);
CREATE TABLE IF NOT EXISTS teams (
    seen_at        REAL NOT NULL,
    team           INTEGER NOT NULL,
    data           TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS league (
    seen_at        REAL NOT NULL,
    data           TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshots (
    at             REAL NOT NULL,
    data           BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS claims (
    id             TEXT PRIMARY KEY,
    team           INTEGER NOT NULL,
    period         INTEGER NOT NULL,
    filed_at       REAL NOT NULL,
    status         TEXT
);
CREATE TABLE IF NOT EXISTS attempts (
    day            TEXT NOT NULL,
    who            INTEGER NOT NULL,
    tries          INTEGER NOT NULL,
    done           INTEGER NOT NULL,
    PRIMARY KEY (day, who)
);
CREATE TABLE IF NOT EXISTS acted (
    day            TEXT PRIMARY KEY,
    ok             INTEGER NOT NULL
);
"""


class League:
    def __init__(self, league: int, season: int, db: sqlite3.Connection) -> None:
        self.reads = READS.format(season=season, league=league)
        self.writes = WRITES.format(season=season, league=league)
        self.db = db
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

    def post(
        self, account: str, team: int, kind: str, body: dict[str, Any], path: str
    ) -> Any:
        request = urllib.request.Request(
            self.writes + path,
            data=json.dumps(body).encode(),
            headers=self.headers(account),
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                status, answer = response.status, response.read().decode()
        except urllib.error.HTTPError as error:
            status, answer = error.code, error.read().decode()
        self.db.execute(
            "INSERT INTO writes VALUES (?, ?, ?, ?, ?, ?, ?)",
            (time.time(), team, kind, account, json.dumps(body), status, answer),
        )
        self.db.commit()
        # ESPN failing is not ESPN refusing: the team is tried again.
        if status >= 500:
            raise OSError(f"{kind}: ESPN answered {status}")
        return json.loads(answer) if status == 200 else None

    def transact(
        self,
        account: str,
        team: int,
        kind: str,
        period: int,
        body: dict[str, Any],
    ) -> Any:
        body = {
            "isLeagueManager": False,
            "teamId": team,
            "memberId": self.cookies[account][0],
            "executionType": "EXECUTE",
            "scoringPeriodId": period,
            "items": [],
            **body,
        }
        return self.post(account, team, kind, body, "/transactions/")

    def owners(self, state: dict[str, Any]) -> dict[int, str]:
        accounts = {self.cookies[account][0]: account for account in ACCOUNTS}
        return {
            t["id"]: accounts[t["owners"][0]]
            for t in state["teams"]
            if t.get("owners") and t["owners"][0] in accounts
        }


def player(entry: dict[str, Any]) -> dict[str, Any]:
    found: dict[str, Any] = entry["playerPoolEntry"]["player"]
    return found


def locked(entry: dict[str, Any]) -> bool:
    pool = entry["playerPoolEntry"]
    return bool(pool.get("rosterLocked") or pool.get("lineupLocked"))


def spare(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Bench players a team can drop, least owned first."""
    return sorted(
        (
            e
            for e in entries
            if e["lineupSlotId"] == BENCH
            and not locked(e)
            and not e["playerPoolEntry"].get("tradeLocked")
            and player(e).get("droppable")
        ),
        key=lambda e: player(e).get("ownership", {}).get("percentOwned", 0),
    )


def keep_changes(
    db: sqlite3.Connection, table: str, key: int | None, data: Any, now: float
) -> None:
    text = json.dumps(data, sort_keys=True)
    if key is None:
        last = db.execute(
            f"SELECT data FROM {table} ORDER BY seen_at DESC LIMIT 1"
        ).fetchone()
        if last is None or last[0] != text:
            db.execute(f"INSERT INTO {table} VALUES (?, ?)", (now, text))
    else:
        last = db.execute(
            f"SELECT data FROM {table} WHERE team = ? ORDER BY seen_at DESC LIMIT 1",
            (key,),
        ).fetchone()
        if last is None or last[0] != text:
            db.execute(f"INSERT INTO {table} VALUES (?, ?, ?)", (now, key, text))


def observe(league: League) -> dict[str, Any]:
    """Record each change to a team's standing, the league's state and the transaction history."""
    now = time.time()
    db = league.db
    state: dict[str, Any] = league.get(
        "?view=mRoster&view=mTeam&view=mSettings&view=mStandings&view=mStatus"
    )
    for team in state["teams"]:
        standing = {name: team.get(name) for name in STANDING}
        standing["record"] = team.get("record", {}).get("overall")
        standing["counter"] = team.get("transactionCounter")
        keep_changes(db, "teams", team["id"], standing, now)
    settings = state["settings"]
    keep_changes(
        db,
        "league",
        None,
        {
            "scoringPeriodId": state["scoringPeriodId"],
            "status": state["status"],
            "trade": settings["tradeSettings"],
            "acquisition": settings["acquisitionSettings"],
        },
        now,
    )
    db.commit()
    # A pending claim or offer is listed only to the accounts party to it, and
    # an outcome can land in a later scoring period than what it answers. An
    # account holding no team in a private league is refused the read.
    period = state["scoringPeriodId"]
    outcomes = {}
    for account in sorted(set(league.owners(state).values())):
        for wanted in (period - 1, period):
            records = league.get(
                f"?view=mTransactions2&scoringPeriodId={wanted}", account=account
            )
            for record in records.get("transactions", []):
                text = json.dumps(record, sort_keys=True)
                db.execute(
                    "INSERT OR IGNORE INTO records VALUES (?, ?, ?, ?, ?)",
                    (
                        now,
                        account,
                        record["id"],
                        hashlib.sha1(text.encode()).hexdigest(),
                        text,
                    ),
                )
                if record.get("type") == "WAIVER" and record.get(
                    "relatedTransactionId"
                ):
                    outcomes[record["relatedTransactionId"]] = record.get("status")
    for claim, status in outcomes.items():
        db.execute(
            "UPDATE claims SET status = ? WHERE id = ? AND status IS NULL",
            (status, claim),
        )
    db.execute(
        "UPDATE claims SET status = 'NO_OUTCOME_SEEN' WHERE status IS NULL AND filed_at < ?",
        (now - STALE_CLAIM_DAYS * 86400,),
    )
    db.commit()
    return state


def act(league: League, state: dict[str, Any], day: str) -> bool:
    """The day's snapshot, one of each move for every team, then the league manager's.

    Whatever fails is tried again on the next poll, up to TRIES times, without
    repeating what already finished. True once nothing is left to try."""
    db = league.db

    def waiting(who: int) -> bool:
        row = db.execute(
            "SELECT tries, done FROM attempts WHERE day = ? AND who = ?", (day, who)
        ).fetchone()
        return row is None or (not row[1] and row[0] < TRIES)

    def attempted(who: int, done: bool) -> None:
        db.execute(
            "INSERT INTO attempts VALUES (?, ?, 1, ?) ON CONFLICT (day, who)"
            " DO UPDATE SET tries = tries + 1, done = excluded.done",
            (day, who, int(done)),
        )
        db.commit()

    period = state["scoringPeriodId"]
    owners = league.owners(state)
    commissioner = next(t for t, a in owners.items() if a == "COMMISSIONER")
    busy = {
        team for (team,) in db.execute("SELECT team FROM claims WHERE status IS NULL")
    }
    pool = league.get(
        f"?view=kona_player_info&scoringPeriodId={period}",
        {
            "players": {
                "filterStatus": {"value": ["FREEAGENT", "WAIVERS"]},
                "limit": 300,
                "sortPercOwned": {"sortPriority": 1, "sortAsc": False},
            }
        },
    )["players"]
    taken: set[int] = set()

    def unrostered(status: str) -> int | None:
        for candidate in pool:
            identity: int = candidate["player"]["id"]
            if (
                candidate.get("status") == status
                and identity not in taken
                and not candidate.get("rosterLocked")
                and not candidate.get("lineupLocked")
            ):
                taken.add(identity)
                return identity
        return None

    def rosters() -> dict[int, list[dict[str, Any]]]:
        time.sleep(READ_AFTER_WRITE)
        return {
            t["id"]: t["roster"]["entries"]
            for t in league.get("?view=mRoster")["teams"]
        }

    def drop(team: int, entry: dict[str, Any]) -> dict[str, Any]:
        return {
            "playerId": entry["playerId"],
            "type": "DROP",
            "fromTeamId": team,
            "toTeamId": -1,
            "fromLineupSlotId": entry["lineupSlotId"],
            "toLineupSlotId": -1,
        }

    def add(team: int, identity: int) -> dict[str, Any]:
        return {
            "playerId": identity,
            "type": "ADD",
            "fromTeamId": -1,
            "toTeamId": team,
            "fromLineupSlotId": -1,
            "toLineupSlotId": BENCH,
        }

    def one_team(team: int) -> None:
        account = owners[team]
        entries = rosters()[team]
        gone: set[int] = set()
        # An IR occupant who turns healthy would block every acquisition, so the
        # slots are emptied of everyone unlocked.
        for entry in entries:
            if (
                entry["lineupSlotId"] == IR
                and not locked(entry)
                and league.transact(
                    account,
                    team,
                    "clear-ir",
                    period,
                    {"type": "ROSTER", "items": [drop(team, entry)]},
                )
            ):
                gone.add(entry["playerId"])
        entries = [e for e in entries if e["playerId"] not in gone]
        outside = [e for e in entries if e["lineupSlotId"] != IR]
        for entry in spare(entries)[: max(0, len(outside) - KEPT)]:
            if league.transact(
                account,
                team,
                "trim",
                period,
                {"type": "ROSTER", "items": [drop(team, entry)]},
            ):
                gone.add(entry["playerId"])
        # Even after the pause, the read can still list players just dropped.
        entries = [e for e in rosters()[team] if e["playerId"] not in gone]

        starter = next(
            (
                e
                for e in entries
                if e["lineupSlotId"] not in (BENCH, IR) and not locked(e)
            ),
            None,
        )
        if starter is not None:
            slot = starter["lineupSlotId"]
            for kind, source, target in (
                ("lineup-out", slot, BENCH),
                ("lineup-back", BENCH, slot),
            ):
                move = {
                    "playerId": starter["playerId"],
                    "type": "LINEUP",
                    "fromLineupSlotId": source,
                    "toLineupSlotId": target,
                }
                league.transact(
                    account, team, kind, period, {"type": "ROSTER", "items": [move]}
                )

        dropped = spare(entries)
        roomy = sum(e["lineupSlotId"] != IR for e in entries) <= KEPT
        free = unrostered("FREEAGENT")
        if dropped and free is not None:
            league.transact(
                account,
                team,
                "add",
                period,
                {
                    "type": "FREEAGENT",
                    "items": [add(team, free), drop(team, dropped[0])],
                },
            )

        waived = unrostered("WAIVERS") if roomy and team not in busy else None
        if waived is not None:
            filed = league.transact(
                account,
                team,
                "claim",
                period,
                {"type": "WAIVER", "bidAmount": 0, "items": [add(team, waived)]},
            )
            if filed is not None:
                db.execute(
                    "INSERT INTO claims (id, team, period, filed_at) VALUES (?, ?, ?, ?)",
                    (filed["id"], team, period, time.time()),
                )
                db.commit()

        partners = sorted(t for t in owners if owners[t] != account)
        partner = partners[
            (datetime.date.fromisoformat(day).toordinal() + team) % len(partners)
        ]
        current = rosters()

        def tradable(side: int) -> list[dict[str, Any]]:
            return [
                e
                for e in current[side]
                if e["lineupSlotId"] != IR
                and not locked(e)
                and not e["playerPoolEntry"].get("tradeLocked")
            ]

        pair = next(
            (
                (mine, theirs)
                for mine in tradable(team)
                for theirs in tradable(partner)
                if player(mine)["defaultPositionId"]
                == player(theirs)["defaultPositionId"]
            ),
            None,
        )
        if pair is not None:
            items = [
                {
                    "playerId": entry["playerId"],
                    "type": "TRADE",
                    "fromTeamId": source,
                    "toTeamId": target,
                    "fromLineupSlotId": entry["lineupSlotId"],
                    "toLineupSlotId": BENCH,
                }
                for entry, source, target in (
                    (pair[0], team, partner),
                    (pair[1], partner, team),
                )
            ]
            offer = league.transact(
                account,
                team,
                "offer",
                period,
                {"type": "TRADE_PROPOSAL", "items": items},
            )
            if offer is not None:
                league.transact(
                    account,
                    team,
                    "offer-withdraw",
                    period,
                    {
                        "type": "TRADE_PROPOSAL",
                        "executionType": "CANCEL",
                        "relatedTransactionId": offer["id"],
                    },
                )

    def snapshot() -> None:
        """The day's full read, with whether ESPN marks the players the probe
        dropped most recently as dropped by an eliminated team."""
        full = league.get(
            "?view=mSettings&view=mTeam&view=mStandings&view=mStatus&view=mMatchupScore"
        )
        latest: dict[int, float] = {}
        for at, body in db.execute(
            "SELECT at, body FROM writes WHERE kind IN ('clear-ir', 'trim', 'add')"
            " AND status = 200 ORDER BY at"
        ):
            for item in json.loads(body)["items"]:
                if item["type"] == "DROP":
                    latest[item["playerId"]] = at
        dropped = sorted(latest, key=latest.__getitem__)[-RECENT_DROPS:]
        if dropped:
            found = league.get(
                f"?view=kona_player_info&scoringPeriodId={period}",
                {"players": {"filterIds": {"value": dropped}}},
            )["players"]
            full["dropped"] = [
                {
                    "playerId": p["player"]["id"],
                    "status": p.get("status"),
                    "onTeamId": p.get("onTeamId"),
                    "droppedByEliminatedTeam": p.get("droppedByEliminatedTeam"),
                }
                for p in found
            ]
        db.execute(
            "INSERT INTO snapshots VALUES (?, ?)",
            (time.time(), gzip.compress(json.dumps(full).encode())),
        )
        db.commit()

    def league_manager() -> None:
        others = sorted(t for t in owners if t != commissioner)
        team = others[datetime.date.fromisoformat(day).toordinal() % len(others)]
        free = unrostered("FREEAGENT")
        if free is not None:
            for kind, kind_of, item in (
                ("lm-add", "FREEAGENT", add(team, free)),
                (
                    "lm-drop",
                    "ROSTER",
                    drop(team, {"playerId": free, "lineupSlotId": BENCH}),
                ),
            ):
                league.transact(
                    "COMMISSIONER",
                    team,
                    kind,
                    period,
                    {"isLeagueManager": True, "type": kind_of, "items": [item]},
                )
        minimum = state["settings"]["acquisitionSettings"]["minimumBid"]
        league.post(
            "COMMISSIONER",
            commissioner,
            "lm-setting",
            {"acquisitionSettings": {"minimumBid": 2 if minimum == 1 else 1}},
            "/settings",
        )
        time.sleep(READ_AFTER_WRITE)
        read_back = league.get("?view=mSettings")["settings"]["acquisitionSettings"]
        db.execute(
            "INSERT INTO writes VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                time.time(),
                commissioner,
                "lm-setting-read-back",
                "COMMISSIONER",
                "",
                200,
                json.dumps({"minimumBid": read_back["minimumBid"]}),
            ),
        )
        db.commit()

    moves = {SNAPSHOT: snapshot, LEAGUE_MANAGER: league_manager}
    everyone = [SNAPSHOT, *sorted(owners), LEAGUE_MANAGER]
    for who in everyone:
        if not waiting(who):
            continue
        try:
            moves[who]() if who in moves else one_team(who)
            attempted(who, True)
        except FAILURES:
            traceback.print_exc()
            attempted(who, False)
    return not any(waiting(who) for who in everyone)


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
            # A day is finished once every team has succeeded or run out of
            # tries. It goes unpinged while teams are still being retried, and a
            # day that ends with a failure stays unpinged until one ends clean.
            settled = True
            if force or due:
                settled = act(league, state, day)
                if settled:
                    failed = db.execute(
                        "SELECT COUNT(*) FROM attempts WHERE day = ? AND NOT done",
                        (day,),
                    ).fetchone()[0]
                    db.execute(
                        "INSERT OR REPLACE INTO acted VALUES (?, ?)",
                        (day, int(not failed)),
                    )
                    db.commit()
                    force = False
                observe(league)
            last = db.execute(
                "SELECT ok FROM acted ORDER BY day DESC LIMIT 1"
            ).fetchone()
            if args.ping and settled and (last is None or last[0]):
                urllib.request.urlopen(args.ping, timeout=10).close()
        except FAILURES:
            traceback.print_exc()
        if args.once:
            return
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
