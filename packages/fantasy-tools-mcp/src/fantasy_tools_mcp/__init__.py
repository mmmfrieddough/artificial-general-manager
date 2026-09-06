"""Agent-facing stdio MCP adapter for deterministic fantasy calculations."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from importlib.metadata import version
from typing import Annotated

from fantasy_engine import (
    BaselineError,
    BoardCandidate,
    Deviation,
    DraftedPick,
    LegalLineups,
    LineupPlayer,
    LineupValidation,
    Placement,
    RosterPlayer,
    RosterRanking,
    ValueBoard,
    build_deviation_log,
    build_value_board,
    calibrate_baselines,
    enumerate_legal_lineups,
    rank_rosters,
    refuse_unsupported_board_lineup,
    validate_lineup_change,
)
from fantasy_telemetry import configure, log_file
from mcp.server.mcpserver import MCPServer
from pydantic import AwareDatetime, Field

SERVICE = "fantasy-tools-mcp"

LINEUP_PAGE = 10
LINEUP_PAGE_CEILING = 50
"""A roster admits thousands of legal lineups, and each listed one is a dozen
placements. The total comes back whatever the page holds."""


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

        `quarterback_slots` and `superflex_slots` are the lineup's counts of
        the `QB` and `OP` slots, which are the only two a quarterback may
        start in. A lineup that can start two quarterbacks is refused rather
        than ranked badly: the market ordering this reads is published for
        one-quarterback lineups, and nothing about the board that came out
        would look wrong.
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

        The board priced each position against the best player it expected the
        draft to leave, so the set the room actually left measures that
        assumption directly.

        `error` is what the board's replacement level sat below the real one by,
        so a positive number is a position the room left better players at than
        expected, and every value the board carried there was that much too
        high. It is nothing, along with `actual`, at a position the room took
        every candidate at: no player is left to read a replacement level off,
        so the position is unmeasured rather than wrong by zero.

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

        `rosters` is keyed by team id, and `starting_slots` maps the league's
        own lineup slot ids to how many of each the lineup starts. Only starters
        score, so a roster is worth its lineup rather than its players and a
        third elite runner who fills no third slot is worth what the bench is
        worth. Replacement level cancels between whole teams and stays out.

        `adjusted` ranks on the availability-adjusted points the board was built
        from and `raw` on ESPN's projections with no adjustment at all. Both
        come back because the first shares its inputs with the decisions being
        ranked and the second does not, and `disagreements` is where the two
        place a team differently.

        A slot the league does not field carries a zero rather than being left
        out, and passing those through is fine. No rosters at all, or a lineup
        that starts nobody, is refused rather than ranked on the bench alone.
        """
        return rank_rosters(rosters, starting_slots=starting_slots)

    @server.tool()
    def fantasy_enumerate_legal_lineups(
        players: Sequence[LineupPlayer],
        starting_slots: Mapping[int, int],
        now: AwareDatetime | None = None,
        limit: Annotated[int, Field(ge=1, le=LINEUP_PAGE_CEILING)] = LINEUP_PAGE,
    ) -> LegalLineups:
        """The lineups this roster can be set to from where it stands.

        `players` is everyone a lineup change may place: the starters and the
        bench, each with ESPN's own `eligible_slots`, the `slot` he holds now,
        and `game`. A player held on injured reserve is activated by a roster
        move rather than placed by a lineup change, so leave him out.

        `game` is what his lock is read from: his team's scheduled kickoff in
        the period and the platform's lineup lock flag for him. Pass null
        where his team does not play, a bye being the ordinary reason. A game
        whose start time is unpublished is not that case: pass it with
        `kickoff` null, and he reads as movable now, the lock being real and
        its hour unknown. Either a passed kickoff or the flag locks him.

        `now` is the instant the kickoffs are read against, carrying a
        timezone, and is this moment when left out. Pass it to read the same
        roster at another hour.

        `starting_slots` maps the league's own slot ids to how many of each the
        lineup starts, with `Bench` and `IR` left out. A slot carrying a zero
        is fine to pass through.

        A locked player stays where he is: started in his slot in every lineup,
        or in none. Each lineup fills as many seats as the roster can, and
        `total` is how many do, whatever `limit` let through; the listed ones
        come in an order that means nothing. A lineup leaving a fillable seat
        empty is legal too, since ESPN accepts it, and is neither counted nor
        listed.

        A roster with nobody on it, a player on it twice, a lineup with no
        starting slot, or more locked players in a slot than it seats is
        refused rather than answered.
        """
        return enumerate_legal_lineups(
            players,
            starting_slots=starting_slots,
            now=now or datetime.now(UTC),
            limit=limit,
        )

    @server.tool()
    def fantasy_validate_lineup_change(
        players: Sequence[LineupPlayer],
        placements: Sequence[Placement],
        starting_slots: Mapping[int, int],
        now: AwareDatetime | None = None,
    ) -> LineupValidation:
        """Whether this roster can be set to `placements` from where it stands.

        `players`, `starting_slots` and `now` are what
        `fantasy_enumerate_legal_lineups` takes. `placements` is the whole
        proposed lineup, every started player with his slot; a rostered player
        it leaves out is benched, so a lineup passed in part benches everyone
        it omits.

        `legal` is false where any problem is named: a player not on the
        roster, one placed twice, a slot that seats nobody, more players in a
        slot than it seats, a player moved into a slot ESPN does not list him
        for, or a locked player moved. A player kept in the starting slot he
        holds is not moved, so neither his eligibility for it nor his lock is
        checked.

        `moves` is what the proposal changes, and `deadline` is when those
        moves have to be made by: the earliest lock still ahead among the
        players moved, with the ones already locked named beside it. While
        any moved player's kickoff is unpublished the instant is an upper
        bound and he is named under `unscheduled`. A proposal that moves
        nobody has no moves and no deadline.

        `vacant` names each seat the proposal leaves empty. The platform
        accepts that, so it is a fact about the lineup rather than a problem.

        A roster with nobody on it, a player on it twice, or a lineup with no
        starting slot is refused rather than answered.
        """
        return validate_lineup_change(
            players,
            placements,
            starting_slots=starting_slots,
            now=now or datetime.now(UTC),
        )

    return server


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    build_server().run()
