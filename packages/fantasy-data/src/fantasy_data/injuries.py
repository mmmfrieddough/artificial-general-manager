"""The official weekly injury report, as one provider publishes it.

The report is the latest filing for a week rather than a practice history: a
player appears at most once on it, so nothing here reconstructs a
Wednesday-to-Friday progression.

An unpublished page does not look unpublished. It renders its whole scaffold,
every game and all 32 club headings, and carries no tables. Completeness keys
on tables and rows for that reason.
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from html.parser import HTMLParser

from fantasy_state import (
    AvailabilityAuthority,
    GameDesignation,
    PracticeParticipation,
    SourceAttribution,
    WeeklyInjuryReport,
)

from .transport import PageClient

PROVIDER = "nfl.com"

WEEKLY_REPORT = "weekly-injury-report"
"""The cache dataset these pages are held under."""

_URL = "https://www.nfl.com/injuries/league/{season}/REG{week}"

FIRST_WEEK = 1
FINAL_WEEK = 18
"""The regular-season weeks the report is addressed by. The provider publishes
postseason pages too, at addresses outside this range."""

WEEKLY_MAX_AGE = 28800.0
"""Seconds a retrieved page is reused for by a caller that names no bound of
its own. Eight hours holds a caller asking repeatedly to three retrievals a
day, and each one costs the whole document because the page carries no
validator to revalidate against."""

_WRAPPER = "nfl-o-injury-report__wrap"
_TEAM_HEADING = "d3-o-section-sub-title"

_PRACTICE = {
    "full participation in practice": PracticeParticipation.FULL,
    "limited participation in practice": PracticeParticipation.LIMITED,
    "did not participate in practice": PracticeParticipation.DID_NOT_PARTICIPATE,
}

_DESIGNATION = {
    "out": GameDesignation.OUT,
    "doubtful": GameDesignation.DOUBTFUL,
    "questionable": GameDesignation.QUESTIONABLE,
}


class ReportState(Enum):
    """Whether the page carried a report at all.

    `NOT_PUBLISHED` and `UNREADABLE` are both unknown and neither is an empty
    report: no club filing a row is not the same fact as every club filing
    none, and only the first is something this source can express.
    """

    PUBLISHED = "published"
    NOT_PUBLISHED = "not_published"
    UNREADABLE = "unreadable"


@dataclass(frozen=True, slots=True)
class InjuryReport:
    """One week's report, and how much of it was actually published."""

    season: int
    week: int
    state: ReportState
    observed_at: datetime
    age: float
    """Seconds since the provider served the page this was read from."""
    rows: tuple[WeeklyInjuryReport, ...]
    teams_awaited: tuple[str, ...]
    """Clubs whose heading rendered with no table under it, which is a filing
    still to come rather than a club reporting nobody."""


class _ReportParser(HTMLParser):
    """Walks the page, keeping each club's rows under the heading above them.

    A heading whose table is missing must not absorb the next club's rows,
    which is what a partial publication looks like, so a club is recorded as
    reported only where a table opened beneath its own heading.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found_wrapper = False
        self.saw_filing = False
        self.teams_awaited: list[str] = []
        self.rows: list[tuple[str, list[str], str | None]] = []
        self._team: str | None = None
        self._club: str | None = None
        self._heading: list[str] | None = None
        self._depth = 0
        self._club_depth = 0
        self._cells: list[str] | None = None
        self._cell: list[str] | None = None
        self._slug: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = _classes(attrs)
        if _WRAPPER in classes:
            self.found_wrapper = True
        if not self.found_wrapper:
            return
        if _TEAM_HEADING in classes:
            self._close_team()
            self._heading = []
        elif tag == "table":
            self._depth += 1
            if self._team is not None:
                self._club = self._team
                self._club_depth = self._depth
                self.saw_filing = True
                self._team = None
        elif tag == "tr" and self._filing():
            self._cells = []
        elif tag == "td" and self._cells is not None and self._filing():
            self._cell = []
        # The player's link is in the first column: the cell with none behind it.
        elif tag == "a" and self._cell is not None and not self._cells:
            self._slug = _slug(dict(attrs).get("href"))

    def handle_endtag(self, tag: str) -> None:
        if not self.found_wrapper:
            return
        if self._heading is not None and tag == "div":
            self._team = _text(self._heading) or None
            self._heading = None
        elif tag == "table":
            self._depth = max(self._depth - 1, 0)
            if not self._depth:
                self._club = None
        elif tag == "td" and self._cell is not None and self._filing():
            assert self._cells is not None
            self._cells.append(_text(self._cell))
            self._cell = None
        elif tag == "tr" and self._cells is not None and self._filing():
            if self._club is not None and len(self._cells) == 5:
                self.rows.append((self._club, self._cells, self._slug))
            self._cells = None
            self._slug = None

    def handle_data(self, data: str) -> None:
        if self._heading is not None:
            self._heading.append(data)
        elif self._cell is not None and self._filing():
            self._cell.append(data)

    def _filing(self) -> bool:
        """Inside the club's own table rather than one nested in a cell of it,
        whose rows and cells would otherwise be read over the top of the filing
        being assembled."""
        return self._club is not None and self._depth == self._club_depth

    def close(self) -> None:
        super().close()
        self._close_team()

    def _close_team(self) -> None:
        """A heading still open when the next one arrives never got a table."""
        if self._team is not None:
            self.teams_awaited.append(self._team)
            self._team = None


def _text(parts: list[str]) -> str:
    """A value the provider split across child elements is still two words."""
    return " ".join(" ".join(parts).split())


def _classes(attrs: list[tuple[str, str | None]]) -> set[str]:
    return set((dict(attrs).get("class") or "").split())


def _slug(href: str | None) -> str | None:
    if href is None or "/players/" not in href:
        return None
    return href.split("/players/", 1)[1].strip("/") or None


def parse_weekly_report(
    document: str, *, season: int, week: int, observed_at: datetime, age: float = 0.0
) -> InjuryReport:
    """The report on this page, stamped with the season and week it was
    addressed by: neither is read back off the document."""
    parser = _ReportParser()
    # Most of the page is chrome the parser discards a tag at a time, and this
    # runs on the event loop of an MCP child mid tool call. The first
    # occurrence of the wrapper's own class never falls after the tag carrying
    # it, so the tag still decides whether the report was found at all.
    found = document.find(_WRAPPER)
    start = -1 if found < 0 else document.rfind("<", 0, found)
    parser.feed(document if start < 0 else document[start:])
    parser.close()

    source = SourceAttribution(
        provider=PROVIDER,
        authority=AvailabilityAuthority.OFFICIAL_WEEKLY,
        observed_at=observed_at,
    )
    rows = tuple(
        WeeklyInjuryReport(
            season=season,
            week=week,
            team=club,
            player_name=cells[0],
            participation=_PRACTICE.get(
                cells[3].lower(), PracticeParticipation.UNKNOWN
            ),
            designation=(
                GameDesignation.NONE
                if not cells[4]
                else _DESIGNATION.get(cells[4].lower(), GameDesignation.UNKNOWN)
            ),
            source=source,
            position=cells[1] or None,
            injury=cells[2] or None,
            source_key=slug,
        )
        for club, cells, slug in parser.rows
    )
    if not parser.found_wrapper:
        state = ReportState.UNREADABLE
    elif parser.saw_filing:
        state = ReportState.PUBLISHED
    else:
        state = ReportState.NOT_PUBLISHED
    return InjuryReport(
        season=season,
        week=week,
        state=state,
        observed_at=observed_at,
        age=age,
        rows=rows,
        teams_awaited=tuple(parser.teams_awaited),
    )


async def read_weekly_report(
    client: PageClient,
    *,
    season: int,
    week: int,
    observed_at: datetime,
    max_age: float = WEEKLY_MAX_AGE,
) -> InjuryReport:
    """The latest official injury report published for one week of one season."""
    page = await client.get_page(
        operation="read_weekly_report",
        dataset=WEEKLY_REPORT,
        url=_URL.format(season=season, week=week),
        max_age=max_age,
    )
    return parse_weekly_report(
        page.text, season=season, week=week, observed_at=observed_at, age=page.age
    )


_SUFFIXES = frozenset({"jr", "sr", "ii", "iii", "iv", "v"})


def normalized_name(name: str) -> str:
    """A player's name reduced to what two sources agree on.

    A generational suffix is dropped because one source carries it where the
    other does not.
    """
    folded = (
        unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    )
    # A full stop and an apostrophe close up rather than separating, because one
    # source writes `D.K.` where the other writes `DK`; a hyphen separates.
    bare = folded.replace(".", "").replace("'", "").replace("-", " ")
    parts = re.sub(r"[^a-z0-9 ]", " ", bare).split()
    while len(parts) > 2 and parts[-1] in _SUFFIXES:
        parts.pop()
    return " ".join(parts)


@dataclass(frozen=True, slots=True)
class Selection:
    """The rows asked for, and the names that produced no single one."""

    rows: tuple[WeeklyInjuryReport, ...]
    absent: tuple[str, ...]
    """Asked for and carrying no row. On a published report that is a club
    filing nothing about the player, which is not a statement that he is well."""
    ambiguous: tuple[str, ...]
    """Asked for and matching more than one row, which is never resolved by
    picking one."""


def find_players(report: InjuryReport, names: Sequence[str]) -> Selection:
    """The rows for these players, by the name each source publishes."""
    by_name: dict[str, list[WeeklyInjuryReport]] = {}
    for row in report.rows:
        by_name.setdefault(normalized_name(row.player_name), []).append(row)
    rows: list[WeeklyInjuryReport] = []
    absent: list[str] = []
    ambiguous: list[str] = []
    for name in dict.fromkeys(names):
        found = by_name.get(normalized_name(name), [])
        if not found:
            absent.append(name)
        elif len(found) > 1:
            ambiguous.append(name)
        else:
            rows.extend(found)
    return Selection(tuple(rows), tuple(absent), tuple(ambiguous))
