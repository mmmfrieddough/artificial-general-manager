"""The official weekly injury report, as one provider publishes it.

The report is the latest filing for a week rather than a practice history: a
player appears at most once on it, so nothing here reconstructs a
Wednesday-to-Friday progression.

An unpublished page does not look unpublished. It renders its whole scaffold,
every game and all 32 club headings, and carries no tables. Completeness keys
on tables and rows for that reason.

Nor does a week not yet reached look like one. Its address redirects to the
current week's page, so the week is read off the page rather than trusted from
the address.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from html.parser import HTMLParser
from urllib.parse import urlsplit

from fantasy_engine import Corroborated, Identity, join_identity
from fantasy_state import (
    AvailabilityAuthority,
    GameDesignation,
    PracticeParticipation,
    SourceAttribution,
    WeeklyInjuryReport,
)

from .transport import PageClient, Redirected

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

_PATH = "/injuries/league/{season}/REG{week}"
_URL = "https://www.nfl.com" + _PATH
_WEEK_ADDRESS = re.compile(r"/injuries/league/\d+/[a-z]+\d+")
"""Any week's address as the page's selector gives it, postseason included."""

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
    """Whether the page carried a report for the week asked for.

    A page carrying another week's report is `NOT_PUBLISHED` for this one, and
    a page that does not say which week it carries is `UNREADABLE`.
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


type PrintedRow = tuple[str, str, str, str, str]
"""A player's name, position, injury, practice participation and game status,
as the page prints them."""


@dataclass(frozen=True, slots=True)
class WeeklyFilings:
    """One week's page word for word."""

    state: ReportState
    clubs: Mapping[str, Mapping[str, PrintedRow] | None]
    """Each club on a page carrying the week, under the abbreviation its
    matchup strip gives it: its rows by the player's profile slug, or by his
    name where no profile is linked, and nothing where its heading rendered
    with no table under it. A page carrying another week has no club."""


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
        # The season and week selectors mark the address of the page actually
        # served, which is not the one asked for when it redirected.
        self.selected: set[str] = set()
        self.headings: list[str] = []
        self.filed: list[str] = []
        self.teams_awaited: list[str] = []
        self.rows: list[tuple[str, list[str], str | None]] = []
        self.misshapen = 0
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
        values = dict(attrs)
        if tag == "option" and "selected" in values:
            self.selected.add((values.get("value") or "").lower())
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
                self.filed.append(self._team)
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
            self._team = self._club_named(_text(self._heading))
            if self._team is not None:
                self.headings.append(self._team)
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
            elif self._cells:
                self.misshapen += 1
            self._cells = None
            self._slug = None

    def handle_data(self, data: str) -> None:
        if self._heading is not None:
            self._heading.append(data)
        elif self._abbreviation is not None:
            self._abbreviation.append(data)
        elif self._fullname is not None:
            self._fullname.append(data)
        elif self._cell is not None and self._filing():
            self._cell.append(data)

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


def _parsed(
    document: str, *, season: int, week: int
) -> tuple[_ReportParser, ReportState | None]:
    """The page parsed, and why it carries no report for the week asked for
    where it carries none. A page that names no week, or that carries this
    one with no club headings or with a row of another width, is not the page
    this parser was written against, and is unreadable rather than a week
    nobody filed or a club that filed nobody."""
    parser = _ReportParser()
    # Most of the page is chrome the parser discards a tag at a time, and this
    # runs on the event loop of an MCP child mid tool call, so parsing starts at
    # the selectors, which sit a few kilobytes above the report. The first
    # occurrence of the wrapper's own class never falls after the tag carrying
    # it, so the tag still decides whether the report was found at all.
    found = min(
        (at for at in (document.find("<select"), document.find(_WRAPPER)) if at >= 0),
        default=-1,
    )
    start = -1 if found < 0 else document.rfind("<", 0, found)
    parser.feed(document if start < 0 else document[start:])
    parser.close()

    if not parser.found_wrapper or not any(
        _WEEK_ADDRESS.fullmatch(value) for value in parser.selected
    ):
        return parser, ReportState.UNREADABLE
    if _PATH.format(season=season, week=week).lower() not in parser.selected:
        return parser, ReportState.NOT_PUBLISHED
    if not parser.headings or parser.misshapen:
        return parser, ReportState.UNREADABLE
    return parser, None


def _source(observed_at: datetime) -> SourceAttribution:
    return SourceAttribution(
        provider=PROVIDER,
        authority=AvailabilityAuthority.OFFICIAL_WEEKLY,
        observed_at=observed_at,
    )


def _row(
    cells: Sequence[str],
    *,
    season: int,
    week: int,
    club: str,
    source: SourceAttribution,
    key: str | None,
) -> WeeklyInjuryReport:
    name, position, injury, practice, game = cells
    return WeeklyInjuryReport(
        season=season,
        week=week,
        team=espn_club(club),
        player_name=name,
        participation=_PRACTICE.get(practice.lower(), PracticeParticipation.UNKNOWN),
        designation=(
            GameDesignation.NONE
            if not game
            else _DESIGNATION.get(game.lower(), GameDesignation.UNKNOWN)
        ),
        source=source,
        position=position or None,
        injury=injury or None,
        source_key=key,
    )


def filed_report(
    filings: Mapping[str, Mapping[str, Sequence[str]] | None],
    *,
    season: int,
    week: int,
    observed_at: datetime,
) -> InjuryReport:
    """The week's report from each club's filing as `WeeklyFilings` carries
    it, as `parse_weekly_report` reads the page they came from."""
    source = _source(observed_at)
    rows = tuple(
        _row(cells, season=season, week=week, club=club, source=source, key=key)
        for club, filed in filings.items()
        for key, cells in (filed or {}).items()
    )
    return InjuryReport(
        season=season,
        week=week,
        state=(
            ReportState.PUBLISHED
            if any(filed is not None for filed in filings.values())
            else ReportState.NOT_PUBLISHED
        ),
        observed_at=observed_at,
        age=0.0,
        rows=rows,
        teams_awaited=tuple(
            espn_club(club) for club, filed in filings.items() if filed is None
        ),
        clubs=frozenset(espn_club(club) for club in filings),
    )


def parse_weekly_report(
    document: str, *, season: int, week: int, observed_at: datetime, age: float = 0.0
) -> InjuryReport:
    """The report on this page for the season and week asked for, which is
    not published while the page carries any other."""
    parser, absent = _parsed(document, season=season, week=week)
    if absent is not None:
        return InjuryReport(
            season=season,
            week=week,
            state=absent,
            observed_at=observed_at,
            age=age,
            rows=(),
            teams_awaited=(),
            clubs=frozenset(),
        )

    source = _source(observed_at)
    rows = tuple(
        _row(cells, season=season, week=week, club=club, source=source, key=slug)
        for club, cells, slug in parser.rows
    )
    return InjuryReport(
        season=season,
        week=week,
        state=ReportState.PUBLISHED if parser.filed else ReportState.NOT_PUBLISHED,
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


def parse_weekly_filings(document: str, *, season: int, week: int) -> WeeklyFilings:
    """Each club's filing on this page for the season and week asked for. A
    heading no matchup strip pairs with an abbreviation makes the page
    unreadable: kept under its nickname, the club's filings would split between
    two names whenever the pairing came and went."""
    parser, absent = _parsed(document, season=season, week=week)
    if absent is not None:
        return WeeklyFilings(absent, {})
    if not set(parser.headings) <= set(parser.abbreviations.values()):
        return WeeklyFilings(ReportState.UNREADABLE, {})
    filed: dict[str, dict[str, PrintedRow]] = {club: {} for club in parser.filed}
    for club, cells, slug in parser.rows:
        name, position, injury, practice, game = cells
        filed[club][slug or name] = (name, position, injury, practice, game)
    return WeeklyFilings(
        ReportState.PUBLISHED if parser.filed else ReportState.NOT_PUBLISHED,
        {club: filed.get(club) for club in parser.headings},
    )


async def read_weekly_filings(
    client: PageClient, *, season: int, week: int
) -> WeeklyFilings:
    """Each club's filing for one week of one season, asked for afresh. A
    client that does not follow redirects learns from the redirect alone that
    NFL.com has not reached the week, which sends its address to another
    week's page."""
    try:
        page = await client.get_page(
            operation="read_weekly_filings",
            dataset=WEEKLY_REPORT,
            url=_URL.format(season=season, week=week),
            max_age=0.0,
        )
    except Redirected as redirect:
        try:
            target = urlsplit(redirect.location).path.lower()
        except ValueError:
            target = ""
        elsewhere = (
            _WEEK_ADDRESS.fullmatch(target)
            and target != _PATH.format(season=season, week=week).lower()
        )
        return WeeklyFilings(
            ReportState.NOT_PUBLISHED if elsewhere else ReportState.UNREADABLE, {}
        )
    return parse_weekly_filings(page.text, season=season, week=week)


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
