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
    InjuryReport,
    Match,
    PageClient,
    espn_club,
    find_players,
    open_client,
    read_weekly_report,
)
from fantasy_engine import Evidence, Identity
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
    club: str
    position: str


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
        club=espn_club(row.team),
        position=row.position,
        practice=row.participation.value,
        designation=row.designation.value,
        reason=row.injury,
        disagreed=tuple(
            named
            for named, evidence in (("club", match.club), ("position", match.position))
            if evidence is Evidence.DISAGREES
        ),
    )


def open_source() -> PageClient:
    """The shared cache with no observation record beneath it: this provider is
    read on terms that do not cover keeping a history of what it published."""
    return open_client(open_read_cache(state_path(), source=CACHE_SOURCE))


def build_server(connect: Callable[[], PageClient] = open_source) -> MCPServer:
    server = MCPServer(name="fantasy-data", version=version("fantasy-data-mcp"))
    source = connect()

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
        are tolerated, and a field left blank is read as evidence you do not
        hold rather than as a mismatch. Every club named back is in ESPN's
        spelling too. Ask for the players a decision turns on: the report runs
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

    return server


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
        clubs_awaited=tuple(espn_club(club) for club in report.teams_awaited),
    )


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    build_server().run()
