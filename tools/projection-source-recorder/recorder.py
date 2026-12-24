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
import urllib.request
import zlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple

INTERVAL = 300
COOLDOWN = 3600
STALE = 6 * 3600
# Several sites refuse the HTTP library's own name and accept any other honest one.
AGENT = "projection-recorder/1.0"
# FantasyPros asks for five seconds between requests in its robots.txt.
PAUSES = {"fantasypros": 5.0}

SCHEMA = """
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
CREATE INDEX IF NOT EXISTS by_page ON reads(page, finished);
"""

FOOTBALLGUYS = "https://www.footballguys.com/projections/duration/weekly"

FANDUEL_QUERY = """query GetProjections($input: ProjectionsInput!) {
  getProjections(input: $input) {
    ... on NflSkill { player { numberFireId name position } team { abbreviation }
      gameInfo { homeTeam { abbreviation } awayTeam { abbreviation } }
      completionsAttempts passingYards passingTouchdowns interceptionsThrown
      rushingAttempts rushingYards rushingTouchdowns receptions targets
      receivingYards receivingTouchdowns fantasy positionRank overallRank }
    ... on NflKicker { player { numberFireId name position } team { abbreviation }
      gameInfo { homeTeam { abbreviation } awayTeam { abbreviation } }
      extraPointsAttempted extraPointsMade fieldGoalsAttempted fieldGoalsMade
      fieldGoalsMade0To19 fieldGoalsMade20To29 fieldGoalsMade30To39
      fieldGoalsMade40To49 fieldGoalsMade50Plus fantasy positionRank }
    ... on NflDefenseSt { player { numberFireId name position } team { abbreviation }
      gameInfo { homeTeam { abbreviation } awayTeam { abbreviation } }
      pointsAllowed yardsAllowed sacks interceptions fumblesRecovered touchdowns
      fantasy positionRank }
    ... on NflDefensePlayer { player { numberFireId name position }
      team { abbreviation }
      gameInfo { homeTeam { abbreviation } awayTeam { abbreviation } }
      tackles sacks interceptions touchdowns passesDefended
      fumblesRecovered }
  }
}"""

# Parts that differ on every request while the data stands still, among them the
# points where Next.js splits the data it streams.
NOISE = re.compile(
    rb"""__CF\$cv\$params=\{[^}]*\}
    | csrf-token"\ content="[^"]*
    | email-protection\#[0-9a-f]+ | data-cfemail="[0-9a-f]+
    | <style[^>]*>@font-face.*?</style>
    | <div\ class="tn-a-wrapper".*?(?=</nav>)
    | main\.js\?ray=[0-9a-f]+
    | \?_rsc=[\w-]+ | Refreshed\ [^<]{1,30}\ ago
    | "\]\)</script><script[^>]*>self\.__next_f\.push\(\[1,"
    | "(?:lastModified|popularity)":\s*[0-9.]+
    | (?<=Z,)[0-9T:.-]+Z(?=,false,|,true,)""",
    re.VERBOSE | re.DOTALL,
)


class Page(NamedTuple):
    url: str
    data: dict | None = None
    headers: dict[str, str] | None = None
    # Finds the further pages an index lists.
    children: Callable[[bytes], list["Page"]] | None = None
    # Matches each player's record, where the page around them never settles.
    records: bytes | None = None

    @property
    def name(self) -> str:
        return self.url + (
            " " + json.dumps(self.data["variables"]) if self.data else ""
        )


def omnibus_games(index: bytes) -> list[Page]:
    return [
        Page(
            "https://omnibusfantasy.com/games/2026/"
            f"{game['game_id'].split('_')[1]}/{game['game_id']}.json"
        )
        for game in json.loads(index)["games"]
    ]


def footballguys_forecasters(week: int, position: str) -> Callable[[bytes], list[Page]]:
    def pages(consensus: bytes) -> list[Page]:
        # A week not yet posted is a page without players, for every forecaster.
        if b"data-playerid" not in consensus:
            return []
        return [
            Page(
                f"{FOOTBALLGUYS}/projector/{name}?week={week}&year=2026&pos={position}"
            )
            for name in (
                "Dan-Hindery",
                "Jason-Wood",
                "Maurile-Tremblay",
                "Sigmund-Bloom",
            )
        ]

    return pages


def espn_props(scoreboard: bytes) -> list[Page]:
    root = "https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/events"
    return [
        Page(
            f"{root}/{event['id']}/competitions/{event['id']}/odds/100/propBets"
            f"?limit=1000&page={page}"
        )
        for event in json.loads(scoreboard)["events"]
        if event["status"]["type"]["state"] == "pre"
        for page in (1, 2)
    ]


def sources(
    weeks: list[int], mfl: str | None = None, fleaflicker: str | None = None
) -> dict[str, list[Page]]:
    def each(pattern: str, **values: list) -> list[Page]:
        urls = [pattern]
        for key, options in values.items():
            urls = [u.replace("{" + key + "}", str(o)) for u in urls for o in options]
        return [Page(url) for url in urls]

    skill = ["qb", "rb", "wr", "te"]
    found = {
        "cbs": each(
            "https://api.cbssports.com/fantasy/stats?version=3.0&SPORT=football"
            "&response_format=JSON&timeframe=2026&period={w}&stats_type=projections",
            w=weeks,
        ),
        "fanduel": [
            Page(
                "https://fdresearch-api.fanduel.com/graphql",
                {
                    "query": FANDUEL_QUERY,
                    "variables": {
                        "input": {"type": span, "position": group, "sport": "NFL"}
                    },
                },
            )
            for span in ("WEEKLY", "REMAINING")
            for group in ("NFL_SKILL", "NFL_KICKER", "NFL_D_ST", "NFL_IDP")
        ],
        "fantasypros": [
            Page("https://www.fantasypros.com/nfl/myplaybook/are-they-playing.php")
        ]
        + each(
            "https://www.fantasypros.com/nfl/rankings/{p}.php?week={w}",
            w=weeks,
            p=["qb", "ppr-rb", "ppr-wr", "ppr-te", "k", "dst"],
        )
        + each(
            "https://www.fantasypros.com/nfl/projections/{p}.php?week={w}&scoring=PPR",
            w=weeks,
            p=[*skill, "k", "dst"],
        ),
        "draftsharks": each(
            "https://www.draftsharks.com/weekly-rankings/load-rows?offset=0"
            "&fantasyPosition=&pprSuperflexSlug=ppr&week={w}&researchDepth={d}",
            w=weeks,
            d=["projections", "rankings"],
        ),
        "omnibus": [
            Page(
                f"https://omnibusfantasy.com/games/2026/{week}/index.json",
                children=omnibus_games,
            )
            for week in weeks
        ],
        "fftoday": each(
            "https://www.fftoday.com/rankings/playerwkproj.php?Season=2026"
            "&GameWeek={w}&PosID={p}&LeagueID=1&order_by=FFPts&sort_order=DESC"
            "&cur_page={n}",
            w=weeks,
            p=[10, 20, 30, 40, 80],
            n=[0, 1, 2],
        ),
        "subvertadown": each(
            "https://subvertadown.com/weekly/{p}",
            p=["flex", "defense", "kicker", "quarterback?scoring_type=standard"],
        ),
        "edraft": each(
            "https://edraft.com/fantasy-football/rankings/week-{w}?pos={p}",
            w=weeks,
            p=["QB", "RB", "WR", "TE", "K", "DEF"],
        ),
        "hashtag": [Page("https://hashtagfootball.com/fantasy-football-projections")],
        "fantasytools": each(
            "https://fantasytools.ai/{p}/",
            p=[
                "weekly-fantasy-football-rankings",
                "kicker-streamers",
                "dst-streaming-rankings",
            ],
        ),
        "linestar": each(
            "https://www.linestarapp.com/DesktopModules/DailyFantasyApi/API/Fantasy"
            "/GetSalariesV5?periodId={i}&site={s}&sport=1",
            # LineStar numbers its periods in order; 422 is Week 16 of 2026.
            i=[week + 406 for week in weeks],
            s=[1, 2],
        ),
        "fantasydata": each(
            "https://fantasydata.com/nfl/fantasy-football-weekly-projections"
            "?scope=game&spw=2026_REG_{w}&position={p}&scoring=fpts_ppr"
            "&order_by=fpts_ppr&sort_dir=desc",
            w=weeks,
            p=[*skill, "k", "dst"],
        ),
        "footballguys": [
            Page(
                f"{FOOTBALLGUYS}?week={week}&year=2026&pos={position}",
                children=footballguys_forecasters(week, position),
            )
            for week in weeks
            for position in (*skill, "pk", "td")
        ]
        + each(
            "https://www.footballguys.com/projections/duration/rest-of-season?pos={p}",
            p=[*skill, "pk", "td"],
        ),
        "4for4": each(
            "https://www.4for4.com/fantasy-football-projections/{p}/2026/week{w}",
            w=weeks,
            p=[*skill, "k", "def"],
        ),
        "pfn": [
            Page(
                "https://www.profootballnetwork.com/fantasy-hq/weekly-overall-rankings-ppr"
            )
        ],
        "start-or-sit": [
            Page(
                "https://raw.githubusercontent.com/ThimsenH/start-or-sit/HEAD/data.json"
            )
        ],
        "haber": each("https://process.jdhaber.com/api/{p}", p=["meta", "projections"]),
        "rtf": [Page("https://rtf-stats.vercel.app/api/nfl/v1/week.csv?week=latest")],
        "ffsimple": [Page("https://ffsimple.com/")],
        "blitz": each(
            "https://rotogrinders.com/grids/{p}",
            p=[
                "the-blitz-standard-projections-2003303",
                "usage-adjustment-status-3935380",
                "the-blitz-injury-report-3122141",
            ],
        ),
        "alexandria": [
            Page(
                "https://www.firecrawl.dev/alexandria/fantasy"
                f"?position={position}&scoring=PPR",
                records=rb'\{\\"key\\":[^{}]*\\"ranks\\":\{[^}]*\}[^}]*\}',
            )
            for position in ("QB", "RB", "WR", "TE", "K", "DST")
        ],
        "startwho": [Page("https://startwho.com/nfl")],
        "propsims": [Page("https://propsims.com/projections/")],
        "yahoo-vendors": [
            Page(
                "https://pub-api.fantasysports.yahoo.com/fantasy/v3/projected_vendors/nfl"
            )
        ],
        "espn-ranks": [
            Page(
                "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/2026"
                f"/segments/0/leaguedefaults/3?scoringPeriodId={week}&view=kona_player_info",
                headers={
                    "X-Fantasy-Filter": json.dumps(
                        {
                            "players": {
                                "limit": 1500,
                                "sortPercOwned": {"sortAsc": False, "sortPriority": 1},
                                "filterRanksForScoringPeriodIds": {"value": [week]},
                                "filterStatsForTopScoringPeriodIds": {
                                    "value": 1,
                                    "additionalValue": ["002026"],
                                },
                            }
                        }
                    )
                },
            )
            for week in weeks
        ],
        "sleeper-lines": [Page("https://api.sleeper.app/lines/available")],
        "espn-props": [
            Page(
                "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"
                f"?dates=2026&seasontype=2&week={week}",
                children=espn_props,
            )
            for week in weeks
        ],
        "bovada": [
            Page(
                "https://www.bovada.lv/services/sports/event/coupon/events/A"
                "/description/football/nfl?lang=en",
            )
        ],
    }
    if mfl:
        found["fantasysharks"] = each(
            "https://api.myfantasyleague.com/2026/export?TYPE=projectedScores"
            "&L={l}&W={w}&JSON=1",
            l=[mfl],
            w=weeks,
        )
    if fleaflicker:
        found["fleaflicker"] = each(
            "https://www.fleaflicker.com/api/FetchPlayerListing?sport=NFL"
            "&league_id={l}&sort=SORT_PROJECTIONS&filter.position.eligibility={p}"
            "&result_offset={n}",
            l=[fleaflicker],
            p=["QB", "RB", "WR", "TE", "K", "D/ST"],
            n=[0, 30, 60, 90],
        )
    return found


def digest(body: bytes, records: bytes | None) -> str:
    """Tell a changed page from the same data served in another order."""
    try:
        body = json.dumps(json.loads(body), sort_keys=True).encode()
    except ValueError:
        pass
    body = NOISE.sub(b"", body)
    if records and (found := re.findall(records, body)):
        body = b"\n".join(sorted(found))
    return hashlib.sha256(body).hexdigest()


def fetch(page: Page) -> tuple[int, bytes]:
    headers = {"Accept-Encoding": "gzip", "User-Agent": AGENT}
    headers.update(page.headers or {})
    data = None
    if page.data:
        data = json.dumps(page.data).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(page.url, data, headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read()
            if response.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            return response.status, body
    except urllib.error.HTTPError as error:
        with error:
            return error.code, b""


class Recorder:
    def __init__(self, database: str) -> None:
        self.db = sqlite3.connect(database, timeout=60, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.executescript(SCHEMA)
        self.lock = threading.Lock()
        self.resume: dict[str, float] = {}

    def store(
        self,
        source: str,
        page: Page,
        status: int | None,
        body: bytes,
        failure: str | None,
    ) -> None:
        key, data = (
            (digest(body, page.records), gzip.compress(body)) if body else ("", b"")
        )
        kept = None
        with self.lock, self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO pages(source,name) VALUES (?,?)",
                (source, page.name),
            )
            if body:
                self.db.execute(
                    "INSERT OR IGNORE INTO bodies(hash,data) VALUES (?,?)", (key, data)
                )
                kept = self.db.execute(
                    "SELECT id FROM bodies WHERE hash=?", (key,)
                ).fetchone()[0]
            self.db.execute(
                "INSERT INTO reads SELECT id,?,?,?,? FROM pages WHERE name=?",
                (time.time(), status, kept, failure, page.name),
            )

    def read(self, source: str, pages: list[Page]) -> bool:
        """Read one source's pages in turn until the site refuses or keeps failing."""
        if self.resume.get(source, 0) > time.time():
            return False
        ok = True
        in_a_row = 0
        waiting = list(pages)
        while waiting:
            page = waiting.pop(0)
            status, body, failure = None, b"", None
            try:
                status, body = fetch(page)
                if status != 200:
                    failure = f"HTTP {status}"
                elif page.children:
                    waiting += page.children(body)
                elif page.data and json.loads(body).get("errors"):
                    failure = "GraphQL errors"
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
            # Stored even on failure: a body that could not be parsed is still data.
            self.store(source, page, status, body, failure)
            # A page for a game or week not yet published answers 404.
            bad = bool(failure) and status != 404
            ok &= not bad
            in_a_row = in_a_row + 1 if bad else 0
            if status in (401, 403, 429):
                self.resume[source] = time.time() + COOLDOWN
                break
            if in_a_row == 3:
                break
            time.sleep(PAUSES.get(source, 0.5))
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
