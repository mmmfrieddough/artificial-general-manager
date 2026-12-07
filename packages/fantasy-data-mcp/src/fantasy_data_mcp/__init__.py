"""Agent-facing stdio MCP adapter for current football data."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import version
from typing import Annotated

from fantasy_data import (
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
    open_shared_client,
    read_current_inactives,
    read_depth_chart,
    read_headlines,
    read_nfl_transactions,
    read_weekly_report,
)
from fantasy_engine import Identity
from fantasy_mcp import Server
from fantasy_state import read_installation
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
class DepthSlotView:
    slot: str
    players: tuple[TaggedPlayer, ...]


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
    moves: tuple[str, ...]


@dataclass(frozen=True)
class NflTransactionsView:
    age_seconds: float
    transactions: tuple[NflTransactionItem, ...]


def build_server(
    connect: Callable[[], PageClient] = open_shared_client,
) -> MCPServer:
    server = Server(name="fantasy-data", version=version("fantasy-data-mcp"))
    source = connect()

    @server.tool()
    async def football_get_injury_report(
        players: Annotated[
            Sequence[RequestedPlayer],
            Field(
                min_length=1,
                description=(
                    "Each player as ESPN describes him, copied from a roster or"
                    " the available pool: `name` in full, `club` the NFL"
                    " abbreviation, `position` the one ESPN gives him. All three"
                    " are evidence, because this report carries no ESPN id and"
                    " many of its players share a name with one a lineup starts."
                    " A generational suffix and an accent are tolerated. Name the"
                    " players a decision turns on: the report runs to about three"
                    " hundred rows a week."
                ),
            ),
        ],
        week: Annotated[
            int,
            Field(
                ge=FIRST_WEEK,
                le=FINAL_WEEK,
                description=(
                    "An NFL week of the season this installation is bound to; no"
                    " other season is reachable."
                ),
            ),
        ],
    ) -> InjuryReportView:
        """What the clubs officially reported about these players this week:
        the latest filing only, so a player has at most one row and there is no
        daily history.

        Read `published` first. `not_published` means no club has filed yet,
        which is **unknown, not a clean bill of health**: every player asked
        for then comes back under `absent`, as an unlisted one does.
        `unreadable` is a source failure.

        On a published report, `absent` is a club's silence, not a statement
        that he practiced or will play, and a club under `clubs_awaited` has
        not filed yet. `ambiguous` and `contradicted` players matched no single
        row. `disagreed` names evidence that did not match on a row joined
        anyway: read it before acting on a surprising row.

        `designation` is the club's: `out` excludes him, while `questionable`
        and `doubtful` are forecasts that exclude nobody and adjust no
        projection. `practice` never becomes a designation, and its `unknown`
        is a blank column rather than a missed practice. `reason` is free text
        and may be a non-injury absence.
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
        clubs: Annotated[
            Sequence[str],
            Field(
                min_length=1,
                description=(
                    "NFL abbreviations as ESPN spells them. Name the clubs a"
                    " decision turns on, your own and those you are choosing a"
                    " defense against: a full slate runs to about two hundred"
                    " players."
                ),
            ),
        ],
        week: Annotated[
            int,
            Field(
                ge=FIRST_WEEK,
                le=FINAL_WEEK,
                description="An NFL week of the season this installation is bound to.",
            ),
        ],
    ) -> InactivesView:
        """Which players a club has declared it will not dress for its game.

        A club exchanges this list about ninety minutes before kickoff and it is
        final for that game: a listed player will not play, whatever any earlier
        forecast said. It is not a health report and carries no reason.

        Read `published` first. `not_published` is the ordinary state until
        about ninety minutes before kickoff and is **unknown, not everybody
        being available**. `unreadable` is a source failure, also unknown.

        `games` holds only the week asked for, and `inactive` is every player a
        club listed, at every position. A club under
        `clubs_without_a_listed_game` had no list found: a filing still to come
        or a game not on this slate, **not a club that listed nobody**. A player
        missing from a list that was found is not declared inactive, and that
        is all it says about him.

        `published_at` is when the newest list read was published, and
        `age_seconds` how long ago it was fetched; a list minutes old is the
        point of this tool.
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
                charts.append(_depth(await read_depth_chart(source, club=club)))
            except SourceError:
                unreadable.append(club)
        return DepthChartsView(charts=tuple(charts), unreadable=tuple(unreadable))

    @server.tool()
    async def football_get_nfl_transactions(
        clubs: Annotated[Sequence[Club], Field(min_length=1)],
    ) -> NflTransactionsView:
        """The NFL signings, releases, trades and list moves these clubs filed
        in the last seven days, newest first, in ESPN's own words.

        The reference shows the moves at QB, RB, FB, WR, TE and K, without
        practice-squad signings and releases; ask here for everything a club
        filed, such as a starting lineman or defender placed on injured reserve.
        `clubs` are NFL abbreviations as ESPN spells them.

        ESPN files one entry per club per day, each of `moves` one sentence
        naming players after their positions, and stamps it with the day only. It is not a complete ledger:
        a move ESPN did not file is absent, and a club with no entry is not a
        club that made no move. A move is an attributed external fact; where
        one conflicts with an ESPN designation, a player's club as the league
        shows it, or a projection, that field governs.

        `age_seconds` is how long ago the feed was fetched.
        """
        wanted = {club.upper() for club in clubs}
        moves = await read_nfl_transactions(source, now=datetime.now(UTC))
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
                    TaggedPlayer(player=player.name, player_id=player.athlete_id)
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
                day=move.day.isoformat(), club=move.club, moves=move.moves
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
