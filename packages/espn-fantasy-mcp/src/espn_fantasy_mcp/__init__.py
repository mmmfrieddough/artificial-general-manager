"""Agent-facing stdio MCP adapter for ESPN Fantasy."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from importlib.metadata import version
from typing import Annotated, Literal

from espn_fantasy import (
    LAST_PROJECTED_WEEK,
    DraftRecord,
    DraftSchedule,
    PlayerRead,
    read_draft_board,
    read_draft_record,
    read_draft_schedule,
    read_league,
    read_players,
)
from espn_fantasy.transport import CACHE_SOURCE, EspnHttpClient
from fantasy_state import open_read_cache
from fantasy_telemetry import configure, log_file
from mcp.server.mcpserver import MCPServer
from pydantic import Field

from .installation import (
    is_configured,
    read_credentials,
    read_installation,
    state_path,
)
from .writes import BoardWrite, configured_write_mode, submit_draft_board

SERVICE = "espn-fantasy-mcp"


@dataclass(frozen=True)
class ConnectionStatus:
    status: Literal["not_configured", "unknown"]


def open_connection() -> EspnHttpClient:
    return EspnHttpClient(
        credentials=read_credentials,
        cache=open_read_cache(state_path(), source=CACHE_SOURCE),
    )


def build_server(connect: Callable[[], EspnHttpClient] = open_connection) -> MCPServer:
    server = MCPServer(name="espn-fantasy", version=version("espn-fantasy-mcp"))
    espn = connect()

    @server.tool()
    def espn_get_auth_status() -> ConnectionStatus:
        """Report whether this installation has its ESPN league and credentials.

        `not_configured`: not supplied yet, so every other ESPN operation is
        unavailable until the owner supplies them.
        `unknown`: supplied, and never checked against ESPN since.
        """
        return ConnectionStatus(
            status="unknown" if is_configured() else "not_configured"
        )

    @server.tool()
    async def espn_get_draft_schedule() -> DraftSchedule:
        """When this league's draft runs, and whether its board is still open.

        `date` is when the draft starts and `available_date` is when the draft
        room opens. Both are null where the league has no draft: ESPN deletes
        them outright when the league is not full an hour ahead, so a lost
        schedule and a draft nobody ever scheduled arrive the same way. Neither
        is a zero, and neither is computed from the other, since the hour
        between them holds for a snake draft and not for an autopick one, which
        has no room to open. `draft_type` is which of those it is, in ESPN's
        own tokens, and `order_type` is how the pick order was set.

        `in_progress` and `drafted` are what close the board to writes. Read
        them again immediately before writing: ESPN has been seen setting
        `in_progress` ahead of the scheduled start, so elapsed time is no
        substitute for either flag.
        """
        installation = read_installation()
        return await read_draft_schedule(
            espn, season=installation.season, league_id=installation.league_id
        )

    @server.tool()
    async def espn_get_draft_board() -> tuple[int, ...]:
        """The draft list ESPN holds for this team, in the order it holds it.

        Empty where ESPN is storing no list. This is what settles a write ESPN
        never acknowledged; sending the list again is not.
        """
        installation = read_installation()
        return await read_draft_board(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            team_id=installation.team_id,
        )

    @server.tool()
    async def espn_get_draft_results() -> DraftRecord:
        """Every pick of the draft, once the draft has finished.

        ESPN fills the record when the draft ends and not before, so there is
        no partial state to read and nothing to poll for. `slot_count` is how
        many picks the draft holds rather than how many have been made, and a
        defence carries a negative `player_id` as it does everywhere else.

        `auto_draft_type_id` is what made the pick: `0` an owner, `2` an
        autopick taking a queued player, `3` an autopick from rankings, and
        `6` the commissioner picking for the team.
        """
        installation = read_installation()
        return await read_draft_record(
            espn, season=installation.season, league_id=installation.league_id
        )

    @server.tool()
    async def espn_get_players(
        player_ids: Annotated[Sequence[int], Field(min_length=1)],
        scoring_period: Annotated[int | None, Field(ge=1, le=LAST_PROJECTED_WEEK)] = (
            None
        ),
    ) -> PlayerRead:
        """What ESPN publishes for the named players, under this league's scoring.

        `player_ids` names a set, and a defence is addressed by the negative id
        it carries everywhere else. An id ESPN does not know comes back absent
        rather than as a failure, so compare what arrived against what you
        asked for. `scoring_period` is the week to project, and defaults to the
        week the league is on; ESPN publishes no weekly figure past the last
        week this accepts.

        Every figure arrives with the surface it belongs to, and the four are
        different questions that must not be answered with one another. A
        `projection` over a `week` whose `scoring_period` is the one asked for
        is ESPN's pregame forecast, applied to this league's scoring rules; it
        is the only forecast there is, and where it is absent nothing may stand
        in for it. A `projection` over a `season` is a full-season total
        carrying no injury discount. An `actual` over a `week` is a game ESPN
        has scored, identified by the NFL `game_id` it was scored in; nothing
        published says whether that game has finished, so a week now being
        played is a total still moving. The most recent of those come back,
        reaching into last season to fill the window. An `actual` over a
        `season` is the running total for the season being read, and no other
        season's arrives.

        `points` is ESPN's central estimate and nothing more: not a mean, a
        median, a floor, or a ceiling, and no spread is published beside it.
        `average` is per-game and populated on season surfaces alone.

        **`points` of null is unknown, never zero.** ESPN sends a total of zero
        for a figure it holds no data for, so the number alone cannot be
        trusted: `component_count` is how many raw stats back it, and zero of
        them is what makes the total meaningless. A played game really worth
        nothing arrives with components and a real zero, and a weekly total can
        also be genuinely negative, so a total that is merely falsy says
        nothing on its own.

        `age_seconds` is how long ago ESPN last confirmed these figures. Zero
        is a figure ESPN stands behind now, and anything above it was reused
        rather than asked for, which for a projection is not the same thing.

        `injury_status` is absent for a defence and present for everyone else.
        `lineup_locked`, `roster_locked` and `trade_locked` are what has already
        closed for this player. The remaining ids and tokens are ESPN's own,
        and nothing here translates them.
        """
        installation = read_installation()
        if scoring_period is None:
            league = await read_league(
                espn, season=installation.season, league_id=installation.league_id
            )
            scoring_period = league.current_scoring_period
        return await read_players(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            scoring_period=scoring_period,
            player_ids=player_ids,
        )

    @server.tool()
    async def espn_submit_draft_board(
        player_ids: Annotated[Sequence[int], Field(min_length=1)],
    ) -> BoardWrite:
        """Write this team's draft list, replacing whatever it held.

        The list is replaced whole rather than amended, so a shorter one
        truncates what was there. An empty one would clear the board outright
        and is refused here instead.

        It is submitted once and touches nothing but this team's own list.
        Four outcomes come back and they ask different things of you:

        `accepted`: ESPN stored the list and said so, and `board` is what it
        stored.
        `refused`: it did not land, and the list is as it was. `reason` names
        the condition, and it is the only thing that does: one status covers
        both a draft still to come and a draft already over.
        `unacknowledged`: it may have landed. Settle it by reading the board
        back, never by sending it again.
        `not_submitted`: it never reached ESPN, and it is the only outcome a
        resend is safe for. `reason` is the write mode where this installation
        permits no writes and `cooling_down` where the adapter is holding back
        from ESPN.
        """
        installation = read_installation()
        return await submit_draft_board(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            team_id=installation.team_id,
            player_ids=player_ids,
            mode=configured_write_mode(),
        )

    return server


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    build_server().run()
