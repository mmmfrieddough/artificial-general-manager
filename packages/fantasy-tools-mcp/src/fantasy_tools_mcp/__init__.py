"""Agent-facing stdio MCP adapter for the manager's own calculations.

Every tool here answers a question about the league this installation is bound
to, and makes the reads that question needs. What crosses to the agent is the
answer rather than the figures an answer was computed from, so a pool larger
than one tool result and a kickoff no read publishes are both reachable.
"""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.metadata import version

from espn_fantasy import (
    BENCH_SLOT,
    INJURED_RESERVE_SLOT,
    League,
    NflSeasonSchedule,
    Player,
    Roster,
    StatLine,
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
    FORMULA_VERSION,
    NEAR_MISS,
    SURPLUS_FLOOR,
    AvailablePlayer,
    BaselineError,
    BindingDeadline,
    BoardCandidate,
    CoveragePlayer,
    Deviation,
    DraftedPick,
    Holding,
    LineupCandidate,
    Move,
    OptimalLineup,
    Placement,
    PlayerGame,
    PoolRanking,
    Position,
    PositionCoverage,
    PositionMarket,
    RosterChange,
    RosterPlayer,
    RosterRanking,
    Scenario,
    SeasonProjection,
    TransactionCheck,
    TransactionPlayer,
    ValueBoard,
    build_deviation_log,
    build_value_board,
    calibrate_baselines,
    compare_lineup_scenarios,
    convert_preseason_projections,
    optimize_current_lineup,
    rank_available_players,
    rank_rosters,
    refuse_unsupported_board_lineup,
    required_starts,
    select_survey_rows,
    simulate_roster_change,
    team_coverage,
    validate_lineup_change,
    validate_transaction,
)
from fantasy_state import (
    EspnPlayerStatus,
    Installation,
    espn_availability,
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
    player_id: int | None
    """Nothing where the seat is to be left empty. `espn_set_lineup` requires
    every seat to be named, so a lineup built for it reads here unchanged."""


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


@dataclass(frozen=True)
class LineupOptimum:
    placements: tuple[SlotPlacement, ...]
    changes: tuple[MoveRow, ...]
    total_points: float | None
    recommended_points: float | None
    current_points: float | None
    gain: float | None
    locked_points: float | None
    vacant: tuple[str, ...]
    unprojected: tuple[int, ...]
    deadline: DeadlineRow


@dataclass(frozen=True)
class LineupScenario:
    name: str
    without: tuple[int, ...] = ()
    require: tuple[int, ...] = ()


@dataclass(frozen=True)
class ScenarioCost:
    name: str
    lineup: LineupOptimum | None
    cost: float | None


@dataclass(frozen=True)
class ScenarioReport:
    baseline: LineupOptimum
    scenarios: tuple[ScenarioCost, ...]


@dataclass(frozen=True)
class TransactionProblemRow:
    fault: str
    player_id: int | None


@dataclass(frozen=True)
class TransactionCheckRow:
    legal: bool
    problems: tuple[TransactionProblemRow, ...]
    open_spots: int
    open_spots_after: int
    deadline: DeadlineRow


@dataclass(frozen=True)
class ProposedChange:
    name: str
    add: tuple[int, ...] = ()
    drop: tuple[int, ...] = ()


@dataclass(frozen=True)
class ChangeOutcomeRow:
    name: str
    check: TransactionCheckRow
    lineup: LineupOptimum | None
    gain: float | None


@dataclass(frozen=True)
class RosterChangeReport:
    current: LineupOptimum
    changes: tuple[ChangeOutcomeRow, ...]


@dataclass(frozen=True)
class MarketRow:
    position: str
    replacement_baseline: float
    outlier_gap: float | None
    pool_size: int


@dataclass(frozen=True)
class RankedAvailable:
    player_id: int
    position: str
    projection: float
    value_over_replacement: float


@dataclass(frozen=True)
class AvailableRanking:
    entries: tuple[RankedAvailable, ...]
    markets: tuple[MarketRow, ...]
    pool_size: int
    returned: int
    scoring_period: int
    formula_version: str


@dataclass(frozen=True)
class CoverageRow:
    team_id: int
    position: str
    scoring_period: int
    startable: int
    required: int
    coverage: int
    players: tuple[int, ...]


@dataclass(frozen=True)
class CoverageHorizon:
    rows: tuple[CoverageRow, ...]
    weeks: tuple[int, ...]
    required: Mapping[str, int]
    formula_version: str


@dataclass(frozen=True)
class MarketSurvey:
    markets: tuple[MarketRow, ...]
    rows: tuple[CoverageRow, ...]
    weeks: tuple[int, ...]
    required: Mapping[str, int]
    pool_size: int
    grid_size: int
    omitted: int
    truncated: int
    near_miss: int
    surplus_floor: int
    formula_version: str


@dataclass(frozen=True)
class LineupReads:
    """The league facts a lineup decision is taken against."""

    slot_names: Mapping[int, str]
    slot_ids: Mapping[str, int]
    """Every slot this league carries, by the name it carries it under."""

    starting: Mapping[int, int]
    players: tuple[LineupCandidate, ...]

    def slot_id(self, named: str) -> int:
        if named not in self.slot_ids:
            raise ValueError(
                f"this league fields no slot named {named!r}; it starts "
                + ", ".join(
                    sorted(slot_name(self.slot_names, slot) for slot in self.starting)
                )
            )
        return self.slot_ids[named]

    def named(self, slot: int) -> str:
        return slot_name(self.slot_names, slot)

    def named_or_none(self, slot: int | None) -> str | None:
        """A move leaves or enters the started slots without naming one."""
        return None if slot is None else self.named(slot)


@dataclass(frozen=True)
class TransactionReads:
    """The league facts a transaction is taken against."""

    lineup: LineupReads
    capacity: int
    """Places the roster carries. Injured reserve is out of this and out of
    `lineup.players`, which is counted against it."""

    named: tuple[TransactionPlayer, ...]
    additions: tuple[LineupCandidate, ...]
    """The named players this team does not hold, as a lineup could place
    them."""


def _move_rows(reads: LineupReads, moves: Sequence[Move]) -> tuple[MoveRow, ...]:
    return tuple(
        MoveRow(
            player_id=move.player_id,
            from_slot=reads.named_or_none(move.from_slot),
            to_slot=reads.named_or_none(move.to_slot),
        )
        for move in moves
    )


def _deadline_row(deadline: BindingDeadline) -> DeadlineRow:
    return DeadlineRow(
        at=deadline.at,
        players=deadline.players,
        locked=deadline.locked,
        unscheduled=deadline.unscheduled,
    )


def _optimum_row(reads: LineupReads, lineup: OptimalLineup) -> LineupOptimum:
    return LineupOptimum(
        placements=tuple(
            SlotPlacement(
                slot=reads.named(placement.slot), player_id=placement.player_id
            )
            for placement in lineup.placements
        ),
        changes=_move_rows(reads, lineup.changes),
        total_points=lineup.total_points,
        recommended_points=lineup.recommended_points,
        current_points=lineup.current_points,
        gain=lineup.gain,
        locked_points=lineup.locked_points,
        vacant=tuple(reads.named(slot) for slot in lineup.vacant),
        unprojected=lineup.unprojected,
        deadline=_deadline_row(lineup.deadline),
    )


def _projected_points(line: StatLine | None) -> float | None:
    return None if line is None else line.points


def _check_row(check: TransactionCheck) -> TransactionCheckRow:
    return TransactionCheckRow(
        legal=check.legal,
        problems=tuple(
            TransactionProblemRow(
                fault=problem.fault.value, player_id=problem.player_id
            )
            for problem in check.problems
        ),
        open_spots=check.open_spots,
        open_spots_after=check.open_spots_after,
        deadline=_deadline_row(check.deadline),
    )


EXCLUDING = frozenset(
    {
        EspnPlayerStatus.OUT,
        EspnPlayerStatus.INJURY_RESERVE,
        EspnPlayerStatus.SUSPENSION,
    }
)
"""Designations that hold a player out of a game. A forecast is not one:
questionable and doubtful say a club has not decided."""

STANDING = frozenset({EspnPlayerStatus.INJURY_RESERVE, EspnPlayerStatus.SUSPENSION})
"""Of those, the ones describing where a player stands rather than one game, so
they reach every week a horizon covers. `OUT` names the game in front of him
and reaches the period in play alone."""

DEFAULT_HORIZON_WEEKS = 4
MAX_HORIZON_WEEKS = 8
DEFAULT_RANKING_LIMIT = 5
"""Players per position rather than in total: the answer covers every position
so that narrowing it is the caller's choice rather than a cut's side effect."""


def _market_rows(markets: Sequence[PositionMarket]) -> tuple[MarketRow, ...]:
    return tuple(
        MarketRow(
            position=market.position.value,
            replacement_baseline=market.replacement_baseline,
            outlier_gap=market.outlier_gap,
            pool_size=market.pool_size,
        )
        for market in markets
    )


def _coverage_rows(grid: Sequence[PositionCoverage]) -> tuple[CoverageRow, ...]:
    return tuple(
        CoverageRow(
            team_id=cell.team_id,
            position=cell.position.value,
            scoring_period=cell.scoring_period,
            startable=cell.startable,
            required=cell.required,
            coverage=cell.coverage,
            players=cell.players,
        )
        for cell in grid
    )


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
    schedule: NflSeasonSchedule,
    player: Player,
    *,
    scoring_period: int,
    locked: bool,
) -> PlayerGame | None:
    """The game this player's lock is read from, or nothing on a bye.

    A week the schedule has not published is not a bye: it carries no kickoff,
    which reads as movable now at an hour nobody can state yet. `locked` is the
    platform's own flag for the action being taken, which ESPN reports
    separately for a lineup change and for a roster move.

    A player ESPN lists under no NFL club has no kickoff either.
    """
    week = schedule.team_week(player.pro_team_id, scoring_period)
    if week.kind in (TeamWeekKind.BYE, TeamWeekKind.NO_CLUB):
        return None
    return PlayerGame(
        kickoff=None if week.game is None else week.game.kickoff,
        reported_locked=locked,
    )


def _horizon_games(
    schedule: NflSeasonSchedule,
    player: Player,
    *,
    periods: Sequence[int],
    current_period: int,
) -> dict[int, PlayerGame | None]:
    """The game each period of the horizon is read from.

    A period the schedule has not published is left out rather than answered,
    since an unpublished week is not a week off. The platform's lock flag is
    about the period in play, so nothing ahead of it carries one.
    """
    games: dict[int, PlayerGame | None] = {}
    for period in periods:
        week = schedule.team_week(player.pro_team_id, period)
        if week.kind is TeamWeekKind.UNKNOWN:
            continue
        if week.kind in (TeamWeekKind.BYE, TeamWeekKind.NO_CLUB):
            games[period] = None
            continue
        games[period] = PlayerGame(
            kickoff=None if week.game is None else week.game.kickoff,
            reported_locked=player.lineup_locked and period == current_period,
        )
    return games


def _period(league: League) -> int:
    """The week to answer about. ESPN reports nothing as the current period
    before a season opens, which is not week nothing."""
    return league.current_scoring_period or 1


def _designation(player: Player, *, now: datetime) -> EspnPlayerStatus:
    """ESPN's own designation, decoded where the tokens are owned."""
    return espn_availability(player, observed_at=now).status


def _ruled_out(
    player: Player, *, periods: Sequence[int], current_period: int, now: datetime
) -> frozenset[int]:
    """The periods ESPN's designation holds this player out of."""
    status = _designation(player, now=now)
    if status in STANDING:
        return frozenset(periods)
    if status in EXCLUDING:
        return frozenset({current_period})
    return frozenset()


def _coverage_players(
    roster: Roster,
    schedule: NflSeasonSchedule,
    *,
    periods: Sequence[int],
    current_period: int,
    now: datetime,
) -> tuple[CoveragePlayer, ...]:
    """One team's roster as the weeks ahead find it.

    Injured reserve is out, since a player there occupies no roster place and
    starts nowhere, and so is a player at a position the league does not field.
    """
    counted = []
    for entry in roster.entries:
        position = BOARD_POSITIONS.get(entry.player.default_position_id)
        if position is None or entry.lineup_slot_id == INJURED_RESERVE_SLOT:
            continue
        counted.append(
            CoveragePlayer(
                player_id=entry.player.player_id,
                position=position,
                eligible_slots=frozenset(entry.player.eligible_slots),
                slot=entry.lineup_slot_id,
                games=_horizon_games(
                    schedule,
                    entry.player,
                    periods=periods,
                    current_period=current_period,
                ),
                ruled_out=_ruled_out(
                    entry.player,
                    periods=periods,
                    current_period=current_period,
                    now=now,
                ),
            )
        )
    return tuple(counted)


def _available_pool(
    pool: Sequence[Player],
    *,
    season: int,
    scoring_period: int,
    now: datetime,
) -> tuple[AvailablePlayer, ...]:
    """Everyone nobody holds and ESPN has not ruled out, priced on the week in
    play.

    Where a player sits comes from `on_team_id` rather than the availability
    token beside it, which the league-scoped bodies carry as `ONTEAM` for a
    free agent too. A player ESPN publishes no projection for prices nothing.

    A designation that rules him out of the week keeps him out too, because
    replacement is the single best player left: one player nobody can start
    would otherwise set the baseline every other player is scored against, and
    report a shortage as one a claim could fill.
    """
    available = []
    for player in pool:
        position = BOARD_POSITIONS.get(player.default_position_id)
        line = player.pregame_projection(season=season, scoring_period=scoring_period)
        if (
            position is None
            or player.on_team_id
            or line is None
            or line.points is None
            or _designation(player, now=now) in EXCLUDING
        ):
            continue
        available.append(
            AvailablePlayer(
                player_id=player.player_id,
                position=position,
                projection=line.points,
            )
        )
    return tuple(available)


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
            scoring_period=_period(league),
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

    async def roster_reads(
        installation: Installation,
    ) -> tuple[League, Roster, NflSeasonSchedule]:
        """Everything a decision about your own roster is taken against."""
        league = await league_of(installation)
        roster = await read_roster(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            team_id=installation.team_id,
            scoring_period=league.current_scoring_period,
        )
        return (
            league,
            roster,
            await read_nfl_season_schedule(espn, season=installation.season),
        )

    def lineup_reads(
        league: League, roster: Roster, schedule: NflSeasonSchedule
    ) -> LineupReads:
        """Your roster as a lineup decision needs it, against the period in play.

        The kickoff each lock is read from comes from the NFL schedule, which
        no agent-facing read publishes, and the projection is the weekly one
        ESPN attaches to the roster for this period rather than the season
        figure beside it.
        """
        names = league.roster.lineup_slot_names
        period = league.current_scoring_period
        return LineupReads(
            slot_names=names,
            slot_ids={
                slot_name(names, slot): slot
                for slot in league.roster.lineup_slot_counts
            },
            starting=league.roster.starting_slot_counts,
            players=tuple(
                LineupCandidate(
                    player_id=entry.player.player_id,
                    eligible_slots=frozenset(entry.player.eligible_slots),
                    slot=entry.lineup_slot_id,
                    game=_game_for(
                        schedule,
                        entry.player,
                        scoring_period=period,
                        locked=entry.player.lineup_locked,
                    ),
                    projection=_projected_points(entry.projection),
                )
                for entry in roster.entries
                if entry.lineup_slot_id != INJURED_RESERVE_SLOT
            ),
        )

    async def lineup_of(installation: Installation) -> LineupReads:
        return lineup_reads(*await roster_reads(installation))

    async def transaction_of(
        installation: Installation, player_ids: Sequence[int]
    ) -> TransactionReads:
        """Your roster and its places, with where each named player is now.

        A roster move locks on ESPN's own roster flag rather than the lineup
        one beside it, so the lock here is read from a different field than the
        lineup tools read. Where a player is comes from `on_team_id` rather
        than from the availability token beside it, which the league-scoped
        bodies carry as `ONTEAM` for a free agent too.

        An id ESPN does not know is refused, since a transaction answered
        without him would be answered about a different transaction.
        """
        league, roster, schedule = await roster_reads(installation)
        lineup = lineup_reads(league, roster, schedule)
        period = league.current_scoring_period
        wanted = sorted(set(player_ids))
        # An empty id set reaches ESPN as a filter naming nobody and no bound,
        # which is the whole pool rather than nothing.
        found = {}
        if wanted:
            read = await read_players(
                espn,
                season=installation.season,
                league_id=installation.league_id,
                scoring_period=period,
                player_ids=wanted,
            )
            found = {player.player_id: player for player in read.players}
        missing = [player_id for player_id in wanted if player_id not in found]
        if missing:
            raise ValueError(f"ESPN knows no player with id {missing}")
        on_reserve = {
            entry.player.player_id
            for entry in roster.entries
            if entry.lineup_slot_id == INJURED_RESERVE_SLOT
        }

        def holding(player: Player) -> Holding:
            if player.on_team_id == installation.team_id:
                return (
                    Holding.INJURED_RESERVE
                    if player.player_id in on_reserve
                    else Holding.ROSTERED
                )
            return (
                Holding.AVAILABLE if not player.on_team_id else Holding.HELD_ELSEWHERE
            )

        return TransactionReads(
            lineup=lineup,
            capacity=league.roster.roster_capacity,
            named=tuple(
                TransactionPlayer(
                    player_id=player_id,
                    holding=holding(found[player_id]),
                    game=_game_for(
                        schedule,
                        found[player_id],
                        scoring_period=period,
                        locked=found[player_id].roster_locked,
                    ),
                )
                for player_id in wanted
            ),
            additions=tuple(
                LineupCandidate(
                    player_id=player.player_id,
                    eligible_slots=frozenset(player.eligible_slots),
                    slot=BENCH_SLOT,
                    game=_game_for(
                        schedule,
                        player,
                        scoring_period=period,
                        locked=player.lineup_locked,
                    ),
                    projection=_projected_points(
                        player.pregame_projection(
                            season=installation.season, scoring_period=period
                        )
                    ),
                )
                for player in (found[player_id] for player_id in wanted)
                if player.on_team_id != installation.team_id
            ),
        )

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

    def refuse_unsupported_horizon(weeks: int) -> None:
        """Checked before anything is read, a bad bound needing none of it."""
        if not 1 <= weeks <= MAX_HORIZON_WEEKS:
            raise ValueError(
                f"a horizon of {weeks} weeks is outside the 1 to "
                f"{MAX_HORIZON_WEEKS} this answers over"
            )

    def horizon(league: League, weeks: int) -> tuple[int, ...]:
        """The periods a bounded horizon covers, cut at the season's last."""
        start = _period(league)
        return tuple(range(start, min(start + weeks, league.final_scoring_period + 1)))

    @dataclass(frozen=True)
    class CoverageReads:
        """Every roster in the league, as the weeks ahead find it.

        The whole league is read even to answer about one team, because what a
        lineup demands of a position is read from which positions can fill each
        seat, and one roster is too thin a sample to tell a flex from a
        dedicated seat.
        """

        league: League
        periods: tuple[int, ...]
        required: Mapping[Position, int]
        teams: Mapping[int, tuple[CoveragePlayer, ...]]
        now: datetime
        """One reading of the clock for the whole answer, so a kickoff landing
        while it is assembled cannot lock one team's player and not another's."""

    async def coverage_reads(
        installation: Installation, *, weeks: int
    ) -> CoverageReads:
        league = await league_of(installation)
        rosters = await read_rosters(
            espn, season=installation.season, league_id=installation.league_id
        )
        schedule = await read_nfl_season_schedule(espn, season=installation.season)
        now = datetime.now(UTC)
        periods = horizon(league, weeks)
        teams = {
            roster.team_id: _coverage_players(
                roster,
                schedule,
                periods=periods,
                current_period=_period(league),
                now=now,
            )
            for roster in rosters
        }
        return CoverageReads(
            league=league,
            periods=periods,
            required=required_starts(
                [player for players in teams.values() for player in players],
                starting_slots=league.roster.starting_slot_counts,
            ),
            teams=teams,
            now=now,
        )

    def coverage_grid(
        reads: CoverageReads, players: Sequence[CoveragePlayer], *, team_id: int
    ) -> tuple[PositionCoverage, ...]:
        return team_coverage(
            players,
            team_id=team_id,
            starting_slots=reads.league.roster.starting_slot_counts,
            required=reads.required,
            periods=reads.periods,
            current_period=_period(reads.league),
            now=reads.now,
        )

    def demanded(required: Mapping[Position, int]) -> dict[str, int]:
        return {position.value: seats for position, seats in required.items() if seats}

    def price_pool(league: League, pool: Sequence[Player]) -> PoolRanking:
        return rank_available_players(
            _available_pool(
                pool,
                season=league.season,
                scoring_period=_period(league),
                now=datetime.now(UTC),
            )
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
        so a lineup passed in part benches everyone it omits. A seat named
        with a null `player_id` is one nobody starts, which is how
        `espn_set_lineup` spells an empty seat, so the same lineup checks here
        and writes there without being rewritten.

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
        reads = await lineup_of(read_installation())
        checked = validate_lineup_change(
            reads.players,
            [
                Placement(
                    slot=reads.slot_id(placement.slot), player_id=placement.player_id
                )
                for placement in placements
                if placement.player_id is not None
            ],
            starting_slots=reads.starting,
            now=datetime.now(UTC),
        )
        return LineupCheck(
            legal=checked.legal,
            problems=tuple(
                LineupProblemRow(
                    fault=problem.fault.value,
                    player_id=problem.player_id,
                    slot=reads.named_or_none(problem.slot),
                )
                for problem in checked.problems
            ),
            moves=_move_rows(reads, checked.moves),
            deadline=_deadline_row(checked.deadline),
            vacant=tuple(reads.named(slot) for slot in checked.vacant),
        )

    @server.tool()
    async def fantasy_optimize_current_lineup() -> LineupOptimum:
        """The highest-projected legal lineup your roster can still be set to.

        Your roster, this league's starting slots, each player's eligibility,
        the kickoff his lock is read from, and ESPN's league-applied projection
        for him are all read here, against the scoring period in progress. That
        projection is the only thing a lineup is scored on and there is no
        substitute for it. A player on injured reserve is activated by a roster
        move rather than placed by a lineup change and is left out.

        A player whose game has started is left exactly where he is, in his
        slot or on the bench, and so is a starter ESPN publishes no projection
        for, since benching him would be an act taken on a number nobody has.
        Only the seats nobody holds that way are searched. So
        `recommended_points` and `current_points` cover those seats alone and
        `gain` is what the changes are worth, while `locked_points` is what the
        locked seats are projected for, which no decision now reaches, and
        `total_points` is the whole lineup, every seat included. Any of the
        five is withheld where a seat it covers holds a player ESPN publishes
        no figure for: counting him as zero would answer with a number, and the
        unknown is what there is to say instead.

        `changes` is what to do and is empty where the lineup already is the
        answer. A change worth nothing in points is still recommended where it
        keeps a seat swappable for longer: a seat stops being changeable when
        whoever holds it kicks off, so the players who lock earliest take the
        slots fewest of this roster can fill and the flex is left to whoever
        can still be moved. `deadline` is when the changes have to be made by,
        read over the players they move.

        `vacant` names each seat the answer leaves empty, which happens where
        nobody left is projected above zero and where nobody eligible is left
        at all. The platform accepts an empty seat.

        `unprojected` names the players ESPN publishes no projection for whose
        number could still change this answer: one holding a seat in it, and
        one an open seat could still admit. One on the bench is never started,
        since nothing supports comparing him to a figure nobody published, and
        while any is named this is the best lineup the published figures
        support rather than a complete optimum. A player every seat he fits is
        already closed to is left out. `fantasy_compare_lineup_scenarios`
        starts one anyway, or holds out one who holds a seat, but reports no
        cost for either: neither answer can price what he was worth.
        """
        reads = await lineup_of(read_installation())
        return _optimum_row(
            reads,
            optimize_current_lineup(
                reads.players, starting_slots=reads.starting, now=datetime.now(UTC)
            ),
        )

    @server.tool()
    async def fantasy_compare_lineup_scenarios(
        scenarios: Sequence[LineupScenario],
    ) -> ScenarioReport:
        """What each constraint on your lineup costs against the best one.

        `baseline` is what `fantasy_optimize_current_lineup` answers, from the
        same reads. Every scenario is that same optimization run again under a
        constraint, so each carries the best legal lineup meeting it and the
        `cost` of meeting it in projected points.

        A scenario names the players it holds `without`, which is how a starter
        who may not play is priced and the fallback to fall back to is found,
        and the players it must `require`, which is how the owner's own choice
        is priced and how a player ESPN publishes no projection for is started
        at all. A required player is placed wherever he fits best rather than
        in a named slot.

        A scenario naming anybody ESPN publishes no projection for carries no
        `cost`, since neither answer can price what he was worth. Its lineup
        still comes back, and every total covering a seat he holds is withheld
        along with `gain`: those seats are worth an unknown rather than the
        zero a sum would make of him.

        Inside a scenario, `current_points` and `gain` count the seat of a
        player it holds `without` as already empty, so the gain is what filling
        that seat is worth rather than what losing him costs. `cost` is the
        second of those.

        Nothing here is ranked, since a scenario is a contingency as often as a
        choice: they come back in the order they were asked.

        A scenario no legal lineup can meet carries no lineup and no cost. That
        is an answer rather than a failure, and it means a player held out or
        required has already kicked off where he sits, or the required players
        cannot all be seated at once. A scenario naming somebody who is not on
        the roster is refused, and so is a call carrying no scenarios.
        """
        reads = await lineup_of(read_installation())
        compared = compare_lineup_scenarios(
            reads.players,
            [
                Scenario(
                    name=scenario.name,
                    without=frozenset(scenario.without),
                    require=frozenset(scenario.require),
                )
                for scenario in scenarios
            ],
            starting_slots=reads.starting,
            now=datetime.now(UTC),
        )
        return ScenarioReport(
            baseline=_optimum_row(reads, compared.baseline),
            scenarios=tuple(
                ScenarioCost(
                    name=outcome.name,
                    lineup=(
                        None
                        if outcome.lineup is None
                        else _optimum_row(reads, outcome.lineup)
                    ),
                    cost=outcome.cost,
                )
                for outcome in compared.scenarios
            ),
        )

    @server.tool()
    async def fantasy_validate_transaction(
        add: Sequence[int] = (), drop: Sequence[int] = ()
    ) -> TransactionCheckRow:
        """Whether this add/drop pair can be made from where your roster stands.

        `add` and `drop` are ESPN player ids, as `espn_get_available_players`
        and `espn_get_roster` carry them. Either may be empty: a drop alone and
        an add alone are both transactions this answers about, and the second
        is legal only while the roster has a place free.

        Your roster, the places it carries, where each named player is now, and
        the kickoff his roster lock is read from are all read here, against the
        scoring period in progress. A roster move locks separately from a
        lineup change, so a player this reports as movable may still be locked
        out of your lineup.

        `legal` is false where any problem is named: a drop of somebody this
        roster does not hold, an add of somebody it already holds, an add of
        somebody another team holds, a player both added and dropped, a player
        whose roster move has already locked, or more players added than the
        roster has places for.

        `open_spots` is the places holding nobody now and `open_spots_after`
        the same count once this lands. A negative one is what
        `over_roster_limit` names, and its size is the drops the pair is still
        missing. Injured reserve is out of both: a player there is held without
        occupying a place, so dropping him opens none.

        `deadline` is when this has to be filed by, read over the players it
        adds and drops. A player already locked is named under `locked` rather
        than counted toward it.

        This is legality alone and says nothing about whether the pair is worth
        making; `fantasy_simulate_roster_change` prices it. A transaction
        naming a player ESPN does not know is refused, and so is one that adds
        and drops nobody: taking no action is what every transaction is priced
        against rather than a transaction of its own.
        """
        installation = read_installation()
        reads = await transaction_of(installation, [*add, *drop])
        return _check_row(
            validate_transaction(
                reads.named,
                RosterChange(name="", add=frozenset(add), drop=frozenset(drop)),
                rostered=len(reads.lineup.players),
                capacity=reads.capacity,
                now=datetime.now(UTC),
            )
        )

    @server.tool()
    async def fantasy_simulate_roster_change(
        changes: Sequence[ProposedChange],
    ) -> RosterChangeReport:
        """What each complete add/drop pair would leave your roster holding.

        Every change is answered on the roster it produces rather than on the
        player it takes on: a roster carries a fixed number of places, so an
        add spends one and what the pair is worth is the lineup it leaves
        against the lineup you have now. Naming an add with no drop beside it
        is answered the same way, and comes back illegal wherever the roster
        has no place free.

        `current` is `fantasy_optimize_current_lineup`'s answer, which is
        taking no action, and its `total_points` what that whole lineup is
        projected for. Each change carries `check`, exactly what
        `fantasy_validate_transaction` answers for it, and where that is legal
        the best lineup the resulting roster could be set to, its own
        `total_points`, and the `gain` against acting not at all.

        The two lineups are compared on `total_points` rather than on the
        `recommended_points` inside them, which covers the seats a decision can
        still reach and so covers different seats on each roster. Every one of
        those totals is withheld where a seat it covers holds a player ESPN
        publishes no figure for, and `gain` with them: counting him as zero
        would answer with a number, and the unknown is what there is to say
        instead.

        Inside a change's own lineup, `current_points` and `gain` are about
        the lineup left to set once the transaction lands: the platform benches
        what you added and empties the seat you dropped from, so the `gain`
        there is what setting the lineup afterwards is worth and never what the
        pair is worth. The pair's worth is the `gain` beside it, and the two
        can carry opposite signs.

        A change that is not legal carries its problems and no lineup, there
        being no roster to answer about. Nothing here is ranked: a purpose
        under the roster policy decides between two pairs as much as the points
        do, so they come back in the order they were asked.

        This prices the lineup effect alone. What a pair does to bye and
        absence coverage is a separate question that it does not answer.

        A change naming a player ESPN does not know is refused, and so is a
        call carrying no changes and a change that adds and drops nobody.
        """
        installation = read_installation()
        named = [
            player_id for change in changes for player_id in (*change.add, *change.drop)
        ]
        reads = await transaction_of(installation, named)
        simulated = simulate_roster_change(
            reads.lineup.players,
            reads.additions,
            [
                RosterChange(
                    name=change.name,
                    add=frozenset(change.add),
                    drop=frozenset(change.drop),
                )
                for change in changes
            ],
            named=reads.named,
            starting_slots=reads.lineup.starting,
            capacity=reads.capacity,
            now=datetime.now(UTC),
        )
        return RosterChangeReport(
            current=_optimum_row(reads.lineup, simulated.current),
            changes=tuple(
                ChangeOutcomeRow(
                    name=outcome.name,
                    check=_check_row(outcome.check),
                    lineup=(
                        None
                        if outcome.lineup is None
                        else _optimum_row(reads.lineup, outcome.lineup)
                    ),
                    gain=outcome.gain,
                )
                for outcome in simulated.changes
            ),
        )

    @server.tool()
    async def fantasy_rank_available_players(
        positions: Sequence[str] | None = None, limit: int = DEFAULT_RANKING_LIMIT
    ) -> AvailableRanking:
        """Price everyone nobody holds against the best left at his position.

        Replacement at a position is what the wire still holds there, so what
        a player is worth here is what he beats that by. The whole pool is
        read and priced, so a baseline is the best player the league has left
        rather than the best one a page happened to carry.

        `value_over_replacement` is therefore zero for each position's best
        available and negative behind him, which orders the pool within a
        position and says nothing across them. `limit` is per position for
        that reason: a single cut over the whole pool would return whichever
        positions happen to be tightly packed and hide the best player at the
        rest. `markets` is what does compare positions: `outlier_gap` is what
        the best available beats the second best by, so a large one says the
        baseline falls away the moment somebody takes him. It is not on its
        own a reason to act.

        `positions` narrows which come back, named as `markets` names them,
        and never moves a baseline. `pool_size` against `returned` says how
        much of the pool this shows.

        A player ESPN publishes no projection for prices nothing and is in
        neither, and so is one ESPN has ruled out of the week: replacement is
        the single best player left, so somebody who cannot play would set the
        baseline everyone else is scored against.

        Every figure is ESPN's projection for the week the league is on. What
        a team can do with an addition is a question about its roster, which
        `fantasy_calculate_coverage_horizon` answers.
        """
        if limit < 1:
            raise ValueError(f"a limit of {limit} returns nobody")
        names = {position.value: position for position in Position}
        wanted = set(Position)
        if positions is not None:
            unknown = sorted(set(positions) - names.keys())
            if unknown:
                raise ValueError(
                    f"nothing is ranked at {', '.join(unknown)}; the positions "
                    f"are {', '.join(sorted(names))}"
                )
            if not positions:
                raise ValueError(
                    "no positions to rank; omit the argument to take them all"
                )
            wanted = {names[name] for name in positions}
        installation = read_installation()
        league = await league_of(installation)
        ranking = price_pool(league, await pool_of(installation, league))
        taken: Counter[Position] = Counter()
        entries = []
        for entry in ranking.entries:
            if entry.position not in wanted or taken[entry.position] >= limit:
                continue
            taken[entry.position] += 1
            entries.append(
                RankedAvailable(
                    player_id=entry.player_id,
                    position=entry.position.value,
                    projection=entry.projection,
                    value_over_replacement=entry.value_over_replacement,
                )
            )
        return AvailableRanking(
            entries=tuple(entries),
            markets=_market_rows(
                [market for market in ranking.markets if market.position in wanted]
            ),
            pool_size=ranking.pool_size,
            returned=len(entries),
            scoring_period=_period(league),
            formula_version=FORMULA_VERSION,
        )

    @server.tool()
    async def fantasy_calculate_coverage_horizon(
        team_id: int | None = None, weeks: int = DEFAULT_HORIZON_WEEKS
    ) -> CoverageHorizon:
        """Whether one team can legally fill its starts, week by week.

        Yours where no `team_id` is given, and any other team by the `team_id`
        on its standings row. Every position the lineup demands a start at is
        here for every week of the horizon, unfiltered: this is the whole
        answer for one team rather than a selection from the league's.

        `startable` counts the players the team could put in a seat that week:
        his eligibility reaches one, his club plays, no designation rules him
        out, and no lock has already settled where he sits. A started player
        stays counted once his game begins and a benched one stops being
        countable, which is what a lock does to coverage. `coverage` is that
        count less `required`, so a negative one is a lineup the team cannot
        legally fill and a zero is one it fills exactly, with nothing spare.

        `required` is what the lineup demands at each position. A seat several
        positions can fill is demanded at none of them, a flex being covered by
        whoever a position has spare, so the counts here sum to fewer than the
        seats the lineup fields.

        Only the week in play carries locks and a per-game designation; the
        weeks behind it are byes, roster counts and the designations that hold
        a player out until they are lifted, which is what can be known without
        a rest-of-season projection. Points do not enter at all: this says
        whether a lineup can be filled and never how well.
        """
        refuse_unsupported_horizon(weeks)
        installation = read_installation()
        reads = await coverage_reads(installation, weeks=weeks)
        wanted = installation.team_id if team_id is None else team_id
        if wanted not in reads.teams:
            raise ValueError(
                f"this league has no team {wanted}; it fields {sorted(reads.teams)}"
            )
        return CoverageHorizon(
            rows=_coverage_rows(
                coverage_grid(reads, reads.teams[wanted], team_id=wanted)
            ),
            weeks=reads.periods,
            required=demanded(reads.required),
            formula_version=FORMULA_VERSION,
        )

    @server.tool()
    async def fantasy_survey_positional_market(
        weeks: int = DEFAULT_HORIZON_WEEKS,
    ) -> MarketSurvey:
        """Where every team in the league is thin, and where it has to spare.

        The whole team/position/week grid is computed and both of its tails
        come back: coverage at or below zero, where a team has nothing spare
        and a negative one cannot fill its starts at all, the near misses one
        deep behind them, and the surplus deep enough to trade from. What is
        dropped is the comfortable middle, which says nothing in either
        direction. Trade discovery needs both halves, so a deficit-only answer
        would be half a survey.

        `near_miss` and `surplus_floor` are the thresholds that decided it,
        `grid_size` the cells computed, `omitted` the middle, and `truncated`
        what the cap on one answer dropped. Early in a season the middle is
        thin, since a position the lineup starts one of is filled by exactly
        one player on most teams and sits on the boundary; the byes that pull
        those cells apart arrive later. A nonzero `truncated` is answered by a
        shorter `weeks`, and every deficit survives it before any surplus
        does.

        Each row reads as `fantasy_calculate_coverage_horizon` describes, and
        that tool is where one team's complete unfiltered grid comes from.

        `markets` prices the wire the same way `fantasy_rank_available_players`
        does, so a deficit here can be read against what filling it would cost.
        A thin position nobody is available at is a trade rather than a claim,
        and that is the pair those two figures make.
        """
        refuse_unsupported_horizon(weeks)
        installation = read_installation()
        reads = await coverage_reads(installation, weeks=weeks)
        ranking = price_pool(reads.league, await pool_of(installation, reads.league))
        selection = select_survey_rows(
            [
                cell
                for team, players in sorted(reads.teams.items())
                for cell in coverage_grid(reads, players, team_id=team)
            ]
        )
        return MarketSurvey(
            markets=_market_rows(ranking.markets),
            rows=_coverage_rows(selection.rows),
            weeks=reads.periods,
            required=demanded(reads.required),
            pool_size=ranking.pool_size,
            grid_size=selection.grid_size,
            omitted=selection.omitted,
            truncated=selection.truncated,
            near_miss=NEAR_MISS,
            surplus_floor=SURPLUS_FLOOR,
            formula_version=FORMULA_VERSION,
        )

    return server


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    build_server().run()
