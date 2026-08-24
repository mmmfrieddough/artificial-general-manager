"""Agent-facing stdio MCP adapter for ESPN Fantasy."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from importlib.metadata import version
from typing import Annotated, Literal

from espn_fantasy import (
    DraftRecord,
    DraftSchedule,
    read_draft_board,
    read_draft_record,
    read_draft_schedule,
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
