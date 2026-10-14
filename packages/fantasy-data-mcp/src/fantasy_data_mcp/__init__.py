"""Agent-facing stdio MCP adapter for current football data."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import version
from typing import Annotated

from fantasy_data import (
    CACHE_SOURCE,
    FINAL_WEEK,
    FIRST_WEEK,
    DepthChart,
    Headlines,
    InactiveReport,
    InjuryReport,
    Match,
    NflTransactions,
    PageClient,
    SourceError,
    current_state,
    find_players,
    games_for,
    open_client,
    open_site_client,
    read_current_inactives,
    read_depth_chart,
    read_headlines,
    read_nfl_transactions,
    read_weekly_report,
)
from fantasy_engine import Identity
from fantasy_mcp import Server
from fantasy_state import (
    open_read_cache,
    read_installation,
    state_path,
)
from fantasy_telemetry import configure, log_file
from mcp.server.mcpserver import MCPServer
from pydantic import Field

SERVICE = "fantasy-data-mcp"


@dataclass(frozen=True)
class RequestedPlayer:
    """One player to ask about, as ESPN describes him."""

    name: str
    club: Annotated[str, Field(min_length=1)]
    position: Annotated[str, Field(min_length=1)]


@dataclass(frozen=True)
class ReportedPlayer:
    player: str
    club: str
    position: str | None
    practice: str
    designation: str
    reason: str | None
    disagreed: tuple[str, ...]


@dataclass(frozen=True)
class InjuryReportView:
    season: int
    week: int
    published: str
    age_seconds: float
    reported: tuple[ReportedPlayer, ...]
    absent: tuple[str, ...]
    ambiguous: tuple[str, ...]
    contradicted: tuple[str, ...]
    clubs_awaited: tuple[str, ...]


def _reported(match: Match) -> ReportedPlayer:
    row = match.row
    return ReportedPlayer(
        player=row.player_name,
        club=row.team,
        position=row.position,
        practice=row.participation.value,
        designation=row.designation.value,
        reason=row.injury,
        disagreed=match.corroborated.disagreed,
    )


@dataclass(frozen=True)
class ListedPlayer:
    player: str
    club: str
    position: str


@dataclass(frozen=True)
class GameInactives:
    away: str
    home: str
    inactive: tuple[ListedPlayer, ...]


@dataclass(frozen=True)
class InactivesView:
    season: int
    week: int
    published: str
    published_at: str | None
    age_seconds: float
    games: tuple[GameInactives, ...]
    clubs_without_a_listed_game: tuple[str, ...]


@dataclass(frozen=True)
class TaggedPlayer:
    player: str
    player_id: int


@dataclass(frozen=True)
class HeadlineItem:
    headline: str
    summary: str | None
    published_at: str | None
    clubs: tuple[str, ...]
    players: tuple[TaggedPlayer, ...]


@dataclass(frozen=True)
class HeadlinesView:
    age_seconds: float
    headlines: tuple[HeadlineItem, ...]


type Club = Annotated[str, Field(pattern=r"^[A-Za-z]{2,3}$")]
"""An NFL abbreviation, which is also a path segment in the provider's address,
so nothing but letters reaches it."""

MOST_CLUBS = 4
"""Clubs one depth read covers. Each is its own request to the provider, and a
decision about one injured starter turns on one or two."""


@dataclass(frozen=True)
class DepthPlayerView:
    player: str
    player_id: int


@dataclass(frozen=True)
class DepthSlotView:
    slot: str
    players: tuple[DepthPlayerView, ...]


@dataclass(frozen=True)
class ClubDepthView:
    club: str
    age_seconds: float
    slots: tuple[DepthSlotView, ...]


@dataclass(frozen=True)
class DepthChartsView:
    charts: tuple[ClubDepthView, ...]
    unreadable: tuple[str, ...]


@dataclass(frozen=True)
class NflTransactionItem:
    day: str
    club: str
    description: str


@dataclass(frozen=True)
class NflTransactionsView:
    age_seconds: float
    transactions: tuple[NflTransactionItem, ...]


def open_source() -> PageClient:
    """The shared cache with no observation record beneath it: this provider is
    read on terms that do not cover keeping a history of what it published."""
    return open_client(open_read_cache(state_path(), source=CACHE_SOURCE))


def open_site_source() -> PageClient:
    """ESPN's Site host, through the same shared cache as `open_source`."""
    return open_site_client(open_read_cache(state_path(), source=CACHE_SOURCE))


def build_server(
    connect: Callable[[], PageClient] = open_source,
    connect_site: Callable[[], PageClient] = open_site_source,
) -> MCPServer:
    server = Server(name="fantasy-data", version=version("fantasy-data-mcp"))
    source = connect()
    site = connect_site()

    @server.tool()
    async def football_get_injury_report(
        players: Annotated[Sequence[RequestedPlayer], Field(min_length=1)],
        week: Annotated[int, Field(ge=FIRST_WEEK, le=FINAL_WEEK)],
    ) -> InjuryReportView:
        """What the clubs officially reported about these players this week.

        The one official statement of practice participation and game
        designation, and it is the **latest** filing for the week rather than a
        Wednesday-to-Friday progression: a player carries at most one row, and
        no daily history is published or available.

        Each of `players` is one player as ESPN describes him, copied from a
        roster or the available pool: `name` in full, `club` the NFL
        abbreviation, `position` the one ESPN gives him. All three are
        evidence, because this provider carries no ESPN id and the report is
        mostly players no fantasy lineup starts, several of whom share a name
        with one it does. A generational suffix and an accent on either side
        are tolerated, and a club is named back in the spelling it was asked
        for. Ask for the players a decision turns on: the report runs
        to roughly three hundred rows a week and two in three are at positions
        no fantasy lineup starts. `week` is an NFL week of the season this
        installation is bound to; no other season is reachable.

        `published` is what to read before anything else.
        `published`: clubs have filed, and `reported` is what they filed.
        `not_published`: the page rendered and carries no report at all. This
        is **unknown, not a clean bill of health for anyone**. An unpublished
        page renders its full scaffold at a normal size, so it does not look
        empty, and every player asked for comes back under `absent` for the
        same reason a genuinely unlisted player does.
        `unreadable`: the page was not the report, which is a source failure.

        `absent` are players carrying no row. On a published report that means
        the club filed nothing about them, which is a club's silence rather
        than a statement that a player practiced fully or will play.
        `ambiguous` are names matching more than one row; nothing picks one.
        `contradicted` are players whose name was on the report over another
        player's club and position both, so the row was refused rather than
        joined; nothing more is reported about them than about an absent one.
        `clubs_awaited` are clubs whose heading rendered with no filing under
        it, so a player of theirs under `absent` is a filing still to come.

        `disagreed` on a reported row names the evidence that did not match
        while the rest did, `club` after a trade and `position` where the two
        sources classify a player differently. One disagreement leaves the join
        standing; it is worth reading before acting on a surprising row.

        `designation` is the club's own: `out` is a hard exclusion, while
        `questionable` and `doubtful` are forecasts and neither excludes a
        player nor adjusts a projection. `none` is a player carried on the
        report with no designation.

        `practice` describes a practice and never becomes a game designation.
        It is `full`, `limited`, `did_not_participate`, or `unknown` where the
        club left the column blank, which is not the same as a player who did
        not practice. Both fields arrive as `unknown` where the club wrote a
        word this does not decode. `reason` is the club's free text and carries
        a personal or non-injury absence in the same field as a body part.

        `age_seconds` is how long ago the provider served this page.
        """
        installation = read_installation()
        report = await read_weekly_report(
            source,
            season=installation.season,
            week=week,
            observed_at=datetime.now(UTC),
        )
        return _view(report, players)

    @server.tool()
    async def football_get_game_day_inactives(
        clubs: Annotated[Sequence[str], Field(min_length=1)],
        week: Annotated[int, Field(ge=FIRST_WEEK, le=FINAL_WEEK)],
    ) -> InactivesView:
        """Which players a club has declared it will not dress for its game.

        A club exchanges this list about ninety minutes before kickoff and it is
        final for that game: a listed player will not play, whatever any earlier
        forecast said. It is not a health report and carries no reason.

        `clubs` are NFL abbreviations as ESPN spells them. Ask for the clubs a
        decision turns on, your own and the ones you are choosing a defense
        against; a full slate runs to roughly two hundred players and most of
        them are at positions no fantasy lineup starts. `week` is an NFL week of
        the season this installation is bound to.

        `published` is what to read before anything else.
        `published`: at least one list was found, and `games` is what it said.
        `not_published`: no list has been published for a game yet. This is the
        ordinary state until about ninety minutes before kickoff and it is
        **unknown, not everybody being available**.
        `unreadable`: something was published and did not read, which is a
        source failure and also unknown.

        `games` carries only games in the week asked for, so an earlier week's
        list can never speak for a later game. `inactive` is every player that
        club listed, at every position, because a defensive line missing two
        starters is worth knowing when choosing a defense even though it never
        changes a projection.

        A club under `clubs_without_a_listed_game` had no list found for it.
        That is a filing still to come or a game not on this slate, and it is
        **not a statement that the club listed nobody**. A player absent from a
        list that was found is not declared inactive, which is as much as this
        source says about him: it does not make him healthy or certain to play.

        `published_at` is when the provider published the newest list read, and
        `age_seconds` how long ago it was fetched. Both matter here in a way
        they do not elsewhere, because a list minutes old is the point of it.
        """
        installation = read_installation()
        reports = await read_current_inactives(source, observed_at=datetime.now(UTC))
        return _inactives(reports, clubs, season=installation.season, week=week)

    @server.tool()
    async def football_get_headlines() -> HeadlinesView:
        """ESPN's current top NFL headlines, in ESPN's own order.

        The same headlines the reference shows, read again: ask when they may
        have moved during a long turn, or for a summary or a tag the reference
        cut short. It takes nothing because there is nothing to search; it is
        not a news search and reaches no other article.

        ESPN ranks for general NFL interest rather than fantasy importance, so
        a player's absence here says nothing about him. `clubs` are the NFL
        abbreviations and `players` the players ESPN tagged, with the ESPN
        player id the league uses.

        A headline may establish a role or availability fact, as an attributed
        external fact. Where one conflicts with an ESPN designation, an official
        inactive list, or a projection, that field governs.

        `published_at` is when ESPN published the item, and `age_seconds` how
        long ago the feed was fetched.
        """
        return _headlines(await read_headlines(source))

    @server.tool()
    async def football_get_depth_chart(
        clubs: Annotated[Sequence[Club], Field(min_length=1, max_length=MOST_CLUBS)],
    ) -> DepthChartsView:
        """Who each club lists behind whom, at the positions a fantasy lineup
        starts: QB, RB, FB where the club lists one, WR1 to WR3, TE and PK.

        Ask when a starter is hurt or out and the question is who takes over.
        `clubs` are NFL abbreviations as ESPN spells them.

        This is the order ESPN publishes for the club, starter first in each
        slot. It says who is listed behind whom and nothing about how snaps or
        touches will split, and a club's chart can trail a move it has already
        made. Where it conflicts with an ESPN designation, an official inactive
        list or a projection, that field governs. A player listed here can be
        hurt, inactive or on injured reserve: read his own status before
        counting on him. `player_id` is the ESPN player id the league uses.

        `unreadable` names clubs the provider gave no chart for, which is a
        source failure or an abbreviation it does not know, not an empty chart.
        `age_seconds` is how long ago each chart was fetched.
        """
        charts: list[ClubDepthView] = []
        unreadable: list[str] = []
        for club in dict.fromkeys(club.upper() for club in clubs):
            try:
                charts.append(_depth(await read_depth_chart(site, club=club)))
            except SourceError:
                unreadable.append(club)
        return DepthChartsView(charts=tuple(charts), unreadable=tuple(unreadable))

    @server.tool()
    async def football_get_nfl_transactions(
        clubs: Annotated[Sequence[Club], Field(min_length=1)],
    ) -> NflTransactionsView:
        """The NFL signings, releases, trades and list moves these clubs filed
        in the last seven days, newest first, in ESPN's own words.

        The reference shows the ones naming a player or defense it carries;
        ask here for the rest of a club's moves, such as who it signed after
        losing a starter. `clubs` are NFL abbreviations as ESPN spells them.

        ESPN files one entry per club per day, naming each player with his
        position, and stamps it with the day only. It is not a complete ledger:
        a move ESPN did not file is absent, and a club with no entry is not a
        club that made no move. A move is an attributed external fact; where
        one conflicts with an ESPN designation, a player's club as the league
        shows it, or a projection, that field governs.

        `age_seconds` is how long ago the feed was fetched.
        """
        wanted = {club.upper() for club in clubs}
        moves = await read_nfl_transactions(site, today=datetime.now(UTC).date())
        return _transactions(moves, wanted)

    return server


def _depth(chart: DepthChart) -> ClubDepthView:
    return ClubDepthView(
        club=chart.club,
        age_seconds=chart.age,
        slots=tuple(
            DepthSlotView(
                slot=slot.slot,
                players=tuple(
                    DepthPlayerView(player=player.name, player_id=player.athlete_id)
                    for player in slot.players
                ),
            )
            for slot in chart.slots
        ),
    )


def _transactions(moves: NflTransactions, clubs: set[str]) -> NflTransactionsView:
    return NflTransactionsView(
        age_seconds=moves.age,
        transactions=tuple(
            NflTransactionItem(
                day=move.day.isoformat(), club=move.club, description=move.description
            )
            for move in moves.items
            if move.club in clubs
        ),
    )


def _headlines(headlines: Headlines) -> HeadlinesView:
    return HeadlinesView(
        age_seconds=headlines.age,
        headlines=tuple(
            HeadlineItem(
                headline=item.headline,
                summary=item.description,
                published_at=None
                if item.published_at is None
                else item.published_at.isoformat(),
                clubs=item.clubs,
                players=tuple(
                    TaggedPlayer(player=athlete.name, player_id=athlete.athlete_id)
                    for athlete in item.athletes
                ),
            )
            for item in headlines.items
        ),
    )


def _inactives(
    reports: Sequence[InactiveReport],
    clubs: Sequence[str],
    *,
    season: int,
    week: int,
) -> InactivesView:
    wanted = {club.strip().upper() for club in clubs if club.strip()}
    games = games_for(reports, season=season, week=week)
    listed = tuple(
        GameInactives(
            away=game.away,
            home=game.home,
            inactive=tuple(
                ListedPlayer(
                    player=player.player_name,
                    club=player.club,
                    position=player.position,
                )
                for player in game.listed
                if player.club in wanted
            ),
        )
        for game in games
        if wanted & {game.away, game.home}
    )
    published = [
        report.published_at for report in reports if report.published_at is not None
    ]
    return InactivesView(
        season=season,
        week=week,
        published=current_state(reports).value,
        published_at=max(published).isoformat() if published else None,
        age_seconds=min((report.age for report in reports), default=0.0),
        games=listed,
        clubs_without_a_listed_game=tuple(
            sorted(
                wanted - {club for game in listed for club in (game.away, game.home)}
            )
        ),
    )


def _view(report: InjuryReport, players: Sequence[RequestedPlayer]) -> InjuryReportView:
    selection = find_players(
        report,
        [
            # A field left blank says nothing about the player, and reading it
            # as a disagreement would refuse him a row over his own name.
            Identity(
                name=player.name,
                club=player.club.strip() or None,
                position=player.position.strip() or None,
            )
            for player in players
        ],
    )
    return InjuryReportView(
        season=report.season,
        week=report.week,
        published=report.state.value,
        age_seconds=report.age,
        reported=tuple(_reported(match) for match in selection.matched),
        absent=selection.absent,
        ambiguous=selection.ambiguous,
        contradicted=selection.contradicted,
        clubs_awaited=report.teams_awaited,
    )


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    build_server().run()
