"""Record every public NFL projection source found, in full, every five minutes."""

import argparse
import gzip
import hashlib
import http.client
import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any, NamedTuple

INTERVAL = 300
# How long one source's requests are spread over, leaving room for slow replies.
SPREAD = 240
HOUR = 3600
STALE = 6 * HOUR
# Several sites refuse the HTTP library's own name and accept any other honest one.
AGENT = "projection-recorder/1.0"

SCHEMA = """
PRAGMA page_size = 16384;
CREATE TABLE IF NOT EXISTS pages(
    id INTEGER PRIMARY KEY, source TEXT NOT NULL, name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS bodies(
    id INTEGER PRIMARY KEY, hash TEXT NOT NULL UNIQUE, data BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS reads(
    page INTEGER NOT NULL REFERENCES pages(id), finished REAL NOT NULL,
    status INTEGER, body INTEGER REFERENCES bodies(id), failure TEXT
);
CREATE TABLE IF NOT EXISTS items(
    page INTEGER NOT NULL REFERENCES pages(id), item TEXT NOT NULL,
    finished REAL NOT NULL, value TEXT, PRIMARY KEY(page, item, finished)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS by_page ON reads(page, finished);
"""

FANDUEL = "https://fdresearch-api.fanduel.com/graphql"
FANDUEL_GROUPS = {
    "NFL_SKILL": """NflSkill { completionsAttempts passingYards passingTouchdowns
        interceptionsThrown sacks rushingAttempts rushingYards rushingTouchdowns
        receptions targets receivingYards receivingTouchdowns tpcR tpcP tpcV
        fortyRush fiftyRush fortyPass fiftyPass fortyRec fiftyRec
        fantasy positionRank overallRank opponentDefensiveRank""",
    "NFL_KICKER": """NflKicker { extraPointsAttempted extraPointsMade
        extraPointsMissed fieldGoalsAttempted fieldGoalsMade fieldGoalsMissed
        fieldGoalsMade0To19 fieldGoalsMade20To29 fieldGoalsMade30To39
        fieldGoalsMade40To49 fieldGoalsMade50Plus fieldGoalsMissed0To19
        fieldGoalsMissed20To29 fieldGoalsMissed30To39 fieldGoalsMissed40To49
        fieldGoalsMissed50Plus fantasy positionRank""",
    "NFL_D_ST": """NflDefenseSt { pointsAllowed yardsAllowed sacks interceptions
        fumblesRecovered touchdowns fantasy positionRank""",
    "NFL_IDP": """NflDefensePlayer { tackles sacks interceptions touchdowns
        passesDefended fumblesRecovered""",
}

# Parts that differ between requests while the forecasts stand still.
NOISE = re.compile(
    rb"""__CF\$cv\$params=\{[^}]*\} | main\.js\?ray=[0-9a-f]+
    | /cdn-cgi/content\?id=[\w.-]+
    | email-protection\#[0-9a-f]+ | data-cfemail="[0-9a-f]+
    | &quot;(?:id|checksum)&quot;:&quot;[^&]* | wire:id="[^"]*
    | (?:csrf-token"\ content|name="_token"\ value|data-csrf)="[^"]*
    | <style[^>]*>@font-face.*?</style>
    | <div\ class="tn-a-wrapper".*?(?=</nav>)
    | Refreshed\ [^<]{1,30}\ ago
    | renderedAt[\\":]+[^,}]+
    | "(?:popularity|lastModified)":\s*[0-9.]+
    | "(?:injury_update_date|generatedAt|checked_at|accessed)":\s*"[^"]*
    | "ownership":\s*\{[^{}]*\}
    | "(?:NewsSummary|ChatSummary)":\s*\[[^\[\]]*\]
    | "(?:LoveCount|HateCount)":\s*[0-9]+
    | id="tnc_[0-9]+
    | "pick_stats":\s*\{(?:[^{}]|\{[^{}]*\})*\}""",
    re.VERBOSE | re.DOTALL,
)


class Page(NamedTuple):
    url: str
    headers: dict[str, str] | None = None
    # Finds the further pages this one leads to.
    children: Callable[[bytes], list["Page"]] | None = None
    # Reads those pages when this one changes and once an hour, not every time.
    signal: bool = False
    # Matches each record, or its parts, where the order or the page around them
    # never settles.
    records: bytes | None = None
    # Lists the parts of a large page, each kept again only when it changes.
    split: Callable[[Any], Iterator[tuple[str, Any]]] | None = None


def when(
    pattern: bytes, urls: list[str], records: bytes | None = None
) -> Callable[[bytes], list[Page]]:
    """Lead to these pages only from a page that matches."""
    return lambda body: (
        [Page(url, records=records) for url in urls] if re.search(pattern, body) else []
    )


def always(urls: list[str]) -> Callable[[bytes], list[Page]]:
    return when(b"", urls)


def fanduel() -> Page:
    """Ask for every group at once, as a GET, which FanDuel answers with an ETag."""
    game = "gameInfo { homeTeam { abbreviation } awayTeam { abbreviation } }"
    player = "player { numberFireId name position } team { abbreviation }"
    fragments, calls, names, variables = [], [], [], {}
    for group, fields in FANDUEL_GROUPS.items():
        kind = fields.split()[0]
        fragments.append(f"fragment {kind} on {fields} {player} {game} }}")
        for span in ("WEEKLY", "REMAINING"):
            name = f"i{len(names)}"
            names.append(f"${name}: ProjectionsInput!")
            calls.append(
                f"{span}_{group}: getProjections(input: ${name}) {{ ...{kind} }}"
            )
            variables[name] = {"type": span, "position": group, "sport": "NFL"}
    query = f"query GetProjections({', '.join(names)}) {{ {' '.join(calls)} }} " + (
        " ".join(fragments)
    )
    return Page(
        f"{FANDUEL}?"
        + urllib.parse.urlencode(
            {"query": " ".join(query.split()), "variables": json.dumps(variables)}
        ),
        {"apollo-require-preflight": "true"},
    )


def omnibus_games(index: bytes) -> list[Page]:
    return [
        Page(
            "https://omnibusfantasy.com/games/2026/"
            f"{game['game_id'].split('_')[1]}/{game['game_id']}.json"
        )
        for game in json.loads(index)["games"]
    ]


def espn_props(scoreboard: bytes) -> list[Page]:
    def second(url: str) -> Callable[[bytes], list[Page]]:
        return lambda first: (
            [Page(url + "2")] if json.loads(first)["pageCount"] > 1 else []
        )

    pages = []
    for event in json.loads(scoreboard)["events"]:
        if event["status"]["type"]["state"] == "pre":
            url = (
                "https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/events"
                f"/{event['id']}/competitions/{event['id']}/odds/100/propBets"
                "?limit=1000&page="
            )
            pages.append(Page(url + "1", children=second(url)))
    return pages


def split_espn_ranks(body: Any) -> Iterator[tuple[str, Any]]:
    for entry in body.pop("players"):
        key, player = entry["id"], entry["player"]
        for week, ranks in player.get("rankings", {}).items():
            for rank in ranks:
                analyst = f"{rank['rankType']}|{rank['slotId']}|{rank['rankSourceId']}"
                yield f"{key}|rank|{week}|{analyst}", rank
            ranks.clear()
        weekly = player.get("outlooks", {}).get("outlooksByWeek", {})
        for week, text in weekly.items():
            yield f"{key}|outlook|{week}", text
        weekly.clear()
        if "seasonOutlook" in player:
            yield f"{key}|outlook|season", player.pop("seasonOutlook")
        yield f"{key}", entry
    yield "page", body


def split_sleeper_lines(body: Any) -> Iterator[tuple[str, Any]]:
    if not isinstance(body, list):
        raise TypeError("not a list")
    for line in body:
        key = "|".join(line[part] for part in ("game_id", "subject_id", "wager_type"))
        for option in line.pop("options"):
            yield f"{key}|{option['outcome']}", option
        if "recent_performance" in line:
            yield f"{key}|recent", line.pop("recent_performance")
        yield key, line


def split_bovada(body: Any) -> Iterator[tuple[str, Any]]:
    if not isinstance(body, list):
        raise TypeError("not a list")
    for league in body:
        for event in league.pop("events"):
            for group in event.pop("displayGroups"):
                # A market can be listed under two groups of the same event.
                in_group = f"{event['id']}|{group['id']}"
                for market in group.pop("markets"):
                    in_market = f"{in_group}|{market['id']}"
                    for outcome in market.pop("outcomes"):
                        yield f"{in_market}|{outcome['id']}", outcome
                    yield in_market, market
                yield in_group, group
            yield event["id"], event
        yield f"league|{league['path'][0]['id']}", league


def next_fftoday(body: bytes) -> list[Page]:
    link = re.search(rb'HREF="([^"]+)">Next Page<', body)
    return (
        [
            Page(
                "https://www.fftoday.com/rankings/playerwkproj.php" + link[1].decode(),
                children=next_fftoday,
            )
        ]
        if link
        else []
    )


def sources(
    weeks: list[int], mfl: str | None = None, fleaflicker: str | None = None
) -> dict[str, list[Page]]:
    skill = ("qb", "rb", "wr", "te")
    footballguys = "https://www.footballguys.com/projections/duration"
    fantasypros = "https://www.fantasypros.com/nfl/projections"
    partners = "https://partners.fantasypros.com/api/v1"
    propsims = "https://propsims.com"
    fantasytools = "https://fantasytools.ai"
    haber = "https://process.jdhaber.com/api"
    table = rb"window\.FP\.reportConfig = .*?;\s"
    found = {
        "cbs": [
            # The same address compresses XML and not JSON, a ninth of the size.
            Page(
                "https://api.cbssports.com/fantasy/stats?version=3.0&SPORT=football"
                f"&response_format=XML&timeframe=2026&period={week}"
                "&stats_type=projections",
                records=rb"<player\b.*?</player>",
            )
            for week in weeks
        ],
        "fanduel": [fanduel()],
        "fantasypros": [
            *(
                # First, so their further pages are counted in the first round's spacing.
                # An unposted week has no rows or shows last season's.
                Page(
                    f"{fantasypros}/qb.php?week={week}&scoring=PPR",
                    children=when(
                        rb'"title":"Fantasy Football Projections - Week \d+"'
                        rb'.*?"rows":\s*\[\{',
                        [
                            f"{fantasypros}/{position}.php?week={week}&scoring=PPR"
                            for position in ("rb", "wr", "te", "k", "dst")
                        ],
                        table,
                    ),
                    records=table,
                )
                for week in weeks
            ),
            *(
                Page(
                    f"{partners}/player-injuries.php?sport=NFL&year=2026&week={week}"
                    "&include_probabilities=true"
                )
                for week in weeks
            ),
            *(
                Page(
                    f"{partners}/consensus-rankings.php?sport=NFL&year=2026"
                    f"&week={week}&position={position}&type=weekly&scoring=PPR"
                    "&experts=available"
                )
                for week in weeks
                for position in ("QB", "RB", "WR", "TE", "K", "DST")
            ),
        ],
        "draftsharks": [
            Page(
                "https://www.draftsharks.com/weekly-rankings/load-rows?offset=0"
                f"&fantasyPosition=&pprSuperflexSlug=ppr&week={week}"
                f"&researchDepth={columns}"
            )
            for week in weeks
            for columns in ("projections", "rankings")
        ],
        "omnibus": [
            Page(
                f"https://omnibusfantasy.com/games/2026/{week}/index.json",
                children=omnibus_games,
                signal=True,
            )
            for week in weeks
        ],
        "fftoday": [
            Page(
                "https://www.fftoday.com/rankings/playerwkproj.php?Season=2026"
                f"&GameWeek={week}&PosID={position}&LeagueID=1"
                "&order_by=FFPts&sort_order=DESC&cur_page=0",
                children=next_fftoday,
            )
            for week in weeks
            for position in (10, 20, 30, 40, 80)
        ],
        "subvertadown": [
            Page(f"https://subvertadown.com/weekly/{page}")
            for page in (
                "flex",
                "defense",
                "kicker",
                "quarterback?scoring_type=standard",
            )
        ],
        "edraft": [
            Page(
                f"https://edraft.com/api/public/v1/rankings?week={week}"
                f"&pos={position}&scoring=ppr"
            )
            for week in weeks
            for position in ("QB", "RB", "WR", "TE", "K", "DST")
        ],
        "hashtag": [Page("https://hashtagfootball.com/fantasy-football-projections")],
        "fantasytools": [
            Page(
                f"{fantasytools}/data/projections-2026.json",
                children=always([f"{fantasytools}/weekly-fantasy-football-rankings/"]),
                signal=True,
            ),
            Page(f"{fantasytools}/data/ros-2026.json"),
        ],
        "linestar": [
            Page(
                "https://www.linestarapp.com/DesktopModules/DailyFantasyApi/API/Fantasy"
                # LineStar numbers its periods in order; 422 is Week 16 of 2026.
                f"/GetSalariesV5?periodId={week + 406}&site={site}&sport=1"
            )
            for week in weeks
            for site in (1, 2)
        ],
        "fantasydata": [
            Page(
                "https://fantasydata.com/nfl/fantasy-football-weekly-projections"
                f"?scope=game&spw=2026_REG_{week}&position={position}"
                "&scoring=fpts_ppr&order_by=fpts_ppr&sort_dir=desc"
            )
            for week in weeks
            for position in (*skill, "k", "dst")
        ],
        "footballguys": [
            *(
                # A week not yet posted has no players, for any forecaster.
                Page(
                    f"{footballguys}/weekly?week={week}&year=2026&pos={position}"
                    "&reload=1",
                    children=when(
                        b"data-playerid",
                        [
                            f"{footballguys}/weekly/projector/{name}?week={week}"
                            f"&year=2026&pos={position}&reload=1"
                            for name in (
                                "Dan-Hindery",
                                "Maurile-Tremblay",
                                # These two cover no kickers or defenses, and the
                                # site answers with the consensus instead.
                                *(
                                    ("Jason-Wood", "Sigmund-Bloom")
                                    * (position in skill)
                                ),
                            )
                        ],
                    ),
                )
                for week in weeks
                for position in (*skill, "pk", "td")
            ),
            *(
                Page(f"{footballguys}/rest-of-season?pos={position}&reload=1")
                for position in (*skill, "pk", "td")
            ),
        ],
        "4for4": [
            # Every week's address leads to the current week.
            Page(
                f"https://www.4for4.com/fantasy-football-projections/{position}/2026"
                f"/week{weeks[0]}"
            )
            for position in (*skill, "k", "def")
        ],
        "pfn": [
            Page(
                "https://www.profootballnetwork.com/fantasy-hq/api/weekly-rankings"
                f"?season=2026&week={week}&format=PPR&roster=1QB"
            )
            for week in weeks
        ],
        "start-or-sit": [
            Page(
                "https://raw.githubusercontent.com/ThimsenH/start-or-sit/HEAD/data.json"
            )
        ],
        "haber": [
            Page(
                f"{haber}/meta", children=always([f"{haber}/projections"]), signal=True
            )
        ],
        "rtf": [
            Page("https://rtf-stats.vercel.app/api/nfl/v1/week?week=latest&scoring=ppr")
        ],
        "ffsimple": [Page("https://ffsimple.com/")],
        "blitz": [
            Page(f"https://rotogrinders.com/grids/{grid}")
            for grid in (
                "the-blitz-standard-projections-2003303",
                "usage-adjustment-status-3935380",
                "the-blitz-injury-report-3122141",
            )
        ],
        "alexandria": [
            Page(
                "https://alexandria.firecrawl.dev/fantasy"
                f"?position={position}&scoring=PPR",
                {"RSC": "1"},
                # Tied players trade ranks between requests; their points do not move.
                records=rb'\{("key":"[^"]+").*?("points":\{[^}]*\})',
            )
            for position in ("QB", "RB", "WR", "TE", "K", "DST")
        ],
        "startwho": [Page("https://startwho.com/nfl")],
        "propsims": [
            Page(
                f"{propsims}/llms.txt",
                children=always(
                    [f"{propsims}/projections/", f"{propsims}/home-rows/proj/"]
                ),
                signal=True,
            )
        ],
        "yahoo-vendors": [
            Page(
                "https://pub-api.fantasysports.yahoo.com/fantasy/v3/projected_vendors/nfl"
            )
        ],
        "espn-ranks": [
            Page(
                "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/2026"
                "/segments/0/leaguedefaults/3?scoringPeriodId=0&view=kona_player_info",
                {
                    "X-Fantasy-Filter": json.dumps(
                        {
                            "players": {
                                "limit": 1500,
                                "sortPercOwned": {"sortAsc": False, "sortPriority": 1},
                                "filterRanksForScoringPeriodIds": {"value": weeks},
                                # No stat line has this id, which leaves them all out.
                                "filterStatsForExternalIds": {"value": [1900]},
                            }
                        }
                    )
                },
                split=split_espn_ranks,
            )
        ],
        "sleeper-lines": [
            Page(
                "https://api.sleeper.app/lines/available?sports[]=nfl",
                split=split_sleeper_lines,
            )
        ],
        "espn-props": [
            Page(
                "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"
                f"?dates=2026&seasontype=2&week={week}",
                children=espn_props,
                records=rb'"(?:id|date|state|details|spread|overUnder)": [^,{}\[\]]+',
            )
            for week in weeks
        ],
        "bovada": [
            Page(
                "https://www.bovada.lv/services/sports/event/coupon/events/A"
                "/description/football/nfl?lang=en",
                split=split_bovada,
            )
        ],
    }
    if mfl:
        found["fantasysharks"] = [
            Page(
                "https://api.myfantasyleague.com/2026/export?TYPE=projectedScores"
                f"&L={mfl}&W={week}&JSON=1",
                records=rb'\{"id": [^{}]*\}',
            )
            for week in weeks
        ]
    if fleaflicker:
        found["fleaflicker"] = [
            Page(
                "https://www.fleaflicker.com/api/FetchPlayerListing?sport=NFL"
                f"&league_id={fleaflicker}&sort=SORT_PROJECTIONS"
                f"&filter.position.eligibility={position}&result_offset={offset}"
            )
            for position, offsets in {
                "QB": (0, 30, 60),
                "RB": (0, 30, 60, 90),
                "WR": (0, 30, 60, 90),
                "TE": (0, 30, 60),
                "K": (0, 30),
                "D/ST": (0, 30),
            }.items()
            for offset in offsets
        ]
    return found


def digest(body: bytes, records: bytes | None) -> str:
    """Tell a changed page from the same data served in another order."""
    try:
        body = json.dumps(json.loads(body), sort_keys=True).encode()
    except ValueError:
        pass
    body = NOISE.sub(b"", body)
    if records and (found := list(re.finditer(records, body, re.DOTALL))):
        kept = [b"\n".join(match.groups() or [match[0]]) for match in found]
        body = b"\n".join(
            sorted(b"\n".join(sorted(record.splitlines())) for record in kept)
        )
    return hashlib.sha256(body).hexdigest()


def settled(value: str | None) -> bytes | None:
    return None if value is None else NOISE.sub(b"", value.encode())


def fetch(page: Page, etag: str | None) -> tuple[int, bytes, str | None]:
    headers = {"Accept-Encoding": "gzip", "User-Agent": AGENT, **(page.headers or {})}
    if etag:
        headers["If-None-Match"] = etag
    try:
        with urllib.request.urlopen(
            urllib.request.Request(page.url, headers=headers), timeout=30
        ) as response:
            body = response.read()
            if response.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            return response.status, body, response.headers.get("ETag")
    except urllib.error.HTTPError as error:
        # urllib raises even for a 304.
        with error:
            return error.code, b"", None


class Seen(NamedTuple):
    etag: str | None
    # Missing for a page kept by item.
    body: int | None
    children: list[Page]


class Recorder:
    def __init__(self, database: str) -> None:
        self.db = sqlite3.connect(database, timeout=60, check_same_thread=False)
        self.db.executescript(SCHEMA)
        # After the schema, whose page size SQLite ignores once in WAL mode.
        self.db.execute("PRAGMA journal_mode = WAL")
        self.lock = threading.Lock()
        self.resume: dict[str, float] = {}
        self.seen: dict[str, Seen] = {}
        self.followed: dict[str, float] = {}
        self.held: dict[int, dict[str, bytes | None]] = {}
        # The most requests each source has needed in one round.
        self.most: dict[str, int] = {}

    def page_id(self, source: str, page: Page) -> int:
        self.db.execute(
            "INSERT OR IGNORE INTO pages(source,name) VALUES (?,?)", (source, page.url)
        )
        row = self.db.execute("SELECT id FROM pages WHERE name=?", (page.url,))
        return int(row.fetchone()[0])

    def keep_items(self, source: str, page: Page, body: bytes) -> bool:
        """Keep the items that changed or went away, unless the page cannot be split."""
        if not page.split:
            return False
        try:
            found = list(page.split(json.loads(body)))
            items: dict[str, str | None] = {
                item: json.dumps(value, sort_keys=True, separators=(",", ":"))
                for item, value in found
            }
            if len(items) != len(found):
                raise ValueError("repeated item")
        except (ValueError, LookupError, TypeError, AttributeError) as error:
            print(f"{source}: kept whole: {type(error).__name__}: {error}", flush=True)
            return False
        with self.lock, self.db:
            key = self.page_id(source, page)
            if key not in self.held:
                # SQLite takes `value` from the row that holds the maximum.
                self.held[key] = {
                    item: settled(value)
                    for item, value, _ in self.db.execute(
                        "SELECT item,value,max(finished) FROM items WHERE page=?"
                        " GROUP BY item",
                        (key,),
                    )
                }
            held = self.held[key]
            gone = {item: None for item in held if item not in items}
            now = time.time()
            changed = {
                item: value
                for item, value in (items | gone).items()
                if settled(value) != held.get(item)
            }
            self.db.executemany(
                "INSERT INTO items VALUES (?,?,?,?)",
                [(key, item, now, value) for item, value in changed.items()],
            )
        # After the commit, so an item whose write failed is tried again.
        held.update({item: settled(value) for item, value in changed.items()})
        return True

    def keep(self, page: Page, body: bytes) -> int:
        key, data = digest(body, page.records), gzip.compress(body)
        with self.lock, self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO bodies(hash,data) VALUES (?,?)", (key, data)
            )
            row = self.db.execute("SELECT id FROM bodies WHERE hash=?", (key,))
            return int(row.fetchone()[0])

    def log(
        self,
        source: str,
        page: Page,
        status: int | None,
        body: int | None,
        failure: str | None,
    ) -> None:
        with self.lock, self.db:
            self.db.execute(
                "INSERT INTO reads VALUES (?,?,?,?,?)",
                (self.page_id(source, page), time.time(), status, body, failure),
            )

    def read(self, source: str, pages: list[Page]) -> bool:
        """Read one source's pages in turn until the site refuses or keeps failing."""
        if self.resume.get(source, 0) > time.time():
            return False
        ok = whole = True
        in_a_row = 0
        signals = []
        waiting = list(pages)
        count = 0
        while waiting:
            started = time.time()
            page = waiting.pop(0)
            count += 1
            before = self.seen.get(page.url)
            status = kept = failure = None
            try:
                status, body, etag = fetch(page, before and before.etag)
                if status == 200:
                    # Kept first: a body that cannot be followed is still data.
                    if not self.keep_items(source, page, body):
                        kept = self.keep(page, body)
                    children = page.children(body) if page.children else []
                    self.seen[page.url] = Seen(etag, kept, children)
                elif status == 304 and before:
                    kept, children = before.body, before.children
                else:
                    failure, children = f"HTTP {status}", []
                if not (
                    page.signal
                    and before
                    and before.body == kept
                    and self.followed.get(page.url, 0) > time.time() - HOUR
                ):
                    waiting += children
                    if page.signal and kept:
                        signals.append(page.url)
                        self.followed[page.url] = 0
            except (
                OSError,
                EOFError,
                http.client.HTTPException,
                zlib.error,
                ValueError,
                LookupError,
                TypeError,
                AttributeError,
            ) as error:
                failure = type(error).__name__
            self.log(source, page, status, kept, failure)
            # A page for a game or week not yet published answers 404.
            bad = bool(failure) and status != 404
            ok &= not bad
            whole &= not failure
            in_a_row = in_a_row + 1 if bad else 0
            if status in (401, 403, 429):
                self.resume[source] = time.time() + HOUR
                break
            if in_a_row == 3:
                break
            if waiting:
                self.most[source] = max(self.most.get(source, 0), count + len(waiting))
                gap = SPREAD / self.most[source]
                time.sleep(max(0, started + gap - time.time()))
        # A signal whose pages were not all read is followed again next time.
        self.followed.update(dict.fromkeys(signals, time.time() if whole else 0))
        return ok

    def once(self, found: dict[str, list[Page]]) -> list[str]:
        with ThreadPoolExecutor(len(found)) as pool:
            results = pool.map(lambda item: self.read(*item), found.items())
            return [name for name, ok in zip(found, results, strict=True) if not ok]

    def follow(self, source: str, pages: list[Page], good: dict[str, float]) -> None:
        while True:
            started = time.time()
            try:
                if self.read(source, pages):
                    good[source] = time.time()
                else:
                    print(f"{source}: incomplete", flush=True)
            except sqlite3.Error as error:
                print(f"{source}: {type(error).__name__}: {error}", flush=True)
            time.sleep(max(0, started + INTERVAL - time.time()))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database")
    parser.add_argument(
        "--weeks", type=int, choices=range(1, 19), nargs="+", required=True
    )
    parser.add_argument("--mfl-league", help="any public MyFantasyLeague league")
    parser.add_argument("--fleaflicker-league", help="any public Fleaflicker league")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    recorder = Recorder(args.database)
    found = sources(args.weeks, args.mfl_league, args.fleaflicker_league)
    if args.once:
        failed = recorder.once(found)
        print(f"{len(found) - len(failed)} of {len(found)} sources", *failed)
        return 1 if failed else 0

    good = dict.fromkeys(found, time.time())
    for source, pages in found.items():
        threading.Thread(
            target=recorder.follow, args=(source, pages, good), daemon=True
        ).start()
    while True:
        time.sleep(INTERVAL)
        stale = [name for name, at in good.items() if at < time.time() - STALE]
        if stale:
            print(f"No complete read in six hours: {', '.join(stale)}", flush=True)
        elif url := os.getenv("PING_URL"):
            try:
                urllib.request.urlopen(url, timeout=10).close()
            except (OSError, ValueError, http.client.HTTPException):
                print("Healthcheck failed", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
