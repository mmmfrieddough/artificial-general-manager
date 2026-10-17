"""The official weekly injury report, as one provider publishes it.

The report is the latest filing for a week rather than a practice history: a
player appears at most once on it, so nothing here reconstructs a
Wednesday-to-Friday progression.

An unpublished page does not look unpublished. It renders its whole scaffold,
every game and all 32 club headings, and carries no tables. Completeness keys
on tables and rows for that reason.

Nor does a week not yet reached look like one. Its address serves the current
week's page in its place, so the week is read off the page rather than trusted
from the address.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from html.parser import HTMLParser

from fantasy_engine import Corroborated, Identity, join_identity
from fantasy_state import (
    AvailabilityAuthority,
    GameDesignation,
    PracticeParticipation,
    SourceAttribution,
    WeeklyInjuryReport,
)

from .transport import PageClient

PROVIDER = "nfl.com"

_ESPN_CLUBS = {"AZ": "ARI", "LA": "LAR", "WAS": "WSH"}
"""The clubs this provider abbreviates differently from ESPN, under ESPN's own
spelling. The provider's vocabulary moves between seasons and between its own
surfaces, so this is a value to maintain rather than a settled fact: the weekly
report's matchup strip agrees with ESPN on all 32 while the inactive articles
spell three of them their own way. A club missing from here disagrees with ESPN
rather than joining to the wrong player, and the position decides what that
costs."""


def espn_club(club: str) -> str:
    return _ESPN_CLUBS.get(club, club)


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
_TITLE = "nfl-c-content-header__title"
_ROOFLINE = "nfl-c-content-header__roofline"
_SEASON = re.compile(r"(\d{4}) NFL Injury Report")
_WEEK = re.compile(r"Injuries - WEEK (\d+)")
_TEAM_HEADING = "d3-o-section-sub-title"
_STRIP_ABBREVIATION = "nfl-c-matchup-strip__team-abbreviation"
_STRIP_FULLNAME = "nfl-c-matchup-strip__team-fullname"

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
    clubs: frozenset[str]
    """The abbreviations the matchup strips named. A club recorded outside this
    set is one no strip paired, so the page gave its nickname and nothing here
    can compare it with another source's vocabulary."""


class _ReportParser(HTMLParser):
    """Walks the page, keeping each club's rows under the heading above them.

    A heading whose table is missing must not absorb the next club's rows,
    which is what a partial publication looks like, so a club is recorded as
    reported only where a table opened beneath its own heading.

    A heading names a club by nickname, which no other source here uses. The
    matchup strip above it pairs that same nickname with the abbreviation, so
    the page supplies the translation itself and a club is recorded under the
    abbreviation. The strip renders for every game whether or not a club has
    filed, and it renders before the headings it covers.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found_wrapper = False
        self.title: str | None = None
        self.roofline: str | None = None
        self._title: list[str] | None = None
        self._roofline: list[str] | None = None
        self.saw_filing = False
        self.teams_awaited: list[str] = []
        self.rows: list[tuple[str, list[str], str | None]] = []
        self.abbreviations: dict[str, str] = {}
        self._abbreviation: list[str] | None = None
        self._fullname: list[str] | None = None
        self._strip_club: str | None = None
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
        if _TITLE in classes:
            self._title = []
        elif _ROOFLINE in classes:
            self._roofline = []
        if _WRAPPER in classes:
            self.found_wrapper = True
        if not self.found_wrapper:
            return
        if _TEAM_HEADING in classes:
            self._close_strip()
            self._close_team()
            self._heading = []
        elif _STRIP_ABBREVIATION in classes:
            self._abbreviation = []
        elif _STRIP_FULLNAME in classes:
            self._fullname = []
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
        if self._title is not None:
            self.title = _text(self._title)
            self._title = None
        elif self._roofline is not None:
            self.roofline = _text(self._roofline)
            self._roofline = None
        if not self.found_wrapper:
            return
        if self._heading is not None and tag == "div":
            self._team = self._club_named(_text(self._heading))
            self._heading = None
        elif self._abbreviation is not None and tag == "span":
            self._strip_club = _text(self._abbreviation) or None
            self._abbreviation = None
        elif self._fullname is not None and tag == "a":
            nickname = _text(self._fullname)
            if nickname and self._strip_club is not None:
                self.abbreviations[nickname] = self._strip_club
            self._fullname = None
            self._strip_club = None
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
        if self._title is not None:
            self._title.append(data)
        elif self._roofline is not None:
            self._roofline.append(data)
        elif self._heading is not None:
            self._heading.append(data)
        elif self._abbreviation is not None:
            self._abbreviation.append(data)
        elif self._fullname is not None:
            self._fullname.append(data)
        elif self._cell is not None and self._filing():
            self._cell.append(data)

    def reported_week(self) -> tuple[int, int] | None:
        """The season and week the page's own header says it carries."""
        season = _SEASON.fullmatch(self.title or "")
        week = _WEEK.fullmatch(self.roofline or "")
        if season is None or week is None:
            return None
        return int(season.group(1)), int(week.group(1))

    def _club_named(self, nickname: str) -> str | None:
        return self.abbreviations.get(nickname, nickname) or None

    def _filing(self) -> bool:
        """Inside the club's own table rather than one nested in a cell of it,
        whose rows and cells would otherwise be read over the top of the filing
        being assembled."""
        return self._club is not None and self._depth == self._club_depth

    def close(self) -> None:
        super().close()
        self._close_team()

    def _close_strip(self) -> None:
        """The strip ends where the filings begin. A buffer still open past that
        point was never closed by the tag it expected, and would otherwise read
        the rows below it as a club name."""
        self._abbreviation = None
        self._fullname = None
        self._strip_club = None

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
    """The report on this page for the season and week asked for, which is
    not published while the page carries any other."""
    parser = _ReportParser()
    # Most of the page is chrome the parser discards a tag at a time, and this
    # runs on the event loop of an MCP child mid tool call. The header sits a
    # few kilobytes above the report. The first occurrence of either class
    # never falls after the tag carrying it, so the tags still decide what was
    # found.
    found = next(
        (at for at in (document.find(_TITLE), document.find(_WRAPPER)) if at >= 0),
        -1,
    )
    start = -1 if found < 0 else document.rfind("<", 0, found)
    parser.feed(document if start < 0 else document[start:])
    parser.close()

    reported = parser.reported_week()
    if not parser.found_wrapper or reported != (season, week):
        return InjuryReport(
            season=season,
            week=week,
            state=(
                ReportState.UNREADABLE
                if not parser.found_wrapper or reported is None
                else ReportState.NOT_PUBLISHED
            ),
            observed_at=observed_at,
            age=age,
            rows=(),
            teams_awaited=(),
            clubs=frozenset(),
        )

    source = SourceAttribution(
        provider=PROVIDER,
        authority=AvailabilityAuthority.OFFICIAL_WEEKLY,
        observed_at=observed_at,
    )
    rows = tuple(
        WeeklyInjuryReport(
            season=season,
            week=week,
            team=espn_club(club),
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
    return InjuryReport(
        season=season,
        week=week,
        state=ReportState.PUBLISHED if parser.saw_filing else ReportState.NOT_PUBLISHED,
        observed_at=observed_at,
        age=age,
        rows=rows,
        teams_awaited=tuple(espn_club(club) for club in parser.teams_awaited),
        clubs=frozenset(espn_club(club) for club in parser.abbreviations.values()),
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


@dataclass(frozen=True, slots=True)
class Match:
    """A row joined to a player asked for, and what the rest of the evidence
    said about the join."""

    row: WeeklyInjuryReport
    corroborated: Corroborated


@dataclass(frozen=True, slots=True)
class Selection:
    """The rows asked for, and the players that produced no single one."""

    matched: tuple[Match, ...]
    absent: tuple[str, ...]
    """Asked for and carrying no row. On a published report that is a club
    filing nothing about the player, which is not a statement that he is well."""
    ambiguous: tuple[str, ...]
    """Asked for and matching more than one row, which is never resolved by
    picking one."""
    contradicted: tuple[str, ...]
    """Asked for, and a row carried the name over another player's club and
    position both. The name is shared rather than the player being reported."""


def find_players(report: InjuryReport, wanted: Sequence[Identity]) -> Selection:
    """The rows for these players, joined on the evidence both sources carry."""
    candidates = tuple(
        Identity(
            name=row.player_name,
            club=row.team if row.team in report.clubs else None,
            position=row.position,
        )
        for row in report.rows
    )
    matched: list[Match] = []
    absent: list[str] = []
    ambiguous: list[str] = []
    contradicted: list[str] = []
    for player in dict.fromkeys(wanted):
        join = join_identity(player, candidates)
        if join.matched is not None:
            matched.append(Match(report.rows[join.matched.candidate], join.matched))
        elif join.ambiguous:
            ambiguous.append(player.name)
        elif join.contradicted:
            contradicted.append(player.name)
        else:
            absent.append(player.name)
    return Selection(
        tuple(matched), tuple(absent), tuple(ambiguous), tuple(contradicted)
    )
