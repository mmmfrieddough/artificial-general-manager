"""Record when NFL.com's weekly injury report changes, row by row."""

import argparse
import gzip
import html
import http.client
import json
import os
import re
import sqlite3
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

PAGE = "https://www.nfl.com/injuries/league/{season}/REG{week}"
GAME = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl"
SCHEDULE = GAME + "/seasons/{season}?view=proTeamSchedules_wl"
"""Every NFL kickoff of the season, readable without logging in."""

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36"
)
POLL_INTERVAL = 300
LOOKAHEAD = 4 * 86400
"""How far ahead of a week's next kickoff its page is read. Clubs playing on a
Thursday start filing on the Monday before it."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS polls (
    polled_at   REAL NOT NULL,
    season      INTEGER NOT NULL,
    week        INTEGER NOT NULL,
    served      TEXT,
    games       INTEGER,
    tables      INTEGER,
    awaited     TEXT,
    rows        INTEGER
);
CREATE TABLE IF NOT EXISTS entries (
    seen_at     REAL NOT NULL,
    season      INTEGER NOT NULL,
    week        INTEGER NOT NULL,
    club        TEXT NOT NULL,
    player      TEXT NOT NULL,
    slug        TEXT,
    position    TEXT,
    injury      TEXT,
    practice    TEXT,
    designation TEXT,
    listed      INTEGER NOT NULL
);
"""

type Key = tuple[str, str]
"""A row's club and player, by profile slug where the page links one."""
type Line = tuple[str | None, str, str, str]
"""Position, injury, practice participation, and designation, as printed."""


@dataclass(frozen=True, slots=True)
class Page:
    served: str | None
    """The address of the week the page carries, which is not the one asked for
    while that week's address still redirects to the current one."""
    games: int
    tables: int
    awaited: tuple[str, ...]
    """Clubs whose heading rendered with no table under it."""
    rows: dict[Key, tuple[str, str | None, Line]]
    """Each row's player name and slug, and what it says."""


class Recorder:
    """A row per page read, and a row only where a report row changed, appeared,
    or left the page."""

    def __init__(self, path: str) -> None:
        self._connection = sqlite3.connect(path, isolation_level=None)
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.executescript(SCHEMA)
        self._latest: dict[
            tuple[int, int, Key], tuple[str, str | None, Line | None]
        ] = {
            (season, week, (club, slug or player)): (
                player,
                slug,
                (position, injury, practice, designation) if listed else None,
            )
            for (
                season,
                week,
                club,
                player,
                slug,
                position,
                injury,
                practice,
                designation,
                listed,
            ) in self._connection.execute(
                "SELECT season, week, club, player, slug, position, injury,"
                " practice, designation, listed FROM entries ORDER BY rowid"
            )
        }

    def record(self, *, season: int, week: int, page: Page, at: float) -> int:
        # Rows are compared only on a page carrying the week asked for. Another
        # week's page, or one that did not parse, says nothing about this one's.
        changed: list[tuple[Key, str, str | None, Line | None]] = []
        if page.served == served_path(season, week):
            for key, (player, slug, line) in page.rows.items():
                kept = self._latest.get((season, week, key))
                if kept is None or kept[2] != line:
                    changed.append((key, player, slug, line))
            for (s, w, key), (player, slug, listed) in self._latest.items():
                if (s, w) == (season, week) and listed and key not in page.rows:
                    changed.append((key, player, slug, None))
        with self._connection:
            self._connection.execute("BEGIN")
            self._connection.executemany(
                "INSERT INTO entries (seen_at, season, week, club, player, slug,"
                " position, injury, practice, designation, listed)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (at, season, week, key[0], player, slug, *(line or (None,) * 4))
                    + (line is not None,)
                    for key, player, slug, line in changed
                ],
            )
            self._connection.execute(
                "INSERT INTO polls (polled_at, season, week, served, games, tables,"
                " awaited, rows) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    at,
                    season,
                    week,
                    page.served,
                    page.games,
                    page.tables,
                    json.dumps(page.awaited),
                    len(page.rows),
                ),
            )
        for key, player, slug, now in changed:
            self._latest[(season, week, key)] = (player, slug, now)
        return len(changed)

    def close(self) -> None:
        self._connection.close()


def served_path(season: int, week: int) -> str:
    return f"/injuries/league/{season}/reg{week}"


def text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def parse(document: str) -> Page:
    """The report on the page, under each club's abbreviation.

    The page renders every game and club heading before any club files, so a
    club is reported only where a table opened beneath its own heading.
    """
    selected = re.search(r'<option value="([^"]+)" selected', document)
    served = selected.group(1).lower() if selected else None
    start = document.find("nfl-o-injury-report__wrap")
    if start < 0:
        return Page(served=None, games=0, tables=0, awaited=(), rows={})
    body = document[start:]
    # The matchup strip pairs each club's nickname, which is all its heading
    # carries, with its abbreviation.
    clubs = {
        text(nickname): abbreviation
        for abbreviation, nickname in re.findall(
            r'team-abbreviation">\s*(\w+)\s*</span>\s*'
            r'<a class="nfl-c-matchup-strip__team-fullname"[^>]*>(.*?)</a>',
            body,
            re.DOTALL,
        )
    }
    blocks = re.split(
        r'<div class="d3-o-section-sub-title"><span>(.*?)</span></div>',
        body,
        flags=re.DOTALL,
    )
    rows: dict[Key, tuple[str, str | None, Line]] = {}
    awaited: list[str] = []
    tables = 0
    for position in range(1, len(blocks), 2):
        nickname = text(blocks[position])
        club = clubs.get(nickname, nickname)
        # Up to the next heading only, so a club that has not filed cannot
        # claim the table of the club after it.
        table = re.search(r"<table.*?</table>", blocks[position + 1], re.DOTALL)
        if not table:
            awaited.append(club)
            continue
        tables += 1
        for row in re.finditer(r"<tr[^>]*>(.*?)</tr>", table.group(0), re.DOTALL):
            cells = re.findall(r"<td[^>]*>(.*?)</td>", row.group(1), re.DOTALL)
            if len(cells) != 5:
                continue
            link = re.search(r'href="/players/([^/"]+)/?"', cells[0])
            slug = link.group(1) if link else None
            player = text(cells[0])
            injury, practice, designation = (text(cell) for cell in cells[2:])
            rows[(club, slug or player)] = (
                player,
                slug,
                (text(cells[1]) or None, injury, practice, designation),
            )
    return Page(
        served=served,
        games=len(re.findall(r'class="nfl-c-matchup-strip__game"', body)),
        tables=tables,
        awaited=tuple(awaited),
        rows=rows,
    )


class _Unredirected(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: Any) -> None:
        return None


def fetch(url: str, accept: str, redirect: bool = True) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": UA, "Accept": accept, "Accept-Encoding": "gzip"},
    )
    opener = urllib.request.build_opener(*(() if redirect else (_Unredirected,)))
    with opener.open(request, timeout=60) as response:
        body: bytes = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    return body


def weeks_ahead(schedule: Any, now: float) -> list[int]:
    """The weeks with a game kicking off within the lookahead.

    ESPN dates a game with no kickoff set yet to a placeholder, so it is left out.
    """
    return sorted(
        {
            game["scoringPeriodId"]
            for team in schedule["settings"]["proTeams"]
            for games in (team.get("proGamesByScoringPeriod") or {}).values()
            for game in games
            if not game["startTimeTBD"] and 0 < game["date"] / 1000 - now <= LOOKAHEAD
        }
    )


def read_page(season: int, week: int) -> Page:
    """A week NFL.com has not reached yet redirects to the current week's page,
    which is not downloaded again for it."""
    try:
        document = fetch(PAGE.format(season=season, week=week), "text/html", False)
    except urllib.error.HTTPError as answer:
        if answer.code not in (301, 302):
            raise
        served = urllib.parse.urlsplit(answer.headers["Location"]).path.lower()
        return Page(served=served, games=0, tables=0, awaited=(), rows={})
    return parse(document.decode("utf-8", "replace"))


def poll(recorder: Recorder) -> None:
    season = json.loads(fetch(GAME, "application/json"))["currentSeason"]["id"]
    schedule = json.loads(fetch(SCHEDULE.format(season=season), "application/json"))
    for week in weeks_ahead(schedule, time.time()):
        page = read_page(season, week)
        changed = recorder.record(season=season, week=week, page=page, at=time.time())
        print(
            f"week {week}: served {page.served}, {page.tables} tables,"
            f" {len(page.awaited)} awaited, {len(page.rows)} rows, {changed} changed",
            flush=True,
        )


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
            # shape. The ping check is what notices these persisting.
            traceback.print_exc(file=sys.stdout)
            sys.stdout.flush()
        if args.once:
            break
        time.sleep(POLL_INTERVAL)
    recorder.close()


if __name__ == "__main__":
    main()
