"""Agent-facing stdio MCP adapter for the manager's own calculations.

Every tool here answers a question about the league this installation is bound
to, and makes the reads that question needs. What crosses to the agent is the
answer rather than the figures an answer was computed from, so a pool larger
than one tool result and a kickoff no read publishes are both reachable.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import version

from espn_fantasy import (
    INJURED_RESERVE_SLOT,
    League,
    NflSeasonSchedule,
    Player,
    TeamWeekKind,
    read_draft_record,
    read_draft_schedule,
    read_league,
    read_nfl_season_schedule,
    read_players,
    read_roster,
    read_rosters,
    slot_name,
)
from espn_fantasy.transport import EspnHttpClient
from fantasy_engine import (
    BaselineError,
    BoardCandidate,
    Deviation,
    DraftedPick,
    LineupPlayer,
    Placement,
    PlayerGame,
    Position,
    RosterPlayer,
    RosterRanking,
    SeasonProjection,
    ValueBoard,
    build_deviation_log,
    build_value_board,
    calibrate_baselines,
    convert_preseason_projections,
    rank_rosters,
    refuse_unsupported_board_lineup,
    validate_lineup_change,
)
from fantasy_state import (
    Installation,
    open_espn_cache,
    read_credentials,
    read_installation,
)
from fantasy_telemetry import configure, log_file
from mcp.server.mcpserver import MCPServer

SERVICE = "fantasy-tools-mcp"

BOARD_POSITIONS = {
    1: Position.QB,
    2: Position.RB,
    3: Position.WR,
    4: Position.TE,
    5: Position.K,
    16: Position.DST,
}
"""ESPN's `defaultPositionId`, which is a different space from the lineup slot
ids beside it. A position outside this is one the board does not rank."""

QUARTERBACK_SLOT = 0
SUPERFLEX_SLOT = 7
RECEPTION_STAT = 53


@dataclass(frozen=True)
class DraftBoardBuild:
    player_ids: tuple[int, ...]
    """The board, in the order it would be written."""

    baselines: Mapping[str, float]
    draft_depth: int
    rank_type: str
    pool_size: int
    ranked: int
    unranked_by_espn: int


@dataclass(frozen=True)
class SlotPlacement:
    slot: str
    player_id: int


@dataclass(frozen=True)
class LineupProblemRow:
    fault: str
    player_id: int | None
    slot: str | None


@dataclass(frozen=True)
class MoveRow:
    player_id: int
    from_slot: str | None
    to_slot: str | None


@dataclass(frozen=True)
class DeadlineRow:
    at: datetime | None
    players: tuple[int, ...]
    locked: tuple[int, ...]
    unscheduled: tuple[int, ...]


@dataclass(frozen=True)
class LineupCheck:
    legal: bool
    problems: tuple[LineupProblemRow, ...]
    moves: tuple[MoveRow, ...]
    deadline: DeadlineRow
    vacant: tuple[str, ...]


def open_connection() -> EspnHttpClient:
    return EspnHttpClient(credentials=read_credentials, cache=open_espn_cache())


def _rank_type(league: League) -> str:
    """A league scoring receptions is ordered by ESPN's PPR ranking, and the
    two orderings disagree most exactly where the board is decided."""
    scores_receptions = any(
        rule.stat_id == RECEPTION_STAT and rule.points for rule in league.scoring_rules
    )
    return "PPR" if scores_receptions else "STANDARD"


def _refuse_unsupported(league: League) -> None:
    slots = league.roster.lineup_slot_counts
    refuse_unsupported_board_lineup(
        quarterback_slots=slots.get(QUARTERBACK_SLOT, 0),
        superflex_slots=slots.get(SUPERFLEX_SLOT, 0),
    )


def _game_for(
    schedule: NflSeasonSchedule, player: Player, *, scoring_period: int
) -> PlayerGame | None:
    """The game this player's lock is read from, or nothing on a bye.

    A week the schedule has not published is not a bye: it carries no kickoff,
    which reads as movable now at an hour nobody can state yet.
    """
    week = schedule.team_week(player.pro_team_id, scoring_period)
    if week.kind is TeamWeekKind.BYE:
        return None
    return PlayerGame(
        kickoff=None if week.game is None else week.game.kickoff,
        reported_locked=player.lineup_locked,
    )


def _scored_players(players: Sequence[Player], *, season: int) -> list[RosterPlayer]:
    """Both currencies a roster is scored in, for the players a team holds.

    A player ESPN publishes no season projection for scores nothing rather
    than being dropped, since he still occupies a roster place.
    """
    projections = []
    raw: dict[int, float] = {}
    for player in players:
        position = BOARD_POSITIONS.get(player.default_position_id)
        line = player.season_projection(season=season)
        if position is None or line is None or line.points is None:
            continue
        raw[player.player_id] = line.points
        projections.append(
            SeasonProjection(
                player_id=player.player_id, position=position, raw_points=line.points
            )
        )
    adjusted = {
        expected.projection.player_id: expected.expected_points
        for expected in convert_preseason_projections(projections)
    }
    return [
        RosterPlayer(
            player_id=player.player_id,
            eligible_slots=frozenset(player.eligible_slots),
            adjusted_points=adjusted.get(player.player_id, 0.0),
            raw_points=raw.get(player.player_id, 0.0),
        )
        for player in players
    ]


def build_server(
    connect: Callable[[], EspnHttpClient] = open_connection,
) -> MCPServer:
    server = MCPServer(name="fantasy-tools", version=version("fantasy-tools-mcp"))
    espn = connect()

    async def league_of(installation: Installation) -> League:
        return await read_league(
            espn, season=installation.season, league_id=installation.league_id
        )

    async def pool_of(installation: Installation, league: League) -> tuple[Player, ...]:
        read = await read_players(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            scoring_period=league.current_scoring_period or 1,
            limit=None,
        )
        return read.players

    def board_of(league: League, pool: Sequence[Player], rounds: int) -> ValueBoard:
        candidates = []
        for player in pool:
            position = BOARD_POSITIONS.get(player.default_position_id)
            projection = player.season_projection(season=league.season)
            if position is None or projection is None or projection.points is None:
                continue
            candidates.append(
                BoardCandidate(
                    player_id=player.player_id,
                    position=position,
                    expected_points=projection.points,
                    draft_rank=player.draft_ranks.get(_rank_type(league)),
                )
            )
        return build_value_board(candidates, teams=league.size, rounds=rounds)

    async def league_board(
        installation: Installation,
    ) -> tuple[League, ValueBoard, tuple[Player, ...]]:
        """The board this league's whole pool prices, and what it was built from.

        The recap tools measure the picks against the board the draft was run
        with, which is derived rather than stored, so each rebuilds it here
        instead of carrying it through the agent between two calls.
        """
        league = await league_of(installation)
        _refuse_unsupported(league)
        schedule = await read_draft_schedule(
            espn, season=installation.season, league_id=installation.league_id
        )
        if schedule.slot_count is None:
            raise ValueError(
                "the draft carries no slot count, so the depth every baseline "
                "is priced against is unknown; ESPN reports none for a draft "
                "it is not holding to a schedule"
            )
        pool = await pool_of(installation, league)
        rounds = schedule.slot_count // league.size
        return league, board_of(league, pool, rounds), pool

    async def picks_of(installation: Installation) -> tuple[DraftedPick, ...]:
        record = await read_draft_record(
            espn, season=installation.season, league_id=installation.league_id
        )
        return tuple(
            DraftedPick(
                overall_pick_number=pick.overall_pick_number,
                team_id=pick.team_id,
                player_id=pick.player_id,
            )
            for pick in record.picks
        )

    @server.tool()
    async def fantasy_build_draft_board() -> DraftBoardBuild:
        """Order every projected player by what he is worth above replacement.

        The pool, the projections and the arithmetic stay here: what comes back
        is the board itself, as the ordered ids `espn_submit_draft_board`
        writes. Nothing is sampled and nothing is paged, so the replacement
        each position is priced against is the best player the whole pool
        expects the draft to leave, rather than the best one a slice happened
        to carry.

        `draft_depth` is the picks the draft is assumed to run, read from the
        league's own size and slot count. `rank_type` is the market ordering
        used, chosen from whether this league scores receptions. A lineup that
        can start a second quarterback is refused rather than ranked badly.

        `ranked` against `pool_size` says how much of the pool became
        candidates. A player ESPN publishes no season projection for has no
        expected value and is not one, so a gap between them is ordinary rather
        than a short read.
        """
        installation = read_installation()
        league, board, pool = await league_board(installation)
        return DraftBoardBuild(
            player_ids=tuple(entry.candidate.player_id for entry in board.entries),
            baselines={
                position.value: points for position, points in board.baselines.items()
            },
            draft_depth=board.draft_depth,
            rank_type=_rank_type(league),
            pool_size=len(pool),
            ranked=len(board.entries),
            unranked_by_espn=sum(
                entry.candidate.draft_rank is None for entry in board.entries
            ),
        )

    @server.tool()
    async def fantasy_calibrate_baselines() -> tuple[BaselineError, ...]:
        """Price each position's replacement again from the players the room left.

        The board priced each position against the best player it expected the
        draft to leave, so the set the room actually left measures that
        assumption directly. Both the board and the completed picks are read
        here.

        `error` is what the board's replacement level sat below the real one by,
        so a positive number is a position the room left better players at than
        expected, and every value the board carried there was that much too
        high. It is nothing, along with `actual`, at a position the room took
        every candidate at: no player is left to read a replacement level off,
        so the position is unmeasured rather than wrong by zero.

        The two counts are the assumption's misses in each direction, whatever
        they did to the level.

        A draft with no completed picks is refused rather than priced against
        the whole pool.
        """
        installation = read_installation()
        _, board, _ = await league_board(installation)
        return calibrate_baselines(board, await picks_of(installation))

    @server.tool()
    async def fantasy_build_deviation_log(
        team_id: int | None = None,
    ) -> tuple[Deviation, ...]:
        """Every pick of one team's that the board would not have made.

        Yours where no `team_id` is given, and any other team by the `team_id`
        on its standings row.

        Availability is read from the whole room rather than from this team's
        picks alone, since what the board would have taken at a pick depends on
        every pick before it.

        `taken` and `value_forgone` are nothing where the player was never on
        the board at all, which is an absence of value rather than a low one.

        A team that took none of the draft's picks is refused rather than
        answered with an empty log.
        """
        installation = read_installation()
        _, board, _ = await league_board(installation)
        wanted = installation.team_id if team_id is None else team_id
        return build_deviation_log(board, await picks_of(installation), team_id=wanted)

    @server.tool()
    async def fantasy_rank_rosters() -> RosterRanking:
        """Rank every team in the league by its best starting lineup.

        Only starters score, so a roster is worth its lineup rather than its
        players and a third elite runner who fills no third slot is worth what
        the bench is worth. Replacement level cancels between whole teams and
        stays out. The league's own starting slots are read here, so the bench
        and injured reserve are already out of them.

        `adjusted` ranks on each projection discounted by its position's
        measured availability rate, and `raw` on ESPN's projections as
        published. Both come back because the first shares its inputs with the
        decisions being ranked and the second does not, and `disagreements` is
        where the two place a team differently.

        A player ESPN publishes no season projection for scores nothing rather
        than being left out, since he still occupies a place on the roster.
        """
        installation = read_installation()
        league = await league_of(installation)
        rosters = await read_rosters(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            scoring_period=league.current_scoring_period,
        )
        held = {
            entry.player.player_id for roster in rosters for entry in roster.entries
        }
        pool = await read_players(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            scoring_period=league.current_scoring_period or 1,
            player_ids=sorted(held),
        )
        by_id = {player.player_id: player for player in pool.players}
        return rank_rosters(
            {
                roster.team_id: _scored_players(
                    [
                        by_id[entry.player.player_id]
                        for entry in roster.entries
                        if entry.player.player_id in by_id
                    ],
                    season=installation.season,
                )
                for roster in rosters
            },
            starting_slots=league.roster.starting_slot_counts,
        )

    @server.tool()
    async def fantasy_validate_lineup_change(
        placements: Sequence[SlotPlacement],
    ) -> LineupCheck:
        """Whether your roster can be set to `placements` from where it stands.

        `placements` is the whole proposed lineup, every started player with
        the slot he is to start in, named as `espn_get_league_settings` and
        `espn_get_roster` name it. A rostered player it leaves out is benched,
        so a lineup passed in part benches everyone it omits.

        Your roster, this league's starting slots, each player's eligibility,
        and the kickoff his lock is read from are all read here, against the
        scoring period in progress. A player on injured reserve is activated by
        a roster move rather than placed by a lineup change and is left out.

        `legal` is false where any problem is named: a player not on the
        roster, one placed twice, a slot that seats nobody, more players in a
        slot than it seats, a player moved into a slot ESPN does not list him
        for, or a locked player moved. A player kept in the starting slot he
        holds is not moved, so neither his eligibility for it nor his lock is
        checked.

        `moves` is what the proposal changes, and `deadline` is when those
        moves have to be made by: the earliest lock still ahead among the
        players moved, with the ones already locked named beside it. While any
        moved player's kickoff is unpublished the instant is an upper bound and
        he is named under `unscheduled`. A proposal that moves nobody has no
        moves and no deadline.

        `vacant` names each seat the proposal leaves empty. The platform
        accepts that, so it is a fact about the lineup rather than a problem.

        A lineup naming a slot this league does not field is refused rather
        than answered.
        """
        installation = read_installation()
        league = await league_of(installation)
        roster = await read_roster(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            team_id=installation.team_id,
            scoring_period=league.current_scoring_period,
        )
        schedule = await read_nfl_season_schedule(espn, season=installation.season)
        names = league.roster.lineup_slot_names
        ids = {
            slot_name(names, slot): slot for slot in league.roster.lineup_slot_counts
        }
        starting = league.roster.starting_slot_counts

        def slot_id(named: str) -> int:
            if named not in ids:
                raise ValueError(
                    f"this league fields no slot named {named!r}; it starts "
                    + ", ".join(sorted(slot_name(names, s) for s in starting))
                )
            return ids[named]

        period = league.current_scoring_period
        players = [
            LineupPlayer(
                player_id=entry.player.player_id,
                eligible_slots=frozenset(entry.player.eligible_slots),
                slot=entry.lineup_slot_id,
                game=_game_for(schedule, entry.player, scoring_period=period),
            )
            for entry in roster.entries
            if entry.lineup_slot_id != INJURED_RESERVE_SLOT
        ]
        checked = validate_lineup_change(
            players,
            [
                Placement(slot=slot_id(placement.slot), player_id=placement.player_id)
                for placement in placements
            ],
            starting_slots=starting,
            now=datetime.now(UTC),
        )

        def named(slot: int | None) -> str | None:
            return None if slot is None else slot_name(names, slot)

        return LineupCheck(
            legal=checked.legal,
            problems=tuple(
                LineupProblemRow(
                    fault=problem.fault.value,
                    player_id=problem.player_id,
                    slot=named(problem.slot),
                )
                for problem in checked.problems
            ),
            moves=tuple(
                MoveRow(
                    player_id=move.player_id,
                    from_slot=named(move.from_slot),
                    to_slot=named(move.to_slot),
                )
                for move in checked.moves
            ),
            deadline=DeadlineRow(
                at=checked.deadline.at,
                players=checked.deadline.players,
                locked=checked.deadline.locked,
                unscheduled=checked.deadline.unscheduled,
            ),
            vacant=tuple(slot_name(names, slot) for slot in checked.vacant),
        )

    return server


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    build_server().run()
