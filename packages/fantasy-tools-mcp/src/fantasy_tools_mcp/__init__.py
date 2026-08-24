"""Agent-facing stdio MCP adapter for deterministic fantasy calculations."""

from collections.abc import Sequence
from importlib.metadata import version

from fantasy_engine import (
    BoardCandidate,
    ValueBoard,
    build_value_board,
    refuse_unsupported_board_lineup,
)
from fantasy_telemetry import configure, log_file
from mcp.server.mcpserver import MCPServer

SERVICE = "fantasy-tools-mcp"


def build_server() -> MCPServer:
    server = MCPServer(name="fantasy-tools", version=version("fantasy-tools-mcp"))

    @server.tool()
    def fantasy_build_draft_board(
        candidates: Sequence[BoardCandidate],
        teams: int,
        rounds: int,
        quarterback_slots: int,
        superflex_slots: int,
    ) -> ValueBoard:
        """Order the pool by what each player is worth above replacement.

        Every candidate carries its expected points for the season and ESPN's
        draft rank, which is read as the market's ordering of who goes when and
        never as a forecast: a player it publishes no rank for is one the
        market expects to go undrafted. The draft is assumed to run
        `teams * rounds` picks in that order, and replacement at a position is
        the best player it leaves. `rank` counts from one across the whole
        pool, so a position's slice does not renumber.

        The board carries value alone. Roster need belongs to the owner in the
        room, and encoding it here would count it twice.

        `quarterback_slots` and `superflex_slots` are the lineup's, and a
        lineup that can start two quarterbacks is refused rather than ranked
        badly: the market ordering this reads is published for one-quarterback
        lineups, and nothing about the board that came out would look wrong.
        """
        refuse_unsupported_board_lineup(
            quarterback_slots=quarterback_slots, superflex_slots=superflex_slots
        )
        return build_value_board(candidates, teams=teams, rounds=rounds)

    return server


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    build_server().run()
