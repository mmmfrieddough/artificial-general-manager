"""Agent-facing stdio MCP adapter for deterministic fantasy calculations."""

from collections.abc import Mapping, Sequence
from importlib.metadata import version

from fantasy_engine import (
    BaselineError,
    BoardCandidate,
    Deviation,
    DraftedPick,
    RosterPlayer,
    RosterRanking,
    ValueBoard,
    build_deviation_log,
    build_value_board,
    calibrate_baselines,
    rank_rosters,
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

    @server.tool()
    def fantasy_calibrate_baselines(
        board: ValueBoard, picks: Sequence[DraftedPick]
    ) -> tuple[BaselineError, ...]:
        """Price each position's replacement again from the players the room left.

        The board assumed the draft would run in ESPN's rank order and take the
        first `teams * rounds` players, and priced each position against the
        best player it expected that to leave. The set the room actually left
        measures the assumption directly, and this is the only thing in the
        pipeline the draft itself can falsify.

        `error` is what the board's replacement level sat below the real one by,
        so a positive number is a position the room left better players at than
        expected, and every value the board carried there was that much too
        high. It is nothing, along with `actual`, at a position the room took
        every candidate at: there is no player left to read a replacement level
        off, so the position is unmeasured rather than wrong by zero.

        The two counts are the assumption's misses in each direction, whatever
        they did to the level.

        A record with no picks in it is refused rather than priced against the
        whole pool.
        """
        return calibrate_baselines(board, picks)

    @server.tool()
    def fantasy_build_deviation_log(
        board: ValueBoard, picks: Sequence[DraftedPick], team_id: int
    ) -> tuple[Deviation, ...]:
        """Every pick of one team's that the board would not have made.

        `best_available` is what the board would have taken at that moment,
        which depends on every pick before it rather than on this team's, so
        pass the whole room's record and name the team within it.

        `taken` and `value_forgone` are nothing where the player was never on
        the board at all, which is an absence of value rather than a low one.

        This is a preseason input for next year rather than an account of
        mistakes, and it carries no judgment: every pick counts however it
        reached the board, since a team that stages a list and lets the clock
        run drafted from it as much as one that picked by hand.

        A team that took none of these picks is refused rather than answered
        with an empty log.
        """
        return build_deviation_log(board, picks, team_id=team_id)

    @server.tool()
    def fantasy_rank_rosters(
        rosters: Mapping[int, Sequence[RosterPlayer]],
        starting_slots: Mapping[int, int],
    ) -> RosterRanking:
        """Rank every team by its best starting lineup, in both currencies.

        `rosters` is keyed by team id and `starting_slots` maps the league's own
        lineup slot ids to how many of each the lineup starts. Only starters
        score, so a roster is worth its lineup rather than its players and a
        third elite runner who fills no third slot is worth what the bench is
        worth. Replacement level cancels between whole teams and stays out.

        Both rankings come back: `adjusted` on the availability-adjusted points
        the board was built from, `raw` on ESPN's projections with no adjustment
        at all. The first shares its inputs with the decisions being ranked and
        the second does not, which is why both are computed. Where they
        disagree, `disagreements` is the finding rather than something to
        settle.

        Report the gaps rather than the places alone. Teams separated by less
        than the error in a projection are not distinguishable.
        """
        return rank_rosters(rosters, starting_slots=starting_slots)

    return server


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    build_server().run()
