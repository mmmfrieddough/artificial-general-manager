"""The game-day inactive lists, as one provider publishes them.

A club's inactive list is final for one game and arrives about ninety minutes
before kickoff, which is inside the window a manager can still act in.

The provider's `/inactives/` page is an editorial placeholder and has carried no
list for three seasons. The lists are published as one article per game wave
instead, at a slug an editor writes, so an article has to be found before it can
be read and the season and week are read out of the games it links rather than
composed into an address.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from html.parser import HTMLParser
from xml.etree import ElementTree

from fantasy_state import AvailabilityAuthority, SourceAttribution

from .injuries import PROVIDER, espn_club
from .transport import PageClient

INACTIVES = "current-inactives"
"""The cache dataset an article is held under."""

INDEX = "publication-index"
"""The cache dataset the sitemap is held under. It is one document listing many,
so it is separated from the articles it names."""

_INDEX_URL = "https://www.nfl.com/sitemap-fast-changing.xml"
_SITEMAP_NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}

_SLUG = "inactives"
"""What an inactive article's address contains and no other article's does. The
rest of the slug is editorial: it names the wave, sometimes the clubs, and
counts the games, so nothing here composes one."""

INDEX_MAX_AGE = 120.0
"""Seconds a listing is reused for. Short, because it is what turns a
publication into a fact this project holds, and the article it names is
published while a lineup can still be changed."""

ARTICLE_MAX_AGE = 120.0
"""Seconds an article is reused for. An article is replaced rather than amended
when a club corrects a list, so a stale read is a wrong list rather than an old
one."""

_GAME_PATH = "/games/"
_LOGO_PATH = "/clubs/logos/"


class InactiveState(Enum):
    """Whether a list was found at all.

    `NOT_PUBLISHED` is no article for a wave yet, which is the ordinary state
    outside the ninety minutes before a kickoff. It is unknown, and in
    particular it is not every player being active.
    """

    PUBLISHED = "published"
    NOT_PUBLISHED = "not_published"
    UNREADABLE = "unreadable"


@dataclass(frozen=True, slots=True)
class Publication:
    """An article the index named, before it has been read."""

    url: str
    published_at: datetime


@dataclass(frozen=True, slots=True)
class InactiveGame:
    """One game's lists, as the provider attributes them.

    `away` and `home` are the clubs under ESPN's spelling. A game whose clubs
    the article never paired with an abbreviation is not recorded at all, since
    a list nothing can attribute to a club is worse than no list.
    """

    season: int
    week: int
    away: str
    home: str
    listed: tuple["InactivePlayer", ...]


@dataclass(frozen=True, slots=True)
class InactivePlayer:
    """One player a club declared inactive for one game.

    The position is always present because it is what tells a player's line
    apart from the venue and kickoff the article lists in the same way.
    """

    club: str
    player_name: str
    position: str
    source: SourceAttribution


@dataclass(frozen=True, slots=True)
class InactiveReport:
    """One article, and how much of it was a list."""

    state: InactiveState
    observed_at: datetime
    age: float
    """Seconds since the provider served the article this was read from."""
    published_at: datetime | None
    games: tuple[InactiveGame, ...]

    @property
    def players(self) -> tuple[InactivePlayer, ...]:
        return tuple(player for game in self.games for player in game.listed)


def _game_scope(href: str) -> tuple[str, str, int, int] | None:
    """The two clubs, season and week an article's game link carries.

    The provider writes `{away}-at-{home}-{season}-reg-{week}`, so the link is
    the only place the article states which season and week it is about. A link
    shaped differently is a game this cannot scope, and an unscoped inactive is
    worse than none.
    """
    slug = href.split(_GAME_PATH, 1)[-1].strip("/").split("?", 1)[0]
    parts = slug.split("-")
    if len(parts) < 5 or parts[-2] not in ("reg", "post", "pre"):
        return None
    try:
        season, week = int(parts[-3]), int(parts[-1])
    except ValueError:
        return None
    if "at" not in parts[:-3]:
        return None
    joiner = parts[:-3].index("at")
    away, home = "-".join(parts[:joiner]), "-".join(parts[joiner + 1 : -3])
    if not away or not home:
        return None
    return away, home, season, week


@dataclass(slots=True)
class _Game:
    scope: tuple[str, str, int, int]
    away: str
    home: str
    listed: list[tuple[str, str, str]]


class _ArticleParser(HTMLParser):
    """Walks an article, keeping each club's players under the game above them.

    The provider names each club twice in a game's header, once as an
    abbreviation in a logo address and once as a nickname in the game's own
    address, and the two logos immediately before that address are the visiting
    club and the home club in the order the address gives them. That pairing is
    the translation the rest of this project needs, and the article supplies it
    itself rather than it being a table to maintain here. An editor sometimes
    leaves an earlier game's address in the header ahead of this one's, so every
    address after the logos is a candidate, and the one nearest the headings
    that names a heading's club is the game.

    The page carries a strip of unrelated fixtures whose addresses are shaped
    like the article's own. A game is recorded only once a heading beneath it
    names one of its clubs, which the strip never does, so the strip is excluded
    by the structure rather than by a rule about where the article begins.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.games: list[_Game] = []
        # Names here share a namespace with the parser this extends, which has
        # taken `_pending` since 3.14.7, so they are chosen not to collide with
        # one it might use.
        self._logos: list[str] = []
        self._candidates: list[_Game] = []
        self._game: _Game | None = None
        self._heading: list[str] | None = None
        self._item: list[str] | None = None
        self._club: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        source = values.get("src") or values.get("data-src") or ""
        href = values.get("href") or ""
        if _LOGO_PATH in source:
            if self._candidates:
                # A logo after a game's address opens the next game's header.
                self._candidates.clear()
                self._logos.clear()
            self._logos.append(source.split(_LOGO_PATH, 1)[1].split("/")[0].strip())
        elif tag == "a" and _GAME_PATH in href:
            self._open(href)
        elif tag == "h3":
            self._heading = []
        elif tag == "li" and self._club is not None:
            self._item = []
        elif tag == "br" and self._item is not None:
            # An editor sometimes files a club's whole list as one item, a
            # player per line.
            self._add(_text(self._item))
            self._item = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "h3" and self._heading is not None:
            self._club = self._club_named(_text(self._heading))
            self._heading = None
        elif tag == "li" and self._item is not None:
            self._add(_text(self._item))
            self._item = None
        elif tag in ("ul", "ol"):
            # A club's players are the list under its heading. The page after
            # the last club carries lists of its own: related news and links.
            self._club = None

    def handle_data(self, data: str) -> None:
        if self._heading is not None:
            self._heading.append(data)
        elif self._item is not None:
            self._item.append(data)

    def _open(self, href: str) -> None:
        """A game's address, held until a heading confirms the article is
        listing it rather than merely linking to it."""
        scope = _game_scope(href)
        if scope is None or len(self._logos) < 2:
            self._logos.clear()
            return
        away, home = self._logos[-2], self._logos[-1]
        self._candidates.append(_Game(scope=scope, away=away, home=home, listed=[]))
        self._club = None

    def _club_named(self, heading: str) -> str | None:
        """A heading names a club by nickname, which only the address above
        translates. A heading naming neither club of the game it sits under ends
        the club rather than carrying the previous one's players on, because a
        list under a club this cannot name is worse than a list nothing claims.
        """
        wanted = heading.strip().lower()
        candidates = self._candidates or ([self._game] if self._game else [])
        game = next(
            (one for one in reversed(candidates) if wanted in _nicknames(one)), None
        )
        if game is None:
            return None
        if self._candidates:
            self.games.append(game)
            self._game = game
            self._candidates.clear()
            self._logos.clear()
        return game.away if wanted == _nicknames(game)[0] else game.home

    def _add(self, item: str) -> None:
        """A list item is the position, or two joined as `WR/KR`, then the name.
        The article's other lists carry prose and a venue, neither of which
        opens with a position."""
        position, _, name = item.partition(" ")
        if (
            self._game is None
            or self._club is None
            or not name
            or not position.replace("/", "").isalpha()
            or not position.isupper()
        ):
            return
        self._game.listed.append((self._club, position, name.strip()))


def _nicknames(game: _Game) -> tuple[str, str]:
    return _nickname(game.scope[0]), _nickname(game.scope[1])


def _nickname(slug: str) -> str:
    """The single word a club heading repeats out of the address's own spelling."""
    return slug.rsplit("-", 1)[-1].lower()


def _text(parts: list[str]) -> str:
    return " ".join(" ".join(parts).split())


def parse_inactives(
    document: str,
    *,
    observed_at: datetime,
    age: float = 0.0,
    published_at: datetime | None = None,
) -> InactiveReport:
    """The lists on one article, scoped by the games it links."""
    parser = _ArticleParser()
    parser.feed(document)
    parser.close()

    source = SourceAttribution(
        provider=PROVIDER,
        authority=AvailabilityAuthority.OFFICIAL_GAME_DAY,
        observed_at=observed_at,
        effective_at=published_at,
    )
    games = tuple(
        InactiveGame(
            season=game.scope[2],
            week=game.scope[3],
            away=espn_club(game.away),
            home=espn_club(game.home),
            listed=tuple(
                InactivePlayer(
                    club=espn_club(club),
                    player_name=name,
                    position=position,
                    source=source,
                )
                for club, position, name in game.listed
            ),
        )
        for game in parser.games
    )
    if not games:
        state = InactiveState.UNREADABLE
    elif any(game.listed for game in games):
        state = InactiveState.PUBLISHED
    else:
        state = InactiveState.NOT_PUBLISHED
    return InactiveReport(
        state=state,
        observed_at=observed_at,
        age=age,
        published_at=published_at,
        games=games,
    )


def parse_index(document: str) -> tuple[Publication, ...]:
    """The inactive articles a sitemap named, newest first.

    The index is the whole site's recent output, and an inactive article is the
    one whose address says so. Anything the index cannot be read as lists
    nothing rather than raising, because a malformed index is a source failure
    and not a statement that nobody published.
    """
    try:
        root = ElementTree.fromstring(document)
    except ElementTree.ParseError:
        return ()
    found: list[Publication] = []
    for entry in root.findall("s:url", _SITEMAP_NS):
        location = entry.findtext("s:loc", namespaces=_SITEMAP_NS) or ""
        changed = entry.findtext("s:lastmod", namespaces=_SITEMAP_NS) or ""
        if _SLUG not in location.rsplit("/", 1)[-1]:
            continue
        when = _timestamp(changed)
        if when is not None:
            found.append(Publication(url=location, published_at=when))
    return tuple(sorted(found, key=lambda one: one.published_at, reverse=True))


def _timestamp(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value).astimezone(UTC)
    except ValueError:
        return None


async def read_index(
    client: PageClient, *, max_age: float = INDEX_MAX_AGE
) -> tuple[Publication, ...]:
    """The inactive articles the provider has published lately, newest first."""
    page = await client.get_page(
        operation="read_index", dataset=INDEX, url=_INDEX_URL, max_age=max_age
    )
    return parse_index(page.text)


async def read_inactives(
    client: PageClient,
    publication: Publication,
    *,
    observed_at: datetime,
    max_age: float = ARTICLE_MAX_AGE,
) -> InactiveReport:
    """One published article's lists."""
    page = await client.get_page(
        operation="read_inactives",
        dataset=INACTIVES,
        url=publication.url,
        max_age=max_age,
    )
    return parse_inactives(
        page.text,
        observed_at=observed_at,
        age=page.age,
        published_at=publication.published_at,
    )


async def read_current_inactives(
    client: PageClient,
    *,
    observed_at: datetime,
    limit: int = 3,
    max_age: float = ARTICLE_MAX_AGE,
) -> tuple[InactiveReport, ...]:
    """Every list published for a wave still in play, newest first.

    A wave gets its own article, so a Sunday afternoon has one behind it and
    often one ahead of it, and reading only the newest would drop a game that
    has not kicked off. Each report carries the games it is about, and it is
    those that decide what still applies rather than the order they arrived in.
    """
    published = await read_index(client, max_age=min(max_age, INDEX_MAX_AGE))
    return tuple(
        [
            await read_inactives(client, one, observed_at=observed_at, max_age=max_age)
            for one in published[:limit]
        ]
    )


def current_state(reports: Sequence[InactiveReport]) -> InactiveState:
    """What is known overall, given every article read for the waves in play.

    Nothing published is the ordinary state outside the ninety minutes before a
    kickoff, and it is unknown rather than every player being available. One
    article that did not read leaves the whole answer unknown too, because there
    is no way to tell a wave nobody filed for from a wave this failed to read.
    """
    if not reports:
        return InactiveState.NOT_PUBLISHED
    if any(report.state is InactiveState.UNREADABLE for report in reports):
        return InactiveState.UNREADABLE
    if any(report.state is InactiveState.PUBLISHED for report in reports):
        return InactiveState.PUBLISHED
    return InactiveState.NOT_PUBLISHED


def games_for(
    reports: Sequence[InactiveReport], *, season: int, week: int
) -> tuple[InactiveGame, ...]:
    """The games these reports carry for one week of one season.

    A prior week's article stays in the index for days, and its lists remain
    true about games that have finished. Nothing here lets one of those speak
    for a later game.
    """
    return tuple(
        game
        for report in reports
        for game in report.games
        if (game.season, game.week) == (season, week)
    )
