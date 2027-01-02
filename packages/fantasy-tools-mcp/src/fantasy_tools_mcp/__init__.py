"""Agent-facing stdio MCP adapter for the manager's own calculations.

Every tool here answers a question about the league this installation is bound
to, and makes the reads that question needs. What crosses to the agent is the
answer rather than the figures an answer was computed from, so a pool larger
than one tool result and a kickoff no read publishes are both reachable.
"""

import asyncio
import json
import logging
import sqlite3
import time
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from importlib.metadata import version
from math import copysign, floor, log10, sqrt
from typing import Annotated, Any, Literal

import httpx
from espn_fantasy import (
    BENCH_SLOT,
    INJURED_RESERVE_SLOT,
    POSITION_NAMES,
    League,
    LeagueSchedule,
    MatchupSide,
    NflGame,
    NflSeasonSchedule,
    Player,
    PlayerRead,
    Roster,
    StatLine,
    Team,
    TeamWeekKind,
    Transaction,
    read_draft_record,
    read_draft_schedule,
    read_league,
    read_league_schedule,
    read_nfl_season_schedule,
    read_pending_transactions,
    read_players,
    read_roster,
    read_rosters,
    read_season_projections,
    read_teams,
    read_transactions,
    resolutions,
    slot_name,
    stat_id,
    waiver_claims,
)
from espn_fantasy.games_feed import open_site_client, read_games_played
from espn_fantasy.transport import EspnHttpClient, EspnTransportError
from fantasy_data.playing import (
    RULED_OUT_BY_ESPN,
    RecordedWeek,
    coming_chance,
    last_game_before,
    lines_before_pulled,
    missed_game,
    recorded_week,
    roster_health,
    status_of,
)
from fantasy_engine import (
    FORMULA_VERSION,
    NEAR_MISS,
    SURPLUS_FLOOR,
    WIN_CHANCE_FORMULA_VERSION,
    WORKING_BOUNDS,
    AvailablePlayer,
    BaselineError,
    BindingDeadline,
    BoardCandidate,
    BoardEntry,
    BudgetStanding,
    ClaimAllocation,
    CoveragePlayer,
    DraftedPick,
    Holding,
    Horizon,
    LineupCandidate,
    Move,
    OptimalLineup,
    PlaceDisagreement,
    Placement,
    PlayerGame,
    PoolRanking,
    Position,
    PositionCoverage,
    PositionMarket,
    RosterChange,
    RosterPlayer,
    Scenario,
    SearchSide,
    SeasonGain,
    SeasonOdds,
    Standing,
    Starter,
    TeamOdds,
    TeamOutcome,
    TradeCheck,
    TradedPlayer,
    TradePackage,
    TradeTeam,
    TransactionCheck,
    TransactionPlayer,
    ValueBoard,
    WaiverOrder,
    WaiverOrderModel,
    WeekGame,
    budget_standing,
    build_deviation_log,
    build_value_board,
    calculate_roster_surplus,
    calibrate_baselines,
    compare_lineup_scenarios,
    enumerate_trade_packages,
    evaluate_trade,
    fix_obvious_faults,
    lineup_spread,
    optimize_current_lineup,
    positions_over,
    projected_points,
    rank_available_players,
    rank_rosters,
    refuse_unsupported_board_lineup,
    required_starts,
    resolve_claim_allocation,
    select_survey_rows,
    simulate_roster_change,
    starter_in_week,
    team_coverage,
    validate_lineup_change,
    validate_transaction,
    waiver_order,
    win_chance,
)
from fantasy_engine.claims import (
    BenchPickup,
    LineupNeed,
    PositionLimits,
    Step,
    plan_claims,
)
from fantasy_engine.locks import LockState, player_locks
from fantasy_engine.scoring import ScoringRule as Rule
from fantasy_engine.week_targets import WeekTargets as WeekSolution
from fantasy_engine.week_targets import find_week_targets
from fantasy_mcp import NamedPlayer, Server
from fantasy_state import (
    LEAGUE,
    MATCHUPS,
    POSITIONS,
    ROSTERS,
    SEASON_RUNS,
    SEASON_SEED,
    TEMPLATE,
    EspnPlayerStatus,
    Installation,
    KeptRun,
    NotConfigured,
    Overrides,
    Participation,
    SeasonReads,
    SeasonStages,
    Sits,
    SqliteHistory,
    Trade,
    UnknownSchema,
    espn_availability,
    espn_participation,
    history_path,
    keep,
    latest_read,
    league_at,
    lineup_runner,
    miss_chances,
    model_runs_path,
    model_version,
    nfl_schedule_at,
    open_espn_cache,
    open_history,
    open_model_runs,
    pending_at,
    pickups,
    played_out_weeks,
    player_game,
    players_at,
    pulled,
    read_bound_league,
    read_bound_matchups,
    read_credentials,
    read_installation,
    read_template,
    rosters_at,
    schedule_at,
    season_runner,
    season_stages,
    teams_at,
    turnover,
    under_review,
    unsupported,
)
from fantasy_state import (
    scoring as league_scoring,
)
from fantasy_state.lineup_runner import Answer, Question, Side, Spot
from fantasy_telemetry import configure, log_file
from mcp.server.mcpserver import MCPServer
from pydantic import AwareDatetime, ConfigDict, Field

SERVICE = "fantasy-tools-mcp"

_logger = logging.getLogger(__name__)

QUARTERBACK_SLOT = 0
KICKER_POSITION = 5
DEFENSE_POSITION = 16
SUPERFLEX_SLOT = 7
RECEPTION_STAT = 53

ADDED = "ADD"
"""ESPN's token for the side of a transaction that takes a player on."""

ON_WAIVERS = "WAIVERS"
"""ESPN's pool token for an unrostered player a claim can be filed on, which
only a read of the period in play reports as it stands."""

BID_CAP = 50
"""Bids one answer carries, most recent first. A season of claims outgrows what
a market estimate reads, and the oldest of them priced a different roster."""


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
class BoardEntryRow(NamedPlayer):
    rank: int
    expected_points: float
    draft_rank: int | None
    value: float


@dataclass(frozen=True)
class DeviationRow:
    overall_pick_number: int
    taken: BoardEntryRow | None
    """Nothing where the player was never on the board, which is an absence of
    value rather than a low one."""

    best_available: BoardEntryRow
    value_forgone: float | None


@dataclass(frozen=True)
class StarterRow(NamedPlayer):
    weeks: int
    points: float


@dataclass(frozen=True)
class LineupValueRow:
    starters: tuple[StarterRow, ...]
    starting_points: float
    bench_points: float
    points: float


@dataclass(frozen=True)
class StandingRow:
    team_id: int
    lineup: LineupValueRow
    gap_to_leader: float


@dataclass(frozen=True)
class RosterRankingRow:
    adjusted: tuple[StandingRow, ...]
    raw: tuple[StandingRow, ...]
    disagreements: tuple[PlaceDisagreement, ...]


@dataclass(frozen=True)
class SlotPlacement:
    slot: str
    player_id: int | None
    """Nothing where the seat is to be left empty."""


@dataclass(frozen=True)
class PlacedPlayer(NamedPlayer):
    """A seat as an answer fills it, which `fantasy_validate_lineup_change`
    takes as it stands."""

    slot: str


@dataclass(frozen=True)
class LineupProblemRow:
    fault: str
    player_id: int | None
    """Nothing where the fault is a slot's rather than a player's."""

    name: str | None
    position: str | None
    pro_team: str | None
    slot: str | None


@dataclass(frozen=True)
class MoveRow(NamedPlayer):
    from_slot: str | None
    to_slot: str | None


@dataclass(frozen=True)
class DeadlineRow:
    at: datetime | None
    players: tuple[NamedPlayer, ...]
    locked: tuple[NamedPlayer, ...]
    unscheduled: tuple[NamedPlayer, ...]


@dataclass(frozen=True)
class LineupCheck:
    legal: bool
    problems: tuple[LineupProblemRow, ...]
    moves: tuple[MoveRow, ...]
    deadline: DeadlineRow
    vacant: tuple[str, ...]


@dataclass(frozen=True)
class LineupOptimum:
    placements: tuple[PlacedPlayer, ...]
    changes: tuple[MoveRow, ...]
    total_points: float
    recommended_points: float
    current_points: float
    recommended_gain: float
    locked_points: float
    vacant: tuple[str, ...]
    ruled_out: tuple[NamedPlayer, ...]
    deadline: DeadlineRow


@dataclass(frozen=True)
class GameUnderWay:
    home: str
    away: str
    score: tuple[int, int]
    clock: str
    last_play: str | None


@dataclass(frozen=True)
class SimulatedGames:
    """What a chance from the simulated NFL games rests on."""

    runs: int
    """The fewest times any of the games was played out."""

    under_way: tuple[GameUnderWay, ...]
    read_at: datetime
    """When the projections and injuries were read."""

    held: Mapping[str, str]
    """Each game counted from an earlier moment than it has reached, and why."""

    uneven: tuple[str, ...]
    """Games whose passing and receiving projections do not match."""

    uncovered: tuple[str, ...]
    """Scoring the simulation leaves out."""


@dataclass(frozen=True, slots=True)
class SimulatedPickup(NamedPlayer):
    """A free agent a team adds in some of the simulated weeks."""

    team_id: int
    before: datetime | None
    """Nothing while ESPN has no time for the kickoff."""

    share: float
    dropped: tuple[NamedPlayer, ...]
    uses_injured_reserve: bool


@dataclass(frozen=True)
class LineupSearch:
    opponent_team_id: int
    win_chance: float
    error: float
    likeliest_win_chance: float
    gain: float
    gain_error: float
    points_given_up: float
    expected: LineupOptimum
    likeliest: LineupOptimum
    decided_before: datetime | None
    tried: int
    pickups: tuple[SimulatedPickup, ...]
    simulation: SimulatedGames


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


type HeldBy = Literal["yours", "free agent", "waivers"]


@dataclass(frozen=True, slots=True)
class TargetSeat(NamedPlayer):
    slot: str
    projection: float | None
    held_by: HeldBy


@dataclass(frozen=True, slots=True)
class TargetFallback(NamedPlayer):
    held_by: HeldBy
    total_points: float


@dataclass(frozen=True, slots=True)
class TargetPlayer(NamedPlayer):
    held_by: HeldBy
    clears_at: datetime | None
    adds: float
    fallbacks: tuple[TargetFallback, ...]


@dataclass(frozen=True, slots=True)
class WeekDoubt(NamedPlayer):
    held_by: HeldBy
    chance: float
    basis: str
    in_lineup: bool


@dataclass(frozen=True)
class WeekTargets:
    scoring_period: int
    total_points: float
    roster_only_points: float
    lineup: tuple[TargetSeat, ...]
    targets: tuple[TargetPlayer, ...]
    doubts: tuple[WeekDoubt, ...]


@dataclass(frozen=True)
class TransactionProblemRow:
    fault: str
    player_id: int | None
    """Nothing where the fault is the roster's rather than a player's."""

    name: str | None
    position: str | None
    pro_team: str | None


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
class PlayerCostRow(NamedPlayer):
    cost: float


@dataclass(frozen=True)
class RosterSurplusReport:
    team_id: int
    lineup: LineupOptimum
    players: tuple[PlayerCostRow, ...]


@dataclass(frozen=True)
class ProposedSide:
    team_id: int
    sends: tuple[int, ...] = ()
    drops: tuple[int, ...] = ()
    adds: tuple[int, ...] = ()


@dataclass(frozen=True)
class TradeProblemRow:
    fault: str
    team_id: int | None
    player_id: int | None
    """Nothing where the fault is a side's or the league's, not a player's."""

    name: str | None
    position: str | None
    pro_team: str | None


@dataclass(frozen=True)
class TradeCheckRow:
    legal: bool
    problems: tuple[TradeProblemRow, ...]
    deadline: DeadlineRow
    held_by_kickoff: tuple[NamedPlayer, ...]


@dataclass(frozen=True)
class CoverageChangeRow:
    position: str
    scoring_period: int
    required: int
    before: int
    after: int


@dataclass(frozen=True)
class TradeWinChanceRow:
    opponent_team_id: int
    before: float | None
    after: float | None
    formula_version: str


@dataclass(frozen=True)
class TeamOutcomeRow:
    team_id: int
    open_spots: int
    open_spots_after: int
    current: LineupOptimum
    lineup: LineupOptimum | None
    gain: float | None
    season: SeasonGain | None
    win_chance: TradeWinChanceRow | None
    coverage: tuple[CoverageChangeRow, ...]


@dataclass(frozen=True)
class WinChanceReport:
    matchup_period: int
    week: int
    team_id: int
    opponent_team_id: int
    projected_points: float | None
    opponent_projected_points: float | None
    espn_win_probability: float | None
    win_chance: float | None
    error: float | None
    spread: float | None
    no_win_chance: str | None
    """Why there is none."""

    pickups: tuple[SimulatedPickup, ...]
    simulation: SimulatedGames | None


Weeks = Annotated[tuple[int, ...], Field(min_length=1)]

FORBID_EXTRA = ConfigDict(extra="forbid")
"""A key the schema does not name is refused rather than dropped, since a
dropped `week` would leave an override applying to every week."""


@dataclass(frozen=True)
class SetRoster:
    __pydantic_config__ = FORBID_EXTRA

    player_id: int
    team_id: int | None
    weeks: Weeks | None = None


@dataclass(frozen=True)
class TradeMove:
    __pydantic_config__ = FORBID_EXTRA

    player_id: int
    team_id: int | None


@dataclass(frozen=True)
class SetTrade:
    __pydantic_config__ = FORBID_EXTRA

    moves: Annotated[tuple[TradeMove, ...], Field(min_length=1)]
    accepted_at: datetime | None = None


@dataclass(frozen=True)
class SetLineup:
    __pydantic_config__ = FORBID_EXTRA

    team_id: int
    starters: tuple[int, ...] | None = None
    weeks: Weeks | None = None


@dataclass(frozen=True)
class SetProjection:
    __pydantic_config__ = FORBID_EXTRA

    player_id: int
    points: float
    weeks: Weeks | None = None


@dataclass(frozen=True)
class SetStatus:
    __pydantic_config__ = FORBID_EXTRA

    player_id: int
    plays: bool
    weeks: Weeks | None = None


@dataclass(frozen=True)
class SetMatchup:
    __pydantic_config__ = FORBID_EXTRA

    team_id: int
    matchup_period: int
    win_chance: Annotated[float, Field(ge=0.0, le=1.0)]


@dataclass(frozen=True)
class SetScoring:
    __pydantic_config__ = FORBID_EXTRA

    category: str
    points: float
    by_position: Mapping[str, float] | None = None


@dataclass(frozen=True)
class SetValues:
    __pydantic_config__ = FORBID_EXTRA

    rosters: Sequence[SetRoster] | None = None
    trades: Sequence[SetTrade] | None = None
    vetoed: Sequence[str] | None = None
    scoring: Sequence[SetScoring] | None = None
    projections: Sequence[SetProjection] | None = None
    statuses: Sequence[SetStatus] | None = None
    lineups: Sequence[SetLineup] | None = None
    matchups: Sequence[SetMatchup] | None = None
    league_as_of: AwareDatetime | None = None


type SeasonDetail = Literal["players", "lineups", "games", "season", "paths"]


@dataclass(frozen=True)
class Chance:
    chance: float
    error: float


@dataclass(frozen=True)
class ChangedChance:
    chance: float
    error: float
    change: float
    """From the run compared against, on the same seasons."""

    change_error: float


@dataclass(frozen=True)
class ChangedPoints:
    expected: float
    change: float
    change_error: float


@dataclass(frozen=True)
class TeamOddsRow:
    team_id: int
    name: str
    playoffs: Chance | ChangedChance | None
    bye: Chance | ChangedChance | None
    title: Chance | ChangedChance | None


@dataclass(frozen=True)
class PlayerWeekRow(NamedPlayer):
    team_id: int
    week: int
    projection: float
    projection_set: bool
    spread: float | None
    sits: Sits | None
    sit_chance: float
    started: bool


@dataclass(frozen=True)
class LineupRow:
    team_id: int
    week: int
    starters: tuple[int, ...]
    set: bool
    expected: float
    spread: float


@dataclass(frozen=True)
class GameRow:
    matchup_period: int
    home_team_id: int
    away_team_id: int
    home_expected: float
    home_spread: float
    away_expected: float
    away_spread: float
    home_win_chance: float
    set: bool


@dataclass(frozen=True)
class WinTotal:
    wins: float
    chance: Chance | ChangedChance


@dataclass(frozen=True)
class SeasonRow:
    team_id: int
    expected_points: float | ChangedPoints
    wins: tuple[WinTotal, ...]
    finish: tuple[Chance | ChangedChance, ...]
    advanced: tuple[Chance | ChangedChance, ...]


@dataclass(frozen=True)
class OpponentRow:
    team_id: int
    met: Chance | ChangedChance
    beaten: Chance | ChangedChance


@dataclass(frozen=True)
class PathRow:
    team_id: int
    matchup_period: int
    opponents: tuple[OpponentRow, ...]


@dataclass(frozen=True)
class KeptRunRow:
    as_of: datetime
    model: str
    runs: int
    teams: tuple[TeamOddsRow, ...]


@dataclass(frozen=True)
class PreviousOdds:
    snapshot: str
    observed: datetime
    computed: datetime | None
    model: str
    runs: int
    seed: int
    teams: tuple[TeamOddsRow, ...]


@dataclass(frozen=True)
class SeasonProgress:
    snapshot: str
    observed: datetime
    computed: datetime | None
    target: int
    continuing: bool
    superseded: bool
    changed: tuple[str, ...]
    previous: PreviousOdds | None


@dataclass(frozen=True)
class SeasonModelReport:
    runs: int | None
    seed: int | None
    teams: tuple[TeamOddsRow, ...]
    players: tuple[PlayerWeekRow, ...] | None
    lineups: tuple[LineupRow, ...] | None
    games: tuple[GameRow, ...] | None
    season: tuple[SeasonRow, ...] | None
    paths: tuple[PathRow, ...] | None
    progress: SeasonProgress | None = None
    against: "SeasonModelReport | None" = None
    """The run compared against, played on the same seasons."""

    model: str | None = None
    as_of: datetime | None = None
    """For a kept run, when the league it played out was read."""

    kept: tuple[KeptRunRow, ...] | None = None
    """With `since`, each kept run in turn."""

    league_as_of: datetime | None = None
    """For a run on the league as it stood, how fresh the recorder's reads of it
    were: when the oldest was made."""


@dataclass(frozen=True)
class TradeReport:
    check: TradeCheckRow
    teams: tuple[TeamOutcomeRow, ...]


@dataclass(frozen=True)
class CounterpartyRow:
    team_id: int
    thin: tuple[str, ...]
    offered: tuple[int, ...]
    wanted: tuple[int, ...]
    locked_out: int


@dataclass(frozen=True)
class PackageSearchReport:
    packages: tuple[TradePackage, ...]
    counterparties: tuple[CounterpartyRow, ...]
    owner_thin: tuple[str, ...]
    weeks: tuple[int, ...]
    locked_out: int
    truncated: int
    past_deadline: bool


@dataclass(frozen=True)
class MarketRow:
    position: str
    replacement_baseline: float
    outlier_gap: float | None
    pool_size: int


@dataclass(frozen=True)
class RankedAvailable:
    player_id: int
    name: str | None
    position: str
    """The position he is priced at, named as `markets` names it."""

    pro_team: str | None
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
    players: tuple[NamedPlayer, ...]


@dataclass(frozen=True)
class SurveyRow:
    team_id: int
    position: str
    scoring_period: int
    startable: int
    required: int
    coverage: int
    players: tuple[int, ...]
    """Ids alone, since a survey naming every player outgrows one answer.
    `fantasy_calculate_coverage_horizon` names them for one team."""


@dataclass(frozen=True)
class CoverageHorizon:
    rows: tuple[CoverageRow, ...]
    weeks: tuple[int, ...]
    required: Mapping[str, int]
    formula_version: str


@dataclass(frozen=True)
class MarketSurvey:
    markets: tuple[MarketRow, ...]
    rows: tuple[SurveyRow, ...]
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
class WaiverPlace:
    team_id: int
    rank: int
    claims_first: bool
    passed_by_claim: bool
    open_roster_spots: int


@dataclass(frozen=True)
class WaiverPriorityContext:
    acquisition_type: str
    order_model: str
    team_id: int
    rank: int
    rank_after_claim: int
    order: tuple[WaiverPlace, ...]


@dataclass(frozen=True, slots=True)
class ClaimRow:
    chain: str
    add: str | None
    add_id: int
    drop: str | None
    drop_id: int | None


@dataclass(frozen=True)
class ClaimPlan:
    claims: tuple[ClaimRow, ...]
    cut: int
    problems: tuple[str, ...]


@dataclass(frozen=True)
class TeamBudget:
    team_id: int
    spent: int
    remaining: int


@dataclass(frozen=True)
class ObservedBid:
    transaction_id: str
    team_id: int
    bid: int
    adds: tuple[NamedPlayer, ...]
    status: str | None
    filed_at: datetime


@dataclass(frozen=True)
class FabContext:
    acquisition_type: str
    team_id: int
    budget: int
    minimum_bid: int
    committed: int
    teams: tuple[TeamBudget, ...]
    bids: tuple[ObservedBid, ...]
    bids_seen: int


@dataclass(frozen=True)
class _WeekSolve:
    league: League
    roster: Roster
    schedule: NflSeasonSchedule
    reads: "LineupReads"
    period: int
    pool: tuple[Player, ...]
    players: Mapping[int, Player]
    """Everyone the pool read carries, the roster's players included."""

    chances: Mapping[int, tuple[float, str]]
    """Each player in doubt's chance of sitting and what it was worked from."""

    withdrawn: frozenset[int]
    """The players in doubt ESPN projects nothing for this week, whom the
    lineup cannot seat however likely they are to play."""

    found: WeekSolution
    named_players: Mapping[int, NamedPlayer]


@dataclass(frozen=True)
class LineupReads:
    """The league facts a lineup decision is taken against."""

    slot_names: Mapping[int, str]
    slot_ids: Mapping[str, int]
    """Every slot this league carries, by the name it carries it under."""

    starting: Mapping[int, int]
    players: tuple[LineupCandidate, ...]
    named_players: Mapping[int, NamedPlayer]
    """Everyone on the roster, injured reserve included."""

    over_limit: tuple[Position, ...]
    """Each position the roster holds more of than the league allows."""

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

    named_players: Mapping[int, NamedPlayer]
    """The roster and every player the transaction names."""

    by_position: Mapping[Position, int]
    position_limits: Mapping[Position, int]


def _by_position(roster: Roster) -> Counter[Position]:
    """A roster counted the way a position limit counts it: at each player's
    primary position, injured reserve out."""
    return Counter(
        position
        for entry in roster.entries
        if entry.lineup_slot_id != INJURED_RESERVE_SLOT
        and (position := POSITIONS.get(entry.player.default_position_id)) is not None
    )


def _position_limits(league: League) -> Mapping[Position, int]:
    """The league's limit at each position the engine counts, leaving out a
    position with none."""
    return {
        position: limit
        for position_id, limit in league.roster.position_limits.items()
        if limit is not None and (position := POSITIONS.get(position_id)) is not None
    }


def _named(player: Player, schedule: NflSeasonSchedule) -> NamedPlayer:
    """A club the schedule does not carry, which is where ESPN lists a free
    agent with none, reads as the id he is listed under."""
    pro_team = schedule.teams.get(player.pro_team_id)
    return NamedPlayer(
        player_id=player.player_id,
        name=player.name,
        position=POSITION_NAMES.get(
            player.default_position_id, f"position {player.default_position_id}"
        ),
        pro_team=(
            f"NFL team {player.pro_team_id}" if pro_team is None else pro_team.abbrev
        ),
    )


def _named_all(
    players: Iterable[Player], schedule: NflSeasonSchedule
) -> dict[int, NamedPlayer]:
    return {player.player_id: _named(player, schedule) for player in players}


def _named_fields(
    named_players: Mapping[int, NamedPlayer], player_id: int | None
) -> dict[str, Any]:
    """The player fields of a row that may be about nobody, or about an id
    ESPN knows no player by."""
    named = None if player_id is None else named_players.get(player_id)
    if named is None:
        return {
            "player_id": player_id,
            "name": None,
            "position": None,
            "pro_team": None,
        }
    return vars(named)


def _move_rows(
    reads: LineupReads,
    named_players: Mapping[int, NamedPlayer],
    moves: Sequence[Move],
) -> tuple[MoveRow, ...]:
    return tuple(
        MoveRow(
            **vars(named_players[move.player_id]),
            from_slot=reads.named_or_none(move.from_slot),
            to_slot=reads.named_or_none(move.to_slot),
        )
        for move in moves
    )


def _deadline_row(
    named_players: Mapping[int, NamedPlayer], deadline: BindingDeadline
) -> DeadlineRow:
    return DeadlineRow(
        at=deadline.at,
        players=tuple(named_players[player_id] for player_id in deadline.players),
        locked=tuple(named_players[player_id] for player_id in deadline.locked),
        unscheduled=tuple(
            named_players[player_id] for player_id in deadline.unscheduled
        ),
    )


def _optimum_row(
    reads: LineupReads,
    lineup: OptimalLineup,
    named_players: Mapping[int, NamedPlayer] | None = None,
) -> LineupOptimum:
    """`named_players` is the roster's own unless the lineup seats somebody
    the roster does not hold yet."""
    named = reads.named_players if named_players is None else named_players
    return LineupOptimum(
        placements=tuple(
            PlacedPlayer(
                **vars(named[placement.player_id]), slot=reads.named(placement.slot)
            )
            for placement in lineup.placements
        ),
        changes=_move_rows(reads, named, lineup.changes),
        total_points=lineup.total_points,
        recommended_points=lineup.recommended_points,
        current_points=lineup.current_points,
        recommended_gain=lineup.recommended_gain,
        locked_points=lineup.locked_points,
        vacant=tuple(reads.named(slot) for slot in lineup.vacant),
        ruled_out=tuple(named[player_id] for player_id in lineup.ruled_out),
        deadline=_deadline_row(named, lineup.deadline),
    )


def _projected_points(line: StatLine | None) -> float | None:
    return None if line is None else line.points


@dataclass(frozen=True, slots=True)
class _WeekFigures:
    """What one player brings to a lineup in the week being played."""

    player: Player
    projection: float | None
    points: float | None


def _roster_figures(rosters: Iterable[Roster]) -> dict[int, _WeekFigures]:
    return {
        entry.player.player_id: _WeekFigures(
            entry.player,
            _projected_points(entry.projection),
            _projected_points(entry.result),
        )
        for roster in rosters
        for entry in roster.entries
    }


def _pool_figures(player: Player, *, season: int, week: int) -> _WeekFigures:
    return _WeekFigures(
        player,
        _projected_points(
            player.pregame_projection(season=season, scoring_period=week)
        ),
        _projected_points(player.weekly_result(season=season, scoring_period=week)),
    )


def _set_lineup(roster: Roster, starting: Mapping[int, int]) -> tuple[int, ...]:
    return tuple(
        entry.player.player_id
        for entry in roster.entries
        if entry.lineup_slot_id in starting
    )


def _started(lineup: OptimalLineup, starting: Mapping[int, int]) -> tuple[int, ...]:
    return tuple(
        placement.player_id
        for placement in lineup.placements
        if placement.slot in starting
    )


def _week_games(
    player_ids: Iterable[int],
    figures: Mapping[int, _WeekFigures],
    nfl: NflSeasonSchedule,
    *,
    week: int,
) -> list[NflGame]:
    return [
        game
        for player_id in player_ids
        if (game := nfl.team_week(figures[player_id].player.pro_team_id, week).game)
        is not None
    ]


def _starter(
    figures: _WeekFigures,
    nfl: NflSeasonSchedule,
    played: Mapping[int, float],
    *,
    week: int,
    now: datetime,
) -> Starter | None:
    player = figures.player
    position = POSITIONS.get(player.default_position_id)
    team_week = nfl.team_week(player.pro_team_id, week)
    if position is None or team_week.kind is TeamWeekKind.UNKNOWN:
        return None
    game = team_week.game
    return starter_in_week(
        position,
        projection=figures.projection,
        points=figures.points,
        ruled_out=_excluded(_designation(player, now=now)),
        game=None
        if game is None
        else WeekGame(
            club=player.pro_team_id,
            facing=game.opponent_of(player.pro_team_id),
            share_played=played.get(game.game_id),
        ),
    )


def _starters(
    player_ids: Iterable[int],
    figures: Mapping[int, _WeekFigures],
    nfl: NflSeasonSchedule,
    played: Mapping[int, float],
    *,
    week: int,
    now: datetime,
) -> list[Starter] | None:
    """The lineup's starters, or nothing where one cannot be read as one."""
    starters: list[Starter] = []
    for player_id in player_ids:
        starter = _starter(figures[player_id], nfl, played, week=week, now=now)
        if starter is None:
            return None
        starters.append(starter)
    return starters


def _summed_chance(side: Sequence[Starter], opponent: Sequence[Starter]) -> float:
    """The chance with each side centred on its own starters' points so far
    and projection for the rest, since ESPN projects only lineups as set."""
    return win_chance(
        side,
        opponent,
        side_points=projected_points(side),
        opponent_points=projected_points(opponent),
    ).chance


def _candidates(
    roster: Roster, schedule: NflSeasonSchedule, *, scoring_period: int, now: datetime
) -> tuple[LineupCandidate, ...]:
    """Everyone on a roster where he is now, injured reserve included."""
    return tuple(
        LineupCandidate(
            player_id=entry.player.player_id,
            eligible_slots=frozenset(entry.player.eligible_slots),
            slot=entry.lineup_slot_id,
            game=player_game(
                schedule,
                entry.player,
                scoring_period=scoring_period,
                locked=entry.player.lineup_locked,
            ),
            projection=_projected_points(entry.projection),
            ruled_out=_excluded(_designation(entry.player, now=now)),
        )
        for entry in roster.entries
    )


def _side(
    team_id: int,
    players: Iterable[LineupCandidate],
    starting: Mapping[int, int],
    *,
    starters: Iterable[int] | None = None,
    never_ruled_out: bool = False,
    now: datetime,
) -> Side:
    """A team's players with a game this week, as the simulated games seat them. With
    `never_ruled_out`, one ESPN rules out does not start, whatever his chance to
    play."""
    playing = {one.player_id: one for one in players if one.game is not None}
    locks = player_locks({p: one.game for p, one in playing.items()}, now=now)
    named = None if starters is None else tuple(p for p in starters if p in playing)
    roster = []
    for player_id, one in playing.items():
        locked = locks[player_id].state is LockState.LOCKED
        fits: Collection[int] = one.eligible_slots
        # One locked on the bench but named to start is seated wherever he fits.
        if locked and (one.slot in starting or player_id not in (named or ())):
            fits = {one.slot}
        roster.append(
            Spot(
                player_id,
                tuple(sorted(starting.keys() & fits)),
                one.projection or 0.0,
                locked,
                ruled_out=never_ruled_out and one.ruled_out,
            )
        )
    return Side(team_id, tuple(roster), named)


def _simulated(answer: Answer) -> SimulatedGames:
    found = answer.result
    return SimulatedGames(
        runs=answer.runs,
        under_way=tuple(
            GameUnderWay(
                one["home"],
                one["away"],
                tuple(one["score"]),
                one["clock"],
                one["last_play"],
            )
            for one in found["games"]
        ),
        read_at=datetime.fromtimestamp(found["polled_at"], UTC),
        held=found["held"],
        uneven=tuple(found["uneven"]),
        uncovered=tuple(found["uncovered"]),
    )


def _bench_candidate(
    schedule: NflSeasonSchedule,
    player: Player,
    *,
    season: int,
    scoring_period: int,
    now: datetime,
) -> LineupCandidate:
    """One player on the bench, whatever seat he holds where he is now."""
    return LineupCandidate(
        player_id=player.player_id,
        eligible_slots=frozenset(player.eligible_slots),
        slot=BENCH_SLOT,
        game=player_game(
            schedule,
            player,
            scoring_period=scoring_period,
            locked=player.lineup_locked,
        ),
        projection=_projected_points(
            player.pregame_projection(season=season, scoring_period=scoring_period)
        ),
        ruled_out=_excluded(_designation(player, now=now)),
    )


def _problem_fields(
    named_players: Mapping[int, NamedPlayer],
    player_id: int | None,
    position: Position | None,
) -> dict[str, Any]:
    """A problem's player fields, or the position a limit fault names."""
    fields = _named_fields(named_players, player_id)
    return fields if position is None else {**fields, "position": position.value}


def _check_row(
    named_players: Mapping[int, NamedPlayer], check: TransactionCheck
) -> TransactionCheckRow:
    return TransactionCheckRow(
        legal=check.legal,
        problems=tuple(
            TransactionProblemRow(
                fault=problem.fault.value,
                **_problem_fields(named_players, problem.player_id, problem.position),
            )
            for problem in check.problems
        ),
        open_spots=check.open_spots,
        open_spots_after=check.open_spots_after,
        deadline=_deadline_row(named_players, check.deadline),
    )


def _trade_check_row(
    named_players: Mapping[int, NamedPlayer], check: TradeCheck
) -> TradeCheckRow:
    return TradeCheckRow(
        legal=check.legal,
        problems=tuple(
            TradeProblemRow(
                fault=problem.fault.value,
                team_id=problem.team_id,
                **_problem_fields(named_players, problem.player_id, problem.position),
            )
            for problem in check.problems
        ),
        deadline=_deadline_row(named_players, check.deadline),
        held_by_kickoff=tuple(
            named_players[player_id] for player_id in check.held_by_kickoff
        ),
    )


STANDING = frozenset({EspnPlayerStatus.INJURY_RESERVE, EspnPlayerStatus.SUSPENSION})
"""Exclusions describing where a player stands rather than one game, so they
reach every week a horizon covers. `OUT` names the game in front of him and
reaches the period in play alone."""

RESERVE_UNFIT: Mapping[EspnPlayerStatus, str] = {
    EspnPlayerStatus.ACTIVE: "with no designation",
    EspnPlayerStatus.SUSPENSION: "while suspended",
}
"""Designations that leave a player in injured reserve an ineligible occupant,
which fails every claim the team files. Questionable and doubtful may stay
there, and a designation ESPN does not publish settles nothing either way."""

DEFAULT_HORIZON_WEEKS = 4
MAX_HORIZON_WEEKS = 8
HORIZON = f"How many weeks to look ahead, from 1 to {MAX_HORIZON_WEEKS}."

TeamId = Annotated[
    int | None,
    Field(
        description="The team, by the `team_id` on its standings row; yours where omitted."
    ),
]
DEFAULT_RANKING_LIMIT = 5
"""Players per position rather than in total: the answer covers every position
so that narrowing it is the caller's choice rather than a cut's side effect."""

SIT_THRESHOLD = 0.5
"""A player at least as likely to sit as to play is held out of the lineup."""


STREAMED_POSITIONS = (KICKER_POSITION, DEFENSE_POSITION)
"""The positions a roster carries one of, so a claim there replaces him."""

CLAIM_CAP = 20
"""The most claims a list files. Past it, the claims likeliest never to fire
are cut."""


def _locked(
    player: Player,
    *,
    at: datetime,
    schedule: NflSeasonSchedule,
    period: int,
    turnover: datetime | None,
) -> bool:
    """Whether a player whose game this period has kicked off by `at` is
    still kept on the roster then, which he is until the period turns over."""
    game = schedule.team_week(player.pro_team_id, period).game
    return (
        game is not None
        and game.kickoff is not None
        and game.kickoff <= at
        and (turnover is None or at < turnover)
    )


def _held_by(player: Player, *, team_id: int) -> HeldBy:
    """Where a player stands, read from `on_team_id` rather than from the
    availability token beside it, which the league-scoped bodies carry as
    `ONTEAM` for a free agent too."""
    if player.on_team_id == team_id:
        return "yours"
    return "free agent" if player.waiver_clears_at is None else "waivers"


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


def _coverage_rows(
    named_players: Mapping[int, NamedPlayer], grid: Sequence[PositionCoverage]
) -> tuple[CoverageRow, ...]:
    return tuple(
        CoverageRow(
            team_id=cell.team_id,
            position=cell.position.value,
            scoring_period=cell.scoring_period,
            startable=cell.startable,
            required=cell.required,
            coverage=cell.coverage,
            players=tuple(named_players[player_id] for player_id in cell.players),
        )
        for cell in grid
    )


def _survey_rows(grid: Sequence[PositionCoverage]) -> tuple[SurveyRow, ...]:
    return tuple(
        SurveyRow(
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


def _refuse_unplayable(league: League) -> None:
    if (refused := unsupported(league)) is not None:
        raise ValueError(f"the season cannot be played out: {refused}")


@dataclass(frozen=True)
class _Standing:
    """Where the league stands when a run of the season model starts."""

    league: League
    schedule: LeagueSchedule
    teams: Sequence[Team]
    rosters: Sequence[Roster]
    pending: Sequence[Transaction]
    nfl: NflSeasonSchedule
    recorded: "_Recorded | None" = None
    """Where in the history it was read, and nothing for the league as it
    stands."""


@dataclass(frozen=True)
class _Recorded:
    moment: datetime
    at: int
    """The last attempt any source had made by then."""

    read_at: datetime
    """When the oldest of the reads in force then was made."""

    players: Mapping[int, Player]


def _recorded_standing(
    history: SqliteHistory,
    installation: Installation,
    moment: datetime,
    joining: Iterable[int] = (),
) -> _Standing:
    """The league as the recorder had it at a moment, with every week's figures
    for the players in `joining` as for those on a roster. A source not yet
    recorded then is refused, since read as empty it would pass for the league
    having nothing there."""
    season = installation.season

    def unrecorded(what: str, table: str, **scope: Any) -> ValueError:
        first = history.first_kept(table, season=season, **scope)
        begins = (
            "and has none yet"
            if first is None
            else "and its record of them begins"
            f" {datetime.fromtimestamp(first.finished_at, UTC):%Y-%m-%dT%H:%M:%SZ}"
        )
        return ValueError(
            f"the recorder had not kept {what} by {moment.isoformat()}, {begins}"
        )

    def of_league(what: str, kind: str) -> ValueError:
        return unrecorded(
            what, "league_state", league_id=installation.league_id, kind=kind
        )

    latest = history.latest_attempt(by=moment.timestamp())
    at = 0 if latest is None else latest.attempt_id
    where: dict[str, Any] = {
        "season": season,
        "league_id": installation.league_id,
        "at": at,
    }
    if (found := league_at(history, **where)) is None:
        raise of_league("the league's settings", "settings")
    _refuse_unplayable(found.league)
    if (schedule := schedule_at(history, **where)) is None:
        raise of_league("the league's matchups", "matchup")
    if (nfl := nfl_schedule_at(history, season=season, at=at)) is None:
        raise unrecorded("the NFL's games", "nfl_schedule")
    rosters_read = latest_read(history, source=LEAGUE, **where, part=ROSTERS)
    if rosters_read is None or not history.league_state(**where, kind="roster"):
        raise of_league("the league's rosters", "roster")
    # The model reads nothing that depends on who is on waivers.
    players = players_at(
        history, **where, league=found.league, waivers={}, also=joining
    )
    # ESPN's lock flags may not have been recorded by then. The model also locks
    # a player at his kickoff, so it plays on without them.
    try:
        rosters = rosters_at(
            history,
            **where,
            players=players,
            week=found.league.current_scoring_period,
        )
    except KeyError as unread:
        raise ValueError(
            f"the recorder had not kept player {unread} of the league's rosters by"
            f" {moment.isoformat()}"
        ) from unread
    # A source can fail while the others go on being read, so the run is as old
    # as the oldest of them.
    reads = [
        rosters_read,
        latest_read(history, source=MATCHUPS, **where),
        history.last_kept(source=TEMPLATE, season=season, at=at),
    ]
    return _Standing(
        league=found.league,
        schedule=schedule,
        teams=teams_at(history, **where),
        rosters=rosters,
        pending=pending_at(history, **where),
        nfl=nfl,
        recorded=_Recorded(
            moment=moment,
            at=at,
            read_at=datetime.fromtimestamp(
                min(read.finished_at for read in reads if read is not None), UTC
            ),
            players=players,
        ),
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
        if schedule.team_week(player.pro_team_id, period).kind is TeamWeekKind.UNKNOWN:
            continue
        games[period] = player_game(
            schedule,
            player,
            scoring_period=period,
            locked=player.lineup_locked and period == current_period,
        )
    return games


def _period(league: League) -> int:
    """The week to answer about. ESPN reports nothing as the current period
    before a season opens, which is not week nothing."""
    return league.current_scoring_period or 1


def _designation(player: Player, *, now: datetime) -> EspnPlayerStatus:
    return espn_availability(player, observed_at=now).status


def _excluded(status: EspnPlayerStatus) -> bool:
    """A forecast does not bar him: questionable and doubtful say a club has
    not decided."""
    return espn_participation(status) is Participation.EXCLUDED


def _ruled_out(
    player: Player, *, periods: Sequence[int], current_period: int, now: datetime
) -> frozenset[int]:
    status = _designation(player, now=now)
    if not _excluded(status):
        return frozenset()
    return frozenset(periods) if status in STANDING else frozenset({current_period})


def _coverage_player(
    player: Player,
    schedule: NflSeasonSchedule,
    *,
    slot: int,
    periods: Sequence[int],
    current_period: int,
    now: datetime,
) -> CoveragePlayer | None:
    """One player as the weeks ahead find him, and nothing where the league
    fields no position he plays: the grid counts nobody there either."""
    position = POSITIONS.get(player.default_position_id)
    if position is None:
        return None
    return CoveragePlayer(
        player_id=player.player_id,
        position=position,
        eligible_slots=frozenset(player.eligible_slots),
        slot=slot,
        games=_horizon_games(
            schedule, player, periods=periods, current_period=current_period
        ),
        ruled_out=_ruled_out(
            player, periods=periods, current_period=current_period, now=now
        ),
    )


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
    starts nowhere.
    """
    counted = [
        _coverage_player(
            entry.player,
            schedule,
            slot=entry.lineup_slot_id,
            periods=periods,
            current_period=current_period,
            now=now,
        )
        for entry in roster.entries
        if entry.lineup_slot_id != INJURED_RESERVE_SLOT
    ]
    return tuple(player for player in counted if player is not None)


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

    A designation that rules him out of the week keeps him out too:
    replacement is the single best player left, so one nobody can start would
    set every other baseline.
    """
    available = []
    for player in pool:
        position = POSITIONS.get(player.default_position_id)
        line = player.pregame_projection(season=season, scoring_period=scoring_period)
        if (
            position is None
            or player.on_team_id
            or line is None
            or line.points is None
            or _excluded(_designation(player, now=now))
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


@dataclass(frozen=True)
class CoverageReads:
    """Every roster in the league, as the weeks ahead find it.

    The whole league is read even to answer about one team, because what a
    lineup demands of a position is read from which positions can fill each
    seat, and one roster is too thin a sample to tell a flex from a dedicated
    seat.
    """

    league: League
    periods: tuple[int, ...]
    required: Mapping[Position, int]
    teams: Mapping[int, tuple[CoveragePlayer, ...]]
    named_players: Mapping[int, NamedPlayer]
    now: datetime
    """One reading of the clock for the whole answer, so a kickoff landing
    while it is assembled cannot lock one team's player and not another's."""


def _coverage_of(
    league: League,
    rosters: Sequence[Roster],
    schedule: NflSeasonSchedule,
    *,
    weeks: int | None,
    now: datetime,
) -> CoverageReads:
    """Every roster as the weeks ahead find it, from rosters already read."""
    periods = _horizon(league, weeks)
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
        named_players=_named_all(
            (entry.player for roster in rosters for entry in roster.entries), schedule
        ),
        now=now,
    )


@dataclass(frozen=True)
class LeagueReads:
    """Every roster in the league, read once against one reading of the clock."""

    league: League
    schedule: NflSeasonSchedule
    period: int
    rosters: tuple[Roster, ...]
    teams: Mapping[int, LineupReads]
    coverage: CoverageReads


@dataclass(frozen=True)
class SearchReads:
    """The league facts a trade search is run against."""

    teams: Mapping[int, LineupReads]
    games: Mapping[int, Mapping[int, PlayerGame | None]]
    """The game each rostered player's trade lock is read from, by team."""

    starting: Mapping[int, int]
    capacity: int
    position_limits: Mapping[Position, int]
    review: timedelta
    trades_close: datetime
    arrivals: tuple[LineupCandidate, ...]
    """Every rostered player as the roster receiving him would find him."""

    coverage: CoverageReads
    horizon: Horizon


@dataclass(frozen=True)
class TradeReads:
    """The league facts a trade is evaluated against."""

    teams: Mapping[int, LineupReads]
    """Every team's roster as a lineup decision needs it, by team id."""

    starting: Mapping[int, int]
    capacity: int
    position_limits: Mapping[Position, int]
    review: timedelta
    trades_close: datetime
    named: tuple[TradedPlayer, ...]
    arrivals: tuple[LineupCandidate, ...]
    """Everyone the trade puts on a roster, on the bench, since the seat he
    holds where he is now may already be held there."""

    coverage: CoverageReads
    """The same rosters as the weeks ahead find them, built from the one read
    the lineups came from, so both halves answer about the same moment."""

    horizon: Horizon
    season_rosters: Mapping[int, tuple[RosterPlayer, ...]]
    """Both sides' rosters, injured reserve included, week by week over
    `season_periods`, by team id."""

    season_arrivals: tuple[RosterPlayer, ...]
    """Everyone the trade puts on a roster, the same way."""

    season_periods: tuple[int, ...]
    """The weeks after this one to the league's last."""

    named_players: Mapping[int, NamedPlayer]
    """Every rostered player and every player the trade names."""

    nfl: NflSeasonSchedule

    figures: Mapping[int, _WeekFigures]
    """The same players' figures for the week being played."""


def _refuse_unsupported_horizon(weeks: int) -> None:
    if not 1 <= weeks <= MAX_HORIZON_WEEKS:
        raise ValueError(
            f"a horizon of {weeks} weeks is outside the 1 to "
            f"{MAX_HORIZON_WEEKS} this answers over"
        )


def _horizon(league: League, weeks: int | None) -> tuple[int, ...]:
    """The periods a horizon covers, cut at the season's last, and running to
    it where no bound is given."""
    start = _period(league)
    end = league.final_scoring_period + 1
    return tuple(range(start, end if weeks is None else min(start + weeks, end)))


def _coverage_grid(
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


def _demanded(required: Mapping[Position, int]) -> dict[str, int]:
    return {position.value: seats for position, seats in required.items()}


def _named_positions(positions: Sequence[Position]) -> tuple[str, ...]:
    return tuple(position.value for position in positions)


def _search_side(reads: SearchReads, team_id: int) -> SearchSide:
    return SearchSide(
        team_id=team_id,
        players=reads.teams[team_id].players,
        coverage=reads.coverage.teams[team_id],
        games=reads.games[team_id],
    )


def _counterparties(
    reads: SearchReads, team_id: int, named: Sequence[int] | None
) -> tuple[int, ...]:
    """Who to search against, refusing a team this league does not field.

    Your own team is not one of them: a trade has two sides, and a search
    answering about one roster twice would price both halves of it against
    itself.
    """
    fields = sorted(reads.teams)
    listed = ", ".join(str(other) for other in fields)
    if team_id not in reads.teams:
        raise ValueError(
            f"this installation is bound to team {team_id}, which this league "
            f"does not field; it fields {listed}"
        )
    if named is None:
        return tuple(other for other in fields if other != team_id)
    wanted = sorted(set(named))
    if missing := [other for other in wanted if other not in reads.teams]:
        raise ValueError(
            "this league fields no team "
            + ", ".join(str(other) for other in missing)
            + f"; it fields {listed}"
        )
    if team_id in wanted:
        raise ValueError(f"team {team_id} is your own, so it is not a counterparty")
    return tuple(wanted)


def _price_pool(
    league: League, pool: Sequence[Player], *, now: datetime
) -> PoolRanking:
    return rank_available_players(
        _available_pool(
            pool, season=league.season, scoring_period=_period(league), now=now
        )
    )


def _refuse_other_allocation(league: League, wanted: ClaimAllocation) -> None:
    allocation = resolve_claim_allocation(
        has_waivers=league.acquisition.has_waivers(),
        uses_budget=league.acquisition.uses_acquisition_budget,
    )
    if allocation is wanted:
        return
    acquisition = league.acquisition.acquisition_type
    if allocation is ClaimAllocation.IMMEDIATE:
        raise ValueError(
            f"this league runs no waivers, its acquisition type being "
            f"'{acquisition}', so an available player is taken outright and "
            "there is no claim to price"
        )
    raise ValueError(
        f"this league settles a claim on {allocation} rather than on {wanted}, "
        f"its acquisition type being '{acquisition}' with a budget "
        f"{'in' if allocation is ClaimAllocation.BUDGET else 'not in'} use"
    )


def _order_model(league: League) -> WaiverOrderModel:
    return (
        WaiverOrderModel.RESET
        if league.acquisition.waiver_order_reset
        else WaiverOrderModel.ROLLING
    )


def _open_spots(roster: Roster, *, capacity: int) -> int:
    """Places this roster is holding nobody in. Injured reserve is out of both
    the places and the players in them, a player there taking none."""
    return capacity - sum(
        1 for entry in roster.entries if entry.lineup_slot_id != INJURED_RESERVE_SLOT
    )


def _places(
    order: WaiverOrder, open_spots: Mapping[int, int]
) -> tuple[WaiverPlace, ...]:
    return tuple(
        WaiverPlace(
            team_id=position.team_id,
            rank=position.rank,
            claims_first=position.claims_first,
            passed_by_claim=position.passed_by_claim,
            open_roster_spots=open_spots[position.team_id],
        )
        for position in order.positions
    )


def _team_budget(standing: BudgetStanding) -> TeamBudget:
    return TeamBudget(
        team_id=standing.team_id, spent=standing.spent, remaining=standing.remaining
    )


def _bids(
    claims: Sequence[Transaction],
    records: Sequence[Transaction],
    named_players: Mapping[int, NamedPlayer],
) -> tuple[ObservedBid, ...]:
    """The newest claims, capped, each carrying what became of it.

    A claim's own status never advances, so the outcome is read off the record
    that resolved it where one exists.
    """
    answers = resolutions(records)

    def outcome(record: Transaction) -> str | None:
        answered = answers.get(record.transaction_id)
        if not answered:
            return record.status
        return max(answered, key=lambda answer: answer.proposed_at).status

    return tuple(
        ObservedBid(
            transaction_id=record.transaction_id,
            team_id=record.team_id,
            bid=record.bid_amount,
            adds=tuple(
                NamedPlayer(**_named_fields(named_players, item.player_id))
                for item in record.items
                if item.action == ADDED
            ),
            status=outcome(record),
            filed_at=record.proposed_at,
        )
        for record in sorted(
            claims, key=lambda record: record.proposed_at, reverse=True
        )[:BID_CAP]
    )


MAX_RESULT_CHARACTERS = 60_000
"""The longest season model result one call returns, as indented JSON, which is
how the runtime renders it to the model before cutting it at 64,000."""


def _rendered(report: "SeasonModelReport") -> int:
    """How long a result runs as the runtime renders it to the model."""
    return len(json.dumps(asdict(report), indent=2, default=str))


MODEL_SECONDS = 50.0
"""How far into a call the season model may start another season: inside the
minute the gateway gives a Fantasy Tools call, its `requestTimeoutMs`, with
room left to send the result."""


SIMULATION_SECONDS = 30.0
"""How long a call waits on the simulated games. After a restart they are all
drawn again, which takes most of it."""


def _decimals(error: float, least: int) -> int:
    """The decimal places that show an error to two significant figures, and
    the figure it belongs to as far, never fewer than `least`."""
    if error == 0.0:
        return least
    return max(least, 1 - floor(log10(error)))


def _rounded(figure: float, places: int = 3, *, most: float = 1.0) -> float:
    """A figure rounded to `places` with its sign kept, never to none while it
    is not none and never to `most` while short of it, either of which would
    read as settled."""
    if figure == 0.0:
        return 0.0
    if abs(figure) == most:
        return figure
    least = 10.0**-places
    return copysign(min(max(round(abs(figure), places), least), most - least), figure)


def _rounded_error(error: float) -> float:
    return round(error, _decimals(error, 4))


def _chance(share: float, runs: int) -> Chance:
    """A share of runs, beside its sampling error from the run count alone."""
    if share in (0.0, 1.0):
        return Chance(chance=share, error=0.0)
    error = sqrt(share * (1.0 - share) / runs)
    places = _decimals(error, 3)
    return Chance(chance=_rounded(share, places), error=round(error, places))


def _previous_odds(old: season_runner.Snapshot | None) -> PreviousOdds | None:
    """Keep the earlier probabilities separate from the current rosters,
    stage details, and team names."""
    if old is None or old.estimate is None:
        return None
    earlier = old.estimate
    rows = []
    if isinstance(earlier, SeasonOdds):
        first = second = errors = earlier.teams
    else:
        first, second, errors = earlier.first, earlier.second, earlier.errors
    for one, other, error in zip(first, second, errors, strict=True):
        rows.append(
            TeamOddsRow(
                one.team_id,
                f"team {one.team_id}",
                *(
                    _figure(
                        getattr(one, key),
                        getattr(other, key),
                        getattr(error, key),
                        earlier.runs,
                        compared=not isinstance(earlier, SeasonOdds),
                    )
                    for key in ("playoffs", "bye", "title")
                ),
            )
        )
    return PreviousOdds(
        old.identity,
        old.observed,
        old.computed,
        old.model,
        earlier.runs,
        earlier.seed,
        tuple(rows),
    )


def _figure(
    share: float, then: float, error: float, runs: int, *, compared: bool
) -> Chance | ChangedChance:
    """A share of runs, and where another run is compared, its change from that
    run's share of the same seasons, beside the change's own error."""
    shown = _chance(share, runs)
    if not compared:
        return shown
    places = _decimals(error, 3)
    return ChangedChance(
        chance=shown.chance,
        error=shown.error,
        change=_rounded(share - then, places),
        change_error=round(error, places),
    )


def _points(
    points: float, then: float, error: float, *, compared: bool
) -> float | ChangedPoints:
    if not compared:
        return round(points, 1)
    places = _decimals(error, 1)
    return ChangedPoints(
        expected=round(points, 1),
        change=_rounded(points - then, places, most=float("inf")),
        change_error=round(error, places),
    )


def _scoring_rule(one: SetScoring) -> tuple[int, Rule]:
    positions = {name: position for position, name in POSITION_NAMES.items()}
    if unknown := sorted(set(one.by_position or {}) - positions.keys()):
        raise ValueError(f"no position is named {unknown[0]!r}")
    return stat_id(one.category), Rule(
        points=one.points,
        overrides={
            positions[position]: points
            for position, points in (one.by_position or {}).items()
        },
    )


def _once[K, V](entries: Iterable[tuple[K, V]], what: str) -> dict[K, V]:
    keyed: dict[K, V] = {}
    for key, value in entries:
        if key in keyed:
            raise ValueError(f"{what} {key} is set more than once")
        keyed[key] = value
    return keyed


def build_server(
    connect: Callable[[], EspnHttpClient] = open_connection,
    site: Callable[[], httpx.AsyncClient] = open_site_client,
) -> MCPServer:
    server = Server(
        name="fantasy-tools",
        version=version("fantasy-tools-mcp"),
        anticipated=(ValueError, EspnTransportError, NotConfigured),
    )
    espn = connect()
    games = site()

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
            position = POSITIONS.get(player.default_position_id)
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

        Once a game has kicked off since the draft, the board is refused
        rather than rebuilt: ESPN's season projection then stops counting the
        weeks behind it, and keeps no copy of the figures the draft ran on.
        """
        league = await league_of(installation)
        _refuse_unsupported(league)
        schedule = await read_draft_schedule(
            espn, season=installation.season, league_id=installation.league_id
        )
        if schedule.drafted:
            if schedule.date is None:
                raise ValueError(
                    "the draft carries no date, so whether the season projection "
                    "still holds the figures it ran on is unknown"
                )
            nfl = await read_nfl_season_schedule(espn, season=installation.season)
            now = datetime.now(UTC)
            if any(
                game.kickoff is not None and schedule.date < game.kickoff <= now
                for game in nfl.games.values()
            ):
                raise ValueError(
                    "a game has kicked off since the draft, and ESPN's season "
                    "projection no longer holds the figures the draft's board "
                    "was built from, so the board cannot be rebuilt"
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

    async def players_by_id(
        installation: Installation, wanted: Sequence[int], *, scoring_period: int
    ) -> dict[int, Player]:
        """The pool entry for each of these ids, refusing any ESPN does not
        know: an answer without him is an answer about a different decision.

        An empty id set reaches ESPN as a filter naming nobody and no bound,
        which is the whole pool rather than nothing.
        """
        if not wanted:
            return {}
        read = await read_players(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            scoring_period=scoring_period,
            player_ids=wanted,
        )
        found = {player.player_id: player for player in read.players}
        missing = [player_id for player_id in wanted if player_id not in found]
        if missing:
            raise ValueError(f"ESPN knows no player with id {missing}")
        return found

    async def named_against_schedule(
        installation: Installation, players: Iterable[Player]
    ) -> dict[int, NamedPlayer]:
        return _named_all(
            players, await read_nfl_season_schedule(espn, season=installation.season)
        )

    async def named_as_read(
        installation: Installation, wanted: Sequence[int]
    ) -> dict[int, NamedPlayer]:
        """Each of these ids ESPN knows, named in one read, and nothing for
        one it does not."""
        if not wanted:
            return {}
        league = await league_of(installation)
        read = await read_players(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            scoring_period=_period(league),
            player_ids=wanted,
        )
        return await named_against_schedule(installation, read.players)

    async def pickups_of(
        installation: Installation, answer: Answer
    ) -> tuple[SimulatedPickup, ...]:
        found = answer.result["pickups"]
        named = await named_as_read(
            installation,
            sorted({p for one in found for p in (one["player"], *one["dropped"])}),
        )
        return tuple(
            SimulatedPickup(
                **vars(named[one["player"]]),
                team_id=one["team"],
                before=None
                if one["before"] is None
                else datetime.fromtimestamp(one["before"], UTC),
                share=one["share"],
                dropped=tuple(named[p] for p in one["dropped"] if p in named),
                uses_injured_reserve=one["reserve"],
            )
            for one in found
            if one["player"] in named
        )

    async def roster_reads(
        installation: Installation, team_id: int | None = None
    ) -> tuple[League, Roster, NflSeasonSchedule]:
        """Everything a decision about one roster is taken against, yours
        unless another team is named."""
        league = await league_of(installation)
        roster = await read_roster(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            team_id=installation.team_id if team_id is None else team_id,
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
        """One roster as a lineup decision needs it, against the period in play.

        The kickoff each lock is read from comes from the NFL schedule, which
        no agent-facing read publishes, and the projection is the weekly one
        ESPN attaches to the roster for this period rather than the season
        figure beside it.
        """
        names = league.roster.lineup_slot_names
        period = league.current_scoring_period
        now = datetime.now(UTC)
        return LineupReads(
            slot_names=names,
            slot_ids={
                slot_name(names, slot): slot
                for slot in league.roster.lineup_slot_counts
            },
            starting=league.roster.starting_slot_counts,
            players=tuple(
                one
                for one in _candidates(roster, schedule, scoring_period=period, now=now)
                if one.slot != INJURED_RESERVE_SLOT
            ),
            named_players=_named_all(
                (entry.player for entry in roster.entries), schedule
            ),
            over_limit=tuple(
                excess.position
                for excess in positions_over(
                    _by_position(roster), _position_limits(league)
                )
            ),
        )

    async def lineup_of(installation: Installation) -> LineupReads:
        return lineup_reads(*await roster_reads(installation))

    async def meeting_of(
        installation: Installation, league: League, team_id: int
    ) -> tuple[LeagueSchedule, MatchupSide, MatchupSide]:
        """The schedule, the team's side of the matchup in progress, and its
        opponent's."""
        schedule = await read_league_schedule(
            espn, season=installation.season, league_id=installation.league_id
        )
        pairing = schedule.pairing(team_id)
        if pairing is None:
            raise ValueError(
                f"team {team_id} has no opponent in week {_period(league)}"
            )
        return schedule, *pairing

    async def simulated(
        installation: Installation,
        schedule: LeagueSchedule,
        starting: Mapping[int, int],
        side: Side,
        opponent: Side,
        *,
        search: bool = False,
    ) -> Answer:
        question = Question(
            season=installation.season,
            league_id=installation.league_id,
            period=schedule.current_matchup_period,
            seats=starting,
            side=side,
            opponent=opponent,
            search=search,
        )
        try:
            return await asyncio.to_thread(
                lineup_runner.ask, question, seconds=SIMULATION_SECONDS
            )
        except (sqlite3.Error, UnknownSchema) as failure:
            raise ValueError("the simulated games cannot be read") from failure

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
        found = await players_by_id(installation, wanted, scoring_period=period)
        now = datetime.now(UTC)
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
                    game=player_game(
                        schedule,
                        found[player_id],
                        scoring_period=period,
                        locked=found[player_id].roster_locked,
                    ),
                    position=POSITIONS.get(found[player_id].default_position_id),
                )
                for player_id in wanted
            ),
            additions=tuple(
                _bench_candidate(
                    schedule,
                    player,
                    season=installation.season,
                    scoring_period=period,
                    now=now,
                )
                for player in (found[player_id] for player_id in wanted)
                if player.on_team_id != installation.team_id
            ),
            named_players={
                **lineup.named_players,
                **_named_all(found.values(), schedule),
            },
            by_position=_by_position(roster),
            position_limits=_position_limits(league),
        )

    async def weekly_projections(
        installation: Installation, periods: Iterable[int], player_ids: Sequence[int]
    ) -> list[PlayerRead]:
        # A read carries one scoring period's projections.
        return await asyncio.gather(
            *(
                read_players(
                    espn,
                    season=installation.season,
                    league_id=installation.league_id,
                    scoring_period=period,
                    player_ids=player_ids,
                )
                for period in periods
            )
        )

    async def season_scored(
        installation: Installation,
        league: League,
        schedule: NflSeasonSchedule,
        rosters: Sequence[Roster],
        weeks: Sequence[PlayerRead],
        *,
        unrostered: Sequence[Player] = (),
        now: datetime,
    ) -> dict[int, RosterPlayer]:
        """Both currencies a roster is scored in, week by week, for the players
        these teams hold and those `unrostered`.

        A bye scores nothing however ESPN projects it, since it projects a
        defence in its bye. A player with no projected week still occupies a
        roster place, so he is kept and scores nothing. A hurt player's adjusted
        points in a week ESPN pulled are those it projected before, for the
        chance he is back.
        """
        season = installation.season
        current = _period(league)
        players = [
            *(entry.player for roster in rosters for entry in roster.entries),
            *unrostered,
        ]
        periods = [read.scoring_period for read in weeks]
        health = roster_health(
            rosters,
            await read_season_projections(
                espn,
                season=season,
                weeks=[current],
                player_ids=[player.player_id for player in players],
            ),
            unrostered=unrostered,
            schedule=schedule,
            season=season,
            period=current,
            now=now,
        )
        earlier = lines_before_pulled(
            players,
            health=health,
            season=season,
            weeks=periods,
            rules=league_scoring(league.scoring_rules),
        )
        projected: dict[int, dict[int, float]] = {}
        for read in weeks:
            period = read.scoring_period
            for player in read.players:
                line = player.pregame_projection(season=season, scoring_period=period)
                if (
                    line is None
                    or line.points is None
                    or schedule.team_week(player.pro_team_id, period).kind
                    is TeamWeekKind.BYE
                ):
                    continue
                projected.setdefault(player.player_id, {})[period] = line.points
        scored = {}
        for player in players:
            position = POSITIONS.get(player.default_position_id)
            raw = {} if position is None else projected.get(player.player_id, {})
            his = health.get(player.player_id)
            misses = (
                {}
                if his is None
                else miss_chances(
                    schedule, player, his, periods, current=current, now=now
                )
            )
            lines = dict(raw)
            for week in misses:
                before = earlier.get((player.player_id, week))
                if before is not None and pulled(raw.get(week), before.points):
                    lines[week] = before.points
            scored[player.player_id] = RosterPlayer(
                player_id=player.player_id,
                eligible_slots=frozenset(player.eligible_slots),
                adjusted_points={
                    week: points * (1.0 - misses.get(week, 0.0))
                    for week, points in lines.items()
                },
                raw_points=raw,
                misses=misses,
            )
        return scored

    async def trade_of(
        installation: Installation, sides: Sequence[ProposedSide]
    ) -> TradeReads:
        """Both rosters a trade changes, and where each player it names is now.

        Every team's roster is read, because who holds a player is what makes
        one side's send legal and the other's addition an ordinary acquisition
        rather than the trade itself. A player no roster holds is read from the
        pool instead, and an id ESPN does not know is refused.

        A trade locks on ESPN's own trade flag, which it reports separately
        from the roster one a drop reads and the lineup one beside them both,
        so the flag carried for each player here is the one for the move this
        trade makes of him.
        """
        read = await league_reads(installation, weeks=None)
        league, schedule, period = read.league, read.schedule, read.period
        rosters, teams, coverage = read.rosters, read.teams, read.coverage
        for side in sides:
            if side.team_id not in teams:
                raise ValueError(
                    f"this league fields no team {side.team_id}; it fields "
                    + ", ".join(str(team_id) for team_id in sorted(teams))
                )
        held = {
            entry.player.player_id: (roster.team_id, entry.player)
            for roster in rosters
            for entry in roster.entries
        }
        exchanged = {player_id for side in sides for player_id in side.sends}
        wanted = sorted(
            {
                player_id
                for side in sides
                for player_id in (*side.sends, *side.drops, *side.adds)
            }
        )
        # A send arrives on the other side and an addition on this one. A drop
        # arrives nowhere.
        received = sorted(
            {player_id for side in sides for player_id in (*side.sends, *side.adds)}
        )
        unheld = [player_id for player_id in wanted if player_id not in held]
        found = await players_by_id(installation, unheld, scoring_period=period)
        rostered = {
            player.player_id: player
            for reads in teams.values()
            for player in reads.players
        }

        def fact(player_id: int) -> TradedPlayer:
            team_id, player = (
                held[player_id] if player_id in held else (None, found[player_id])
            )
            return TradedPlayer(
                player_id=player_id,
                held_by=team_id,
                game=player_game(
                    schedule,
                    player,
                    scoring_period=period,
                    locked=(
                        player.trade_locked
                        if player_id in exchanged
                        else player.roster_locked
                    ),
                ),
            )

        covering = {
            player.player_id: player
            for players in coverage.teams.values()
            for player in players
        }
        trading = [
            roster
            for roster in rosters
            if roster.team_id in {side.team_id for side in sides}
        ]
        season_periods = coverage.periods[1:]
        season_weeks = await weekly_projections(
            installation,
            season_periods,
            sorted(
                found.keys()
                | {
                    entry.player.player_id
                    for roster in trading
                    for entry in roster.entries
                }
            ),
        )
        season = await season_scored(
            installation,
            league,
            schedule,
            trading,
            season_weeks,
            unrostered=list(found.values()),
            now=coverage.now,
        )
        return TradeReads(
            teams=teams,
            starting=league.roster.starting_slot_counts,
            capacity=league.roster.roster_capacity,
            position_limits=_position_limits(league),
            review=timedelta(hours=league.trade.review_window_hours),
            trades_close=league.trade.deadline,
            coverage=coverage,
            horizon=Horizon(
                periods=coverage.periods,
                current_period=period,
                required=coverage.required,
                arriving=tuple(
                    arriving
                    for arriving in (
                        replace(covering[player_id], slot=BENCH_SLOT)
                        if player_id in covering
                        else _coverage_player(
                            found[player_id],
                            schedule,
                            slot=BENCH_SLOT,
                            periods=coverage.periods,
                            current_period=period,
                            now=coverage.now,
                        )
                        for player_id in received
                        if player_id in covering or player_id in found
                    )
                    if arriving is not None
                ),
            ),
            season_rosters={
                roster.team_id: tuple(
                    season[entry.player.player_id] for entry in roster.entries
                )
                for roster in trading
            },
            season_arrivals=tuple(
                season[player_id] for player_id in received if player_id in season
            ),
            season_periods=season_periods,
            named=tuple(fact(player_id) for player_id in wanted),
            arrivals=tuple(
                replace(rostered[player_id], slot=BENCH_SLOT)
                if player_id in rostered
                else _bench_candidate(
                    schedule,
                    found[player_id],
                    season=installation.season,
                    scoring_period=period,
                    now=coverage.now,
                )
                # A side sending a player it holds on injured reserve is
                # refused rather than priced, so nothing is built for him.
                for player_id in received
                if player_id in rostered or player_id in found
            ),
            named_players={
                **coverage.named_players,
                **_named_all(found.values(), schedule),
            },
            nfl=schedule,
            figures={
                **_roster_figures(rosters),
                **{
                    player_id: _pool_figures(
                        player, season=installation.season, week=period
                    )
                    for player_id, player in found.items()
                },
            },
        )

    async def trade_chances(
        installation: Installation,
        reads: TradeReads,
        outcomes: Sequence[TeamOutcome],
    ) -> dict[int, TradeWinChanceRow | None]:
        """Each side's chance of winning this week's matchup before the trade
        and after it."""
        traded = {outcome.team_id: outcome for outcome in outcomes}
        try:
            schedule = await read_league_schedule(
                espn, season=installation.season, league_id=installation.league_id
            )
        except EspnTransportError:
            return dict.fromkeys(traded)
        week, starting, figures = (
            reads.horizon.current_period,
            reads.starting,
            reads.figures,
        )
        now = reads.coverage.now

        def lineups(team_id: int) -> tuple[tuple[int, ...], tuple[int, ...] | None]:
            outcome = traded.get(team_id)
            if outcome is None:
                return fixed[team_id], fixed[team_id]
            after = (
                None if outcome.lineup is None else _started(outcome.lineup, starting)
            )
            return _started(outcome.current, starting), after

        meetings = {
            team_id: meeting[1].team_id
            for team_id in traded
            if (meeting := schedule.meeting(team_id, scoring_period=week)) is not None
        }
        fixed = {
            team_id: _started(
                fix_obvious_faults(
                    reads.teams[team_id].players, starting_slots=starting, now=now
                ),
                starting,
            )
            for team_id in meetings.values()
            if team_id not in traded
        }
        fielded = {
            player_id
            for team_id in {*meetings, *meetings.values()}
            for lineup in lineups(team_id)
            for player_id in lineup or ()
        }
        try:
            played = await read_games_played(
                games, _week_games(fielded, figures, reads.nfl, week=week), now=now
            )
        except EspnTransportError:
            played = {}

        def chance(
            side: tuple[int, ...] | None, opponent: tuple[int, ...] | None
        ) -> float | None:
            if side is None or opponent is None:
                return None
            ours = _starters(side, figures, reads.nfl, played, week=week, now=now)
            theirs = _starters(opponent, figures, reads.nfl, played, week=week, now=now)
            if ours is None or theirs is None:
                return None
            return _summed_chance(ours, theirs)

        rows: dict[int, TradeWinChanceRow | None] = {}
        for team_id in traded:
            opponent_id = meetings.get(team_id)
            if opponent_id is None:
                rows[team_id] = None
                continue
            (own_before, own_after) = lineups(team_id)
            (their_before, their_after) = lineups(opponent_id)
            rows[team_id] = TradeWinChanceRow(
                opponent_team_id=opponent_id,
                before=chance(own_before, their_before),
                after=chance(own_after, their_after),
                formula_version=WIN_CHANCE_FORMULA_VERSION,
            )
        return rows

    async def league_reads(
        installation: Installation, *, weeks: int | None
    ) -> LeagueReads:
        league = await league_of(installation)
        period = _period(league)
        rosters = await read_rosters(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            scoring_period=period,
        )
        schedule = await read_nfl_season_schedule(espn, season=installation.season)
        return LeagueReads(
            league=league,
            schedule=schedule,
            period=period,
            rosters=tuple(rosters),
            teams={
                roster.team_id: lineup_reads(league, roster, schedule)
                for roster in rosters
            },
            coverage=_coverage_of(
                league, rosters, schedule, weeks=weeks, now=datetime.now(UTC)
            ),
        )

    async def search_of(installation: Installation, *, weeks: int) -> SearchReads:
        """Every roster in the league, as a trade search needs them.

        Nothing is read from the pool: every player a package can move is held
        by somebody already.
        """
        read = await league_reads(installation, weeks=weeks)
        league, schedule, period = read.league, read.schedule, read.period
        rosters, teams, coverage = read.rosters, read.teams, read.coverage
        return SearchReads(
            teams=teams,
            games={
                roster.team_id: {
                    entry.player.player_id: player_game(
                        schedule,
                        entry.player,
                        scoring_period=period,
                        locked=entry.player.trade_locked,
                    )
                    for entry in roster.entries
                    if entry.lineup_slot_id != INJURED_RESERVE_SLOT
                }
                for roster in rosters
            },
            starting=league.roster.starting_slot_counts,
            capacity=league.roster.roster_capacity,
            position_limits=_position_limits(league),
            review=timedelta(hours=league.trade.review_window_hours),
            trades_close=league.trade.deadline,
            arrivals=tuple(
                replace(player, slot=BENCH_SLOT)
                for reads in teams.values()
                for player in reads.players
            ),
            coverage=coverage,
            horizon=Horizon(
                periods=coverage.periods,
                current_period=period,
                required=coverage.required,
                arriving=tuple(
                    replace(player, slot=BENCH_SLOT)
                    for players in coverage.teams.values()
                    for player in players
                ),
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

    async def coverage_reads(
        installation: Installation, *, weeks: int
    ) -> CoverageReads:
        league = await league_of(installation)
        rosters = await read_rosters(
            espn, season=installation.season, league_id=installation.league_id
        )
        schedule = await read_nfl_season_schedule(espn, season=installation.season)
        return _coverage_of(
            league, rosters, schedule, weeks=weeks, now=datetime.now(UTC)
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
    ) -> tuple[DeviationRow, ...]:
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
        _, board, pool = await league_board(installation)
        wanted = installation.team_id if team_id is None else team_id
        named_players = await named_against_schedule(installation, pool)

        def entry_row(entry: BoardEntry) -> BoardEntryRow:
            return BoardEntryRow(
                **vars(named_players[entry.candidate.player_id]),
                rank=entry.rank,
                expected_points=entry.candidate.expected_points,
                draft_rank=entry.candidate.draft_rank,
                value=entry.value,
            )

        return tuple(
            DeviationRow(
                overall_pick_number=deviation.overall_pick_number,
                taken=None if deviation.taken is None else entry_row(deviation.taken),
                best_available=entry_row(deviation.best_available),
                value_forgone=deviation.value_forgone,
            )
            for deviation in build_deviation_log(
                board, await picks_of(installation), team_id=wanted
            )
        )

    @server.tool()
    async def fantasy_rank_rosters() -> RosterRankingRow:
        """Rank every team in the league by its best starting lineup in each
        week left in the league's season, added up over those weeks.

        Only starters score, so a roster is worth its lineup rather than its
        players and a third elite runner who fills no third slot is worth what
        the bench is worth. Each week is solved on its own, so a starter's bye
        or a week ESPN expects him to miss is filled by whoever would start in
        his place. Replacement level cancels between whole teams and stays out.

        The weeks run from the one the league is on to its final scoring
        period. `starters` is everyone who starts at least one of them, with
        how many and what he scores in them.

        `adjusted` ranks on each player's points if he plays times the chance
        he does, from his injury news and, in later weeks, how long such
        absences last, and `raw` on ESPN's projections as published. Both come
        back because the first shares its inputs with the decisions being ranked
        and the second does not, and `disagreements` is where the two place a
        team differently.

        A player ESPN projects in no remaining week scores nothing rather than
        being left out, since he still occupies a place on the roster.
        """
        installation = read_installation()
        league = await league_of(installation)
        periods = range(_period(league), league.final_scoring_period + 1)
        if not periods:
            raise ValueError(
                "the league's season is over, so no week is left to rank rosters on"
            )
        rosters = await read_rosters(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            scoring_period=league.current_scoring_period,
        )
        held = sorted(
            {entry.player.player_id for roster in rosters for entry in roster.entries}
        )
        schedule = await read_nfl_season_schedule(espn, season=installation.season)
        weeks = await weekly_projections(installation, periods, held)
        named_players = _named_all(weeks[0].players, schedule)

        def standing_rows(standings: Sequence[Standing]) -> tuple[StandingRow, ...]:
            return tuple(
                StandingRow(
                    team_id=standing.team_id,
                    lineup=LineupValueRow(
                        starters=tuple(
                            StarterRow(
                                **vars(named_players[start.player_id]),
                                weeks=start.weeks,
                                points=start.points,
                            )
                            for start in standing.lineup.starters
                        ),
                        starting_points=standing.lineup.starting_points,
                        bench_points=standing.lineup.bench_points,
                        points=standing.lineup.points,
                    ),
                    gap_to_leader=standing.gap_to_leader,
                )
                for standing in standings
            )

        scored = await season_scored(
            installation, league, schedule, rosters, weeks, now=datetime.now(UTC)
        )
        ranking = rank_rosters(
            {
                roster.team_id: [
                    scored[entry.player.player_id] for entry in roster.entries
                ]
                for roster in rosters
            },
            starting_slots=league.roster.starting_slot_counts,
        )
        return RosterRankingRow(
            adjusted=standing_rows(ranking.adjusted),
            raw=standing_rows(ranking.raw),
            disagreements=ranking.disagreements,
        )

    @server.tool()
    async def fantasy_validate_lineup_change(
        placements: Annotated[
            Sequence[SlotPlacement],
            Field(
                description=(
                    "The whole proposed lineup: every started player with the"
                    " `slot` he is to start in, named as"
                    " `espn_get_league_settings` and `espn_get_roster` name it."
                    " A rostered player left out is benched, so a lineup passed"
                    " in part benches everyone it omits. A seat with a null"
                    " `player_id` is one nobody starts. While the roster holds"
                    " more of a position than the league allows, ESPN refuses"
                    " every change that moves somebody until drops there, or a"
                    " move into injured reserve, bring it back within, and"
                    " `over_position_limit` names the position."
                ),
            ),
        ],
    ) -> LineupCheck:
        """Whether your roster can be set to `placements` from where it stands.

        Your roster, this league's starting slots, each player's eligibility,
        and the kickoff his lock is read from are all read here, against the
        scoring period in progress. A player on injured reserve is left out:
        `espn_move_players` moves him, where a lineup change does not.

        `legal` is false where any problem is named. A player kept in the
        starting slot he holds is not moved, so neither his eligibility for it
        nor his lock is checked.

        `moves` is what the proposal changes, a null slot being the bench, and
        `deadline` is when those moves have to be made by: the earliest lock
        still ahead among the players moved, with the ones already locked named
        beside it. While any moved player's kickoff is unpublished the instant
        is an upper bound and he is named under `unscheduled`. A proposal that
        moves nobody has no moves and no deadline.

        `vacant` names each seat the proposal leaves empty. The platform
        accepts that, so it is a fact about the lineup rather than a problem.

        A lineup naming a slot this league does not field is refused rather
        than answered.
        """
        installation = read_installation()
        reads = await lineup_of(installation)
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
            over_limit=reads.over_limit,
        )
        unrostered = sorted(
            {
                problem.player_id
                for problem in checked.problems
                if problem.player_id is not None
                and problem.player_id not in reads.named_players
            }
        )
        named_players = {
            **reads.named_players,
            **await named_as_read(installation, unrostered),
        }
        return LineupCheck(
            legal=checked.legal,
            problems=tuple(
                LineupProblemRow(
                    fault=problem.fault.value,
                    slot=reads.named_or_none(problem.slot),
                    **_problem_fields(
                        named_players, problem.player_id, problem.position
                    ),
                )
                for problem in checked.problems
            ),
            moves=_move_rows(reads, reads.named_players, checked.moves),
            deadline=_deadline_row(reads.named_players, checked.deadline),
            vacant=tuple(reads.named(slot) for slot in checked.vacant),
        )

    @server.tool()
    async def fantasy_optimize_current_lineup() -> LineupOptimum:
        """The highest-projected legal lineup your roster can still be set to.

        Scored on ESPN's projection alone, for the period in progress. A
        player scores zero and is benched where ESPN publishes no
        projection, his club has no game, or ESPN designates him out, on
        injured reserve, or suspended, as `ruled_out` names; questionable and
        doubtful rule nobody out.

        A player whose game has started stays where he is, so
        `recommended_points`, `current_points` and `recommended_gain` cover
        the open seats and `total_points` every seat. `changes` is what to do,
        empty where nothing is; a change worth no points can still keep a seat
        swappable for longer.

        `fantasy_search_lineup` finds the lineup likeliest to win this week's
        matchup.
        """
        reads = await lineup_of(read_installation())
        return _optimum_row(
            reads,
            optimize_current_lineup(
                reads.players, starting_slots=reads.starting, now=datetime.now(UTC)
            ),
        )

    @server.tool()
    async def fantasy_search_lineup() -> LineupSearch:
        """Who to start of your players who lock next, for the best chance to win
        this week's matchup.

        Every choice your open seats allow at the next kickoff that locks one of
        your players is tried on the same simulated NFL games the matchup page
        uses, which go on from where each game stands. Later kickoffs are left
        open in all of them. `win_chance` is for `expected`, the choice with the
        most expected points counting the chance that each player sits and who
        could then replace him, which can leave out the highest projected.
        `likeliest_win_chance` is for `likeliest`, the best choice found. Each is
        a whole lineup around its choice. Only the players who lock at
        `decided_before` are settled by this search, and the rest are the
        highest projected as things stand. `points_given_up` is how far
        `likeliest` falls below the highest-projected lineup. `error` and
        `gain_error` are one standard error, from the number of runs alone. A
        `gain` under about twice its error cannot be told from none.

        In the simulation both teams set their lineups at each kickoff by
        expected points, knowing who plays in the games about to start and only
        the chance of it in later ones. A starter who may not play, or turns out
        not to, can be covered from the bench or by adding a free agent still to
        play, where the roster has an open place, an injured reserve slot for a
        player ruled out, or somebody worth less to drop who has not locked.
        `pickups` are the ones a team makes, each with the `share` of the
        simulated weeks it happens in, the kickoff it is made before, and who is
        `dropped`. One of yours before the next kickoff with a high share says
        that adding cover now is worth more than waiting. They are what the
        chance assumes, not moves that have been made, and no waiver claims are
        among them.

        A player in doubt whose projection ESPN withdrew counts zero in
        projected points, but `likeliest` can start him, on what ESPN projected
        before, for the games where he plays.

        `simulation` says what this rests on: each game under way with the last
        play counted, and any scoring left out. Where there is no chance to
        give, the call fails and says why.
        """
        installation = read_installation()
        league, roster, nfl = await roster_reads(installation)
        schedule, _, other = await meeting_of(installation, league, roster.team_id)
        theirs = await read_roster(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            team_id=other.team_id,
            scoring_period=league.current_scoring_period,
        )
        reads = lineup_reads(league, roster, nfl)
        now = datetime.now(UTC)
        points = optimize_current_lineup(
            reads.players, starting_slots=reads.starting, now=now
        )
        answer = await simulated(
            installation,
            schedule,
            reads.starting,
            _side(
                roster.team_id,
                reads.players,
                reads.starting,
                # As in the highest-projected lineup.
                never_ruled_out=True,
                now=now,
            ),
            _side(
                other.team_id,
                _candidates(
                    theirs, nfl, scoring_period=league.current_scoring_period, now=now
                ),
                reads.starting,
                now=now,
            ),
            search=True,
        )
        found = answer.result["likeliest"]
        compared = compare_lineup_scenarios(
            reads.players,
            [
                Scenario(
                    name=name,
                    require=frozenset(answer.result[name]["starters"]),
                    without=frozenset(answer.result[name]["benched"]),
                )
                for name in ("planned", "likeliest")
            ],
            starting_slots=reads.starting,
            now=now,
        )
        expected, likeliest = (one.lineup for one in compared.scenarios)
        assert expected is not None and likeliest is not None
        return LineupSearch(
            opponent_team_id=other.team_id,
            win_chance=_rounded(answer.result["win_chance"], 4),
            error=_rounded_error(answer.result["error"]),
            likeliest_win_chance=_rounded(found["win_chance"], 4),
            gain=round(found["gain"], 4),
            gain_error=_rounded_error(found["error"]),
            points_given_up=points.total_points - likeliest.total_points,
            expected=_optimum_row(reads, expected),
            likeliest=_optimum_row(reads, likeliest),
            decided_before=None
            if answer.result["before"] is None
            else datetime.fromtimestamp(answer.result["before"], UTC),
            tried=answer.result["tried"],
            pickups=await pickups_of(installation, answer),
            simulation=_simulated(answer),
        )

    @server.tool()
    async def fantasy_compare_lineup_scenarios(
        scenarios: Annotated[
            Sequence[LineupScenario],
            Field(
                description=(
                    "At least one, each with a `name` and ESPN player ids from"
                    " your roster. `without` holds players out, which prices a"
                    " starter who may not play and finds his fallback. `require`"
                    " must start them, which prices the owner's own choice and is"
                    " how a player scoring zero, one ESPN publishes no projection"
                    " for or has ruled out, is started at all; he is placed"
                    " wherever he fits best rather than in a named slot."
                ),
            ),
        ],
    ) -> ScenarioReport:
        """What each constraint on your lineup costs against the best one.

        `baseline` is what `fantasy_optimize_current_lineup` answers, from the
        same reads. Every scenario is that same optimization run again under a
        constraint, so each carries the best legal lineup meeting it and the
        `cost` of meeting it in projected points.

        Inside a scenario, `current_points` and `recommended_gain` count the
        seat of a player it holds `without` as already empty, so the gain is
        what filling that seat is worth rather than what losing him costs.
        `cost` is the second of those.

        Nothing here is ranked, since a scenario is a contingency as often as a
        choice: they come back in the order they were asked.

        A scenario no legal lineup can meet carries no lineup and no cost. That
        is an answer rather than a failure, and it means a player held out or
        required has already kicked off where he sits, or the required players
        cannot all be seated at once.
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

    async def week_solve(installation: Installation) -> _WeekSolve:
        """This week's best lineup from the roster and the pool, with each
        player in doubt held out at a chance of sitting of `SIT_THRESHOLD` or
        more."""
        season = installation.season
        league, roster, schedule = await roster_reads(installation)
        reads = lineup_reads(league, roster, schedule)
        period = _period(league)
        pool = await pool_of(installation, league)
        # The pool read carries this week's projection, which a roster entry
        # holds beside the player rather than on him.
        players = {entry.player.player_id: entry.player for entry in roster.entries} | {
            player.player_id: player for player in pool
        }
        now = datetime.now(UTC)

        listed = {
            candidate.player_id: candidate.projection for candidate in reads.players
        }

        def withdrawn(player: Player) -> bool:
            points = (
                listed[player.player_id]
                if player.player_id in listed
                else _projected_points(
                    player.pregame_projection(season=season, scoring_period=period)
                )
            )
            return not points or points <= 0

        # Only the roster and the players nobody holds can take a seat.
        seatable: list[tuple[Player, NflGame | None, datetime, bool, bool]] = []
        for player in players.values():
            if player.player_id not in listed and player.on_team_id:
                continue
            game = schedule.team_week(player.pro_team_id, period).game
            if game is None or game.kickoff is None or game.kickoff <= now:
                continue
            pulled = withdrawn(player)
            # Nobody can add a player ESPN does not project to start him.
            if pulled and player.player_id not in listed:
                continue
            last = last_game_before(player, schedule, week=period)
            missed = missed_game(player, last, season=season)
            seatable.append((player, last, game.kickoff, missed, pulled))
        week = (
            recorded_week(
                season=season,
                week=period,
                tagged=[
                    player.player_id
                    for player, *_ in seatable
                    if status_of(player.injury_status) != "ACTIVE"
                ],
                now=now,
            )
            if seatable
            else RecordedWeek()
        )

        chances: dict[int, tuple[float, str]] = {}
        withdrawn_lines: set[int] = set()
        for player, last, kickoff, missed, pulled in seatable:
            worked = coming_chance(
                player,
                last=last,
                kickoff=kickoff,
                missed=missed,
                pulled=pulled,
                week=week,
                schedule=schedule,
                period=period,
                now=now,
            )
            # One ESPN already rules out is kept out of the lineup by that, and
            # is no doubt to list.
            if worked is None or (
                worked[0] == 1.0
                and status_of(player.injury_status) in RULED_OUT_BY_ESPN
            ):
                continue
            chances[player.player_id] = worked
            if pulled:
                withdrawn_lines.add(player.player_id)
        found = find_week_targets(
            reads.players,
            [
                _bench_candidate(
                    schedule, player, season=season, scoring_period=period, now=now
                )
                for player in pool
                if not player.on_team_id
            ],
            # One with no line is never seated, so holding him out decides nothing.
            plays={
                player_id: chance < SIT_THRESHOLD
                for player_id, (chance, _) in chances.items()
                if player_id not in withdrawn_lines
            },
            starting_slots=reads.starting,
            now=now,
        )
        named_players = {**_named_all(pool, schedule), **reads.named_players}
        return _WeekSolve(
            league=league,
            roster=roster,
            schedule=schedule,
            reads=reads,
            period=period,
            pool=pool,
            players=players,
            chances=chances,
            withdrawn=frozenset(withdrawn_lines),
            found=found,
            named_players=named_players,
        )

    @server.tool()
    async def fantasy_find_week_targets() -> WeekTargets:
        """Who your team needs rostered for its best lineup this week, and who
        to fall back on for each player it cannot get.

        Read on ESPN's league-applied projection for the period in progress,
        over your roster and everyone nobody holds who is projected, not ruled
        out, and yet to kick off. These figures answer this week alone.

        `lineup` is the best lineup from your roster and those players
        together, its seats still open: a seat whose game has started is left
        out, though `total_points` counts it. `roster_only_points` is the best
        your roster reaches alone.

        `targets` are the lineup's players you do not hold, most valuable
        first. `adds` is the best total less the best total without him.
        `fallbacks` are his claim chain, each with the best total then; they
        assume every other target is had.

        `doubts` lists the players who may sit and matter here: those the
        lineup counts or would start if they played, and any starter of yours
        in doubt whose line ESPN withdrew. Each carries his `chance` of sitting
        and, as `basis`, the evidence it was worked from. One at 0.5 or more is
        held out whatever ESPN tags him, and `in_lineup` says whether the
        lineup counts him.
        """
        installation = read_installation()
        solve = await week_solve(installation)
        found, players, chances = solve.found, solve.players, solve.chances
        reads, named_players = solve.reads, solve.named_players

        def held(player_id: int) -> HeldBy:
            return _held_by(players[player_id], team_id=installation.team_id)

        in_lineup = {seat.player_id for seat in found.lineup}
        return WeekTargets(
            scoring_period=solve.period,
            total_points=found.total_points,
            roster_only_points=found.roster_only_points,
            lineup=tuple(
                TargetSeat(
                    **vars(named_players[seat.player_id]),
                    slot=reads.named(seat.slot),
                    projection=seat.projection,
                    held_by=held(seat.player_id),
                )
                for seat in found.lineup
                if not seat.locked
            ),
            targets=tuple(
                TargetPlayer(
                    **vars(named_players[target.player_id]),
                    held_by=held(target.player_id),
                    clears_at=(
                        players[target.player_id].waiver_clears_at
                        if held(target.player_id) == "waivers"
                        else None
                    ),
                    adds=target.adds,
                    fallbacks=tuple(
                        TargetFallback(
                            **vars(named_players[fallback.player_id]),
                            held_by=held(fallback.player_id),
                            total_points=fallback.total_points,
                        )
                        for fallback in target.fallbacks
                    ),
                )
                for target in found.targets
            ),
            doubts=tuple(
                WeekDoubt(
                    **vars(named_players[player_id]),
                    held_by=held(player_id),
                    chance=chances[player_id][0],
                    basis=chances[player_id][1],
                    in_lineup=player_id in in_lineup,
                )
                for player_id in sorted(
                    (in_lineup & set(chances))
                    | set(found.would_start)
                    | (
                        solve.withdrawn & set(_set_lineup(solve.roster, reads.starting))
                    ),
                    key=lambda player_id: (-chances[player_id][0], player_id),
                )
            ),
        )

    @server.tool()
    async def fantasy_validate_transaction(
        add: Annotated[
            Sequence[int],
            Field(
                description=(
                    "ESPN player ids to add, as `espn_find_players` carries them."
                    " May be empty for a drop alone; an add alone is legal only"
                    " while the roster has a place free."
                ),
            ),
        ] = (),
        drop: Annotated[
            Sequence[int],
            Field(
                description=(
                    "ESPN player ids to drop, as `espn_get_roster` carries them."
                    " May be empty for an add alone. A position the roster would"
                    " hold more of than the league allows, injured reserve out,"
                    " is named under `over_position_limit`, and a drop at that"
                    " position in the same pair clears it."
                ),
            ),
        ] = (),
    ) -> TransactionCheckRow:
        """Whether this add/drop pair can be made from where your roster stands.

        Your roster, the places it carries, where each named player is now, and
        the kickoff his roster lock is read from are all read here, against the
        scoring period in progress. A roster move locks separately from a
        lineup change, so a player this reports as movable may still be locked
        out of your lineup.

        `legal` is false where any problem is named. `open_spots` is the places
        holding nobody now and `open_spots_after` the same count once this
        lands. A negative one is what `over_roster_limit` names, and its size
        is the drops the pair is still missing. Injured reserve is out of both:
        a player there is held without occupying a place, so dropping him opens
        none.

        `deadline` is when this has to be filed by, read over the players it
        adds and drops. A player already locked is named under `locked` rather
        than counted toward it.

        This is legality alone and says nothing about whether the pair is worth
        making; `fantasy_simulate_roster_change` prices it. A transaction
        naming a player ESPN does not know is refused, and so is one that adds
        and drops nobody.
        """
        installation = read_installation()
        reads = await transaction_of(installation, [*add, *drop])
        return _check_row(
            reads.named_players,
            validate_transaction(
                reads.named,
                RosterChange(name="", add=frozenset(add), drop=frozenset(drop)),
                rostered=len(reads.lineup.players),
                capacity=reads.capacity,
                by_position=reads.by_position,
                limits=reads.position_limits,
                now=datetime.now(UTC),
            ),
        )

    @server.tool()
    async def fantasy_simulate_roster_change(
        changes: Annotated[
            Sequence[ProposedChange],
            Field(
                description=(
                    "At least one, each a `name` with the ESPN player ids it"
                    " would `add` and `drop`, adding or dropping somebody. An add"
                    " with no drop is answered the same way, and comes back"
                    " illegal wherever the roster has no place free, or would hold"
                    " more of a position than the league allows."
                ),
            ),
        ],
    ) -> RosterChangeReport:
        """What each complete add/drop pair would leave your roster holding.

        A roster carries a fixed number of places, so what a pair is worth is
        the lineup it leaves against the lineup you have now.

        `current` is `fantasy_optimize_current_lineup`'s answer, which is
        taking no action. Each change carries `check`, exactly what
        `fantasy_validate_transaction` answers for it, and where that is legal
        the best lineup the resulting roster could be set to and the `gain`
        against acting not at all. The two lineups are compared on
        `total_points` rather than on the `recommended_points` inside them,
        which covers only the seats a decision can still reach and so different
        seats on each roster.

        A change's own `current_points` and `recommended_gain` are about
        setting its lineup once the transaction lands, with what you added on
        the bench, never about what the pair is worth, and can carry the
        opposite sign to `gain`.

        A change that is not legal carries its problems and no lineup. Nothing
        here is ranked. This prices the lineup effect alone, not what a pair
        does to bye and absence coverage.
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
            by_position=reads.by_position,
            limits=reads.position_limits,
            now=datetime.now(UTC),
        )
        return RosterChangeReport(
            current=_optimum_row(reads.lineup, simulated.current),
            changes=tuple(
                ChangeOutcomeRow(
                    name=outcome.name,
                    check=_check_row(reads.named_players, outcome.check),
                    lineup=(
                        None
                        if outcome.lineup is None
                        else _optimum_row(
                            reads.lineup, outcome.lineup, reads.named_players
                        )
                    ),
                    gain=outcome.gain,
                )
                for outcome in simulated.changes
            ),
        )

    @server.tool()
    async def fantasy_calculate_roster_surplus(
        team_id: TeamId = None,
    ) -> RosterSurplusReport:
        """What each player on a roster is worth to the lineup holding him.

        Only the lineup scores, so what a player is worth to a team is the seat
        he takes rather than the figure ESPN publishes beside his name: a third
        runner behind two better ones fills no slot the league seats, and
        giving him up costs the lineup nothing. `cost` is what the best lineup
        loses without him, solved again for each player on the roster, and the
        players it costs least are the surplus a trade can be built from.

        Zero is a player the roster does not miss, somebody left filling the
        seat he would have taken. Negative is a seat worth more to somebody
        else, which is what a locked player holding one costs the roster around
        him.

        `lineup` is `fantasy_optimize_current_lineup`'s answer for this roster,
        which every cost is measured against. Nothing here is ranked. Injured
        reserve is out, a player there filling no seat.

        This prices what parting with each player costs the lineup this period.
        What his depth is worth against a bye or an absence is a separate
        question, which `fantasy_calculate_coverage_horizon` answers.
        """
        installation = read_installation()
        league, roster, schedule = await roster_reads(installation, team_id)
        reads = lineup_reads(league, roster, schedule)
        surplus = calculate_roster_surplus(
            reads.players, starting_slots=reads.starting, now=datetime.now(UTC)
        )
        return RosterSurplusReport(
            team_id=roster.team_id,
            lineup=_optimum_row(reads, surplus.lineup),
            players=tuple(
                PlayerCostRow(
                    **vars(reads.named_players[player.player_id]), cost=player.cost
                )
                for player in surplus.players
            ),
        )

    @server.tool()
    async def fantasy_evaluate_trade(
        sides: Annotated[
            Sequence[ProposedSide],
            Field(
                description=(
                    "Exactly two, each naming a `team_id`, ESPN's own, and what"
                    " it gives up: `sends` to the other side, `drops` to make"
                    " room, and `adds` taken from outside the trade to fill a"
                    " place the exchange leaves open, all by ESPN player id."
                    " Either side may be yours, and neither has to be. A player a"
                    " side holds on injured reserve is refused. A side the trade"
                    " leaves holding more of a position than the league allows,"
                    " injured reserve out, is named under `over_position_limit`:"
                    " ESPN refuses that side's offer or its acceptance, and a drop"
                    " at that position clears it."
                ),
            ),
        ],
    ) -> TradeReport:
        """What one trade would leave both rosters holding.

        `current` is the best lineup a side can set now, `lineup` the best the
        resulting roster could be set to this period, and `gain` the second
        against the first on `total_points`. The `current_points` and
        `recommended_gain` inside `lineup` are about setting it once the trade
        lands, never what the trade is worth.

        A `not_held`, `not_available` or `named_twice` problem leaves no
        `lineup`, `gain`, `season` or `coverage`; under any other, every figure
        is answered, so a package can be weighed before its drop is chosen.
        `deadline` is the last moment an acceptance lands this period.

        `held_by_kickoff` names exchanged players whose game starts before the
        review of a trade accepted now would end. Such a trade lands after this
        period's games, so its `lineup` is `current` and its `gain` zero.

        `win_chance` is this week's matchup `before` and `after`, against the
        opponent's set lineup with its obvious faults fixed.

        `season` sums every later week, `adjusted` discounting for games
        missed. `coverage` lists the weeks and positions where the trade
        changes how many players a side could legally start.
        """
        installation = read_installation()
        reads = await trade_of(installation, sides)
        evaluated = evaluate_trade(
            [
                TradeTeam(
                    team_id=side.team_id,
                    players=reads.teams[side.team_id].players,
                    coverage=reads.coverage.teams[side.team_id],
                    season=reads.season_rosters[side.team_id],
                    sends=frozenset(side.sends),
                    drops=frozenset(side.drops),
                    adds=frozenset(side.adds),
                )
                for side in sides
            ],
            named=reads.named,
            arrivals=reads.arrivals,
            season_arrivals=reads.season_arrivals,
            season_periods=reads.season_periods,
            horizon=reads.horizon,
            starting_slots=reads.starting,
            capacity=reads.capacity,
            position_limits=reads.position_limits,
            review=reads.review,
            now=reads.coverage.now,
            trades_close=reads.trades_close,
        )
        chances = await trade_chances(installation, reads, evaluated.teams)
        return TradeReport(
            check=_trade_check_row(reads.named_players, evaluated.check),
            teams=tuple(
                TeamOutcomeRow(
                    team_id=outcome.team_id,
                    open_spots=outcome.open_spots,
                    open_spots_after=outcome.open_spots_after,
                    current=_optimum_row(reads.teams[outcome.team_id], outcome.current),
                    lineup=(
                        None
                        if outcome.lineup is None
                        else _optimum_row(
                            reads.teams[outcome.team_id],
                            outcome.lineup,
                            reads.named_players,
                        )
                    ),
                    gain=outcome.gain,
                    season=outcome.season,
                    win_chance=chances[outcome.team_id],
                    coverage=tuple(
                        CoverageChangeRow(
                            position=change.position.value,
                            scoring_period=change.scoring_period,
                            required=change.required,
                            before=change.before,
                            after=change.after,
                        )
                        for change in outcome.coverage
                    ),
                )
                for outcome in evaluated.teams
            ),
        )

    @server.tool()
    async def fantasy_calculate_win_chance(
        team_id: TeamId = None,
        starters: Annotated[
            Sequence[int] | None,
            Field(
                description=(
                    "Player ids from that team's roster to start. Omitted, its"
                    " best projected lineup is used, so name the lineup it has"
                    " set to judge that one. Taken as given: whether the league"
                    " would let that lineup be set is not checked."
                ),
            ),
        ] = None,
        opponent_starters: Annotated[
            Sequence[int] | None,
            Field(
                description="The same for its opponent, from the opponent's roster.",
            ),
        ] = None,
    ) -> WinChanceReport:
        """The chance a team wins the matchup it is playing this week, from the
        simulated NFL games the matchup page uses, which go on from where each
        game stands.

        Both teams set their lineups at each kickoff by expected points, knowing
        who plays in the games about to start and only the chance of it in later
        ones, which makes this the page's own figure. Named starters are kept in
        the lineup until their own kickoffs, and the seats they leave go by the
        same rule. A starter who may not play, or turns out not to, can be
        covered from the bench or by adding a free agent still to play.
        `pickups` are the ones a team makes, each with the `share` of the
        simulated weeks it happens in, the kickoff it is made before, and who is
        `dropped` for him. They are what the chance assumes, not moves that have
        been made.

        `projected_points` and `opponent_projected_points` are what each lineup
        scores on average, and `spread` is one standard deviation of the final
        margin. `error` is one standard error of `win_chance`, from the number
        of runs alone.

        `espn_win_probability` is ESPN's own figure, always for the lineups as
        they are set. ESPN builds it as though every starter has his best week
        at once, so it sits too close to even. Say which one is meant.

        `simulation` says what the chance rests on: each game under way with the
        last play counted, and any scoring left out. Where there is no chance,
        `no_win_chance` says why. A team with no opponent this week is refused.
        """
        installation = read_installation()
        team = installation.team_id if team_id is None else team_id
        league = await league_of(installation)
        week = _period(league)
        schedule, side, other = await meeting_of(installation, league, team)
        nfl = await read_nfl_season_schedule(espn, season=installation.season)
        now = datetime.now(UTC)

        async def side_of(one: int, named: Sequence[int] | None) -> Side:
            roster = await read_roster(
                espn,
                season=installation.season,
                league_id=installation.league_id,
                team_id=one,
                scoring_period=week,
            )
            held = {entry.player.player_id for entry in roster.entries}
            if named is not None and (
                len(set(named)) != len(named) or not set(named) <= held
            ):
                raise ValueError(
                    f"team {one} cannot start {list(named)}: a player is named"
                    f" twice or is not on its roster, {sorted(set(named) - held)}"
                )
            return _side(
                one,
                _candidates(roster, nfl, scoring_period=week, now=now),
                league.roster.starting_slot_counts,
                starters=named,
                now=now,
            )

        ours = await side_of(team, starters)
        theirs = await side_of(other.team_id, opponent_starters)
        answer, reason = None, None
        try:
            answer = await simulated(
                installation,
                schedule,
                league.roster.starting_slot_counts,
                ours,
                theirs,
            )
        except ValueError as failure:
            reason = str(failure)
        found = None if answer is None else answer.result
        scores = (None, None) if found is None else found["projected"]
        return WinChanceReport(
            matchup_period=schedule.current_matchup_period,
            week=week,
            team_id=team,
            opponent_team_id=other.team_id,
            projected_points=scores[0],
            opponent_projected_points=scores[1],
            espn_win_probability=side.win_probability,
            win_chance=None if found is None else _rounded(found["win_chance"], 4),
            error=None if found is None else _rounded_error(found["error"]),
            spread=None if found is None else found["spread"],
            no_win_chance=reason,
            pickups=() if answer is None else await pickups_of(installation, answer),
            simulation=None if answer is None else _simulated(answer),
        )

    async def refresh_season(installation: Installation) -> datetime:
        """Read through the recorder's writers, then take a single cutoff
        including any newer concurrent attempts accepted by the history."""
        public = EspnHttpClient(credentials=None)
        try:
            with closing(open_history()) as history:
                started = time.time()
                template = await read_template(public, public)
                keep(history, source=TEMPLATE, started_at=started, reading=template)
                if template.season != installation.season or template.failed:
                    raise ValueError(
                        "the NFL schedule and projections could not be refreshed for this season"
                    )
                for source, reader in (
                    (LEAGUE, read_bound_league),
                    (MATCHUPS, read_bound_matchups),
                ):
                    started = time.time()
                    reading = await reader(espn, installation)
                    keep(history, source=source, started_at=started, reading=reading)
                    if ROSTERS in reading.failed:
                        raise ValueError("the league's rosters could not be refreshed")
        finally:
            await public.aclose()
        return datetime.now(UTC)

    async def standing_of(
        installation: Installation, moment: datetime | None, joining: Iterable[int]
    ) -> _Standing:
        """The league as it stands, or as it stood at `moment`, whose recorded
        players then cover those in `joining` for every week."""
        if moment is None:
            league = await league_of(installation)
            _refuse_unplayable(league)
            where: dict[str, Any] = {
                "season": installation.season,
                "league_id": installation.league_id,
            }
            return _Standing(
                league=league,
                schedule=await read_league_schedule(espn, **where),
                teams=await read_teams(espn, **where),
                rosters=await read_rosters(
                    espn, **where, scoring_period=league.current_scoring_period
                ),
                pending=await read_pending_transactions(espn, **where),
                nfl=await read_nfl_season_schedule(espn, season=installation.season),
            )
        if moment > datetime.now(UTC):
            raise ValueError(f"`league_as_of` {moment.isoformat()} is yet to come")
        if not history_path().exists():
            raise ValueError("the recorder has kept nothing yet")
        with closing(open_history(readonly=True)) as history:
            return _recorded_standing(history, installation, moment, joining)

    async def season_reads(
        installation: Installation, standing: _Standing, given: Sequence[Overrides]
    ) -> SeasonReads:
        """What the season model plays these runs out from, with the players
        they bring in."""
        league, recorded = standing.league, standing.recorded
        season, current = installation.season, league.current_scoring_period
        every_week = played_out_weeks(standing.schedule)
        held = [entry.player for roster in standing.rosters for entry in roster.entries]
        joining = sorted(
            {
                player_id
                for overrides in given
                for player_id, _ in pickups(standing.rosters, overrides.rosters)
            }
        )
        figures: Sequence[Player]
        if recorded is None:
            figures, joining_reads = await asyncio.gather(
                read_season_projections(
                    espn,
                    season=season,
                    weeks=every_week,
                    player_ids=[*(player.player_id for player in held), *joining],
                ),
                weekly_projections(installation, [current] if joining else [], joining),
            )
            joined = tuple(player for read in joining_reads for player in read.players)
            now, at = datetime.now(UTC), None
        else:
            now, at = recorded.moment, recorded.at
            joined = tuple(
                recorded.players[one] for one in joining if one in recorded.players
            )
            figures = [*held, *joined]
        health = roster_health(
            standing.rosters,
            figures,
            unrostered=joined,
            schedule=standing.nfl,
            season=season,
            period=current,
            now=now,
            at=at,
        )
        before = lines_before_pulled(
            [*held, *joined],
            health=health,
            set_to_play={
                player_id
                for overrides in given
                for (player_id, _), plays in overrides.plays.items()
                if plays
            },
            season=season,
            weeks=every_week,
            rules=league_scoring(league.scoring_rules),
            at=at,
        )
        return SeasonReads(
            league=league,
            schedule=standing.schedule,
            teams=standing.teams,
            rosters=standing.rosters,
            figures=figures,
            nfl=standing.nfl,
            now=now,
            if_plays={key: week.stats for key, week in before.items()},
            health=health,
            unrostered=joined,
            trades=under_review(standing.pending),
        )

    async def kept_runs(
        installation: Installation,
        *,
        as_of: datetime | None,
        since: datetime | None,
        team_ids: Sequence[int] | None,
    ) -> SeasonModelReport:
        """The run kept for the league as it stood at `as_of`, or with `since`,
        every run kept from then to `as_of`."""
        until = datetime.now(UTC) if as_of is None else as_of
        if since is not None and since > until:
            raise ValueError("`since` is later than `as_of`")
        where = {"season": installation.season, "league_id": installation.league_id}
        kept: tuple[KeptRun, ...] = ()
        if model_runs_path().exists():
            with closing(open_model_runs(readonly=True)) as store:
                if since is None:
                    found = store.at(**where, as_of=until)
                    kept = () if found is None else (found,)
                else:
                    kept = store.between(**where, since=since, until=until)
        if not kept:
            raise ValueError(
                f"no run of the season model was kept for this league by {until}"
                if since is None
                else f"no run of the season model was kept for this league between"
                f" {since} and {until}"
            )
        selected = set(team_ids or (installation.team_id,))
        if unknown := sorted(selected - {team.team_id for team in kept[-1].odds.teams}):
            raise ValueError(f"team {unknown[0]} is not in this league")
        try:
            names = {
                team.team_id: team.name for team in await read_teams(espn, **where)
            }
        except EspnTransportError:
            # What was kept answers without ESPN, each team under its number.
            names = {}

        def rows(
            run: KeptRun, wanted: Collection[int] | None = None
        ) -> tuple[TeamOddsRow, ...]:
            return tuple(
                TeamOddsRow(
                    team_id=team.team_id,
                    name=names.get(team.team_id, f"team {team.team_id}"),
                    playoffs=_chance(team.playoffs, run.odds.runs),
                    bye=_chance(team.bye, run.odds.runs),
                    title=_chance(team.title, run.odds.runs),
                )
                for team in run.odds.teams
                if wanted is None or team.team_id in wanted
            )

        if since is None:
            (run,) = kept
            return SeasonModelReport(
                runs=run.odds.runs,
                seed=run.odds.seed,
                teams=rows(run),
                players=None,
                lineups=None,
                games=None,
                season=None,
                paths=None,
                model=run.model,
                as_of=run.as_of,
            )
        series: list[KeptRunRow] = []
        for run in kept:
            row = KeptRunRow(
                as_of=run.as_of,
                model=run.model,
                runs=run.odds.runs,
                teams=rows(run, selected),
            )
            # A run kept for another team's change shows nothing new for these.
            if not series or replace(row, as_of=series[-1].as_of) != series[-1]:
                series.append(row)
        report = SeasonModelReport(
            runs=None,
            seed=None,
            teams=(),
            players=None,
            lineups=None,
            games=None,
            season=None,
            paths=None,
            kept=tuple(series),
        )
        size = _rendered(report)
        if size > MAX_RESULT_CHARACTERS:
            raise ValueError(
                f"the {len(series)} runs kept since then run to {size:,} characters,"
                f" more than the {MAX_RESULT_CHARACTERS:,} one call returns: ask"
                " from a later time, or name fewer teams"
            )
        return report

    @server.tool()
    async def fantasy_run_season_model(
        rosters: Annotated[
            Sequence[SetRoster] | None,
            Field(
                description=(
                    "The team a player is on in place of the rosters as read, in"
                    " the `weeks` named or every week still to be played: a"
                    " pickup, or a drop where `team_id` is null. A week in which"
                    " his game has already locked keeps him where he was. A trade"
                    " is played as one move by `trades`."
                ),
            ),
        ] = None,
        scoring: Annotated[
            Sequence[SetScoring] | None,
            Field(
                description=(
                    "Scoring rules in place of the league's, each replacing the"
                    " league's whole rule for its `category`, named as the"
                    " league's scoring shows it, and leaving every other"
                    " category as the league scores it: `points` per unit, and"
                    " `by_position` for the positions, such as `TE`, scoring it"
                    " otherwise. Zero points stops a category counting. Every"
                    " player's ESPN projected stat line is scored by them, in"
                    " every week still to be played. A name ESPN gives no"
                    " category or position is refused."
                ),
            ),
        ] = None,
        projections: Annotated[
            Sequence[SetProjection] | None,
            Field(
                description=(
                    "Points a rostered player is projected for if he plays, in"
                    " place of his projection as scored, in the `weeks` named or"
                    " every week still to be played."
                ),
            ),
        ] = None,
        statuses: Annotated[
            Sequence[SetStatus] | None,
            Field(
                description=(
                    "Whether a rostered player plays, in the `weeks` named or"
                    " every week still to be played. Sitting scores him nothing"
                    " and, before his game locks, frees his seat for whoever else"
                    " his team may start. Playing"
                    " overrides a designation that rules him out, but gives no"
                    " game to a club without one. In a week ESPN pulled from him"
                    " he scores what it projected before, or nothing where no"
                    " figure from before was kept."
                ),
            ),
        ] = None,
        trades: Annotated[
            Sequence[SetTrade] | None,
            Field(
                description=(
                    "Trades played out as though accepted at `accepted_at`, now"
                    " where omitted. Each moves its players to the team named,"
                    " or to none where `team_id` is null, together from when ESPN"
                    " would process it: once the league's review hours have"
                    " passed, or from the next week where that would outlast the"
                    " kickoff of a player it exchanges."
                ),
            ),
        ] = None,
        vetoed: Annotated[
            Sequence[str] | None,
            Field(
                description=(
                    "Trades already accepted and under review, by their"
                    " `transaction_id`, played out as vetoed. Any other is played"
                    " out as ESPN will process it."
                ),
            ),
        ] = None,
        lineups: Annotated[
            Sequence[SetLineup] | None,
            Field(
                description=(
                    "A team's starters in place of its best lineup, in the"
                    " `weeks` named or every week still to be played, and the"
                    " lineup it has set now where `starters` is omitted, with any"
                    " player a trade brings seated where ESPN seats him. Only the"
                    " players named start, in the seats they fit as the best"
                    " lineup would seat them, around any player whose game has"
                    " locked, who keeps the seat he has. One the seats cannot"
                    " take, or not on the team that week, does not start."
                ),
            ),
        ] = None,
        matchups: Annotated[
            Sequence[SetMatchup] | None,
            Field(
                description=(
                    "A team's chance of winning its matchup in a matchup period,"
                    " played out as given: 1 or 0 is a result. A playoff period's"
                    " chance holds in whichever matchup the team plays then. Each"
                    " side's points still follow its own projection, moved only"
                    " as far as the result needs."
                ),
            ),
        ] = None,
        against: Annotated[
            SetValues | None,
            Field(
                description=(
                    "The values set for a second run to compare this one with,"
                    " each as the argument of the same name takes it, and `{}`"
                    " for nothing set. Both are played on the same seasons, so"
                    " the change between them is mostly the change itself"
                    " rather than luck, and its error is far smaller than"
                    " either chance's where the runs agree in most seasons. The"
                    " result carries that run's own report beside this one."
                ),
            ),
        ] = None,
        through: Annotated[
            Literal["games", "season"],
            Field(
                description=(
                    "`games` stops at each matchup's win chance without playing"
                    " the season out, and returns the games with no odds."
                ),
            ),
        ] = "season",
        detail: Annotated[
            Sequence[SeasonDetail],
            Field(
                description=(
                    "Stages to return beside the odds. `players`: each player's"
                    " points if he plays (`projection`), spread, chance of"
                    " sitting (`sit_chance`), and whether he starts."
                    " `lineups`: each team's starters, whether they were set, and"
                    " the team's expected score and spread over who plays, the"
                    " bench standing in for a starter who sits."
                    " `games`: each regular-season matchup still to be played."
                    " `season`: each team's win totals, expected points, and"
                    " chance of each place and of coming through each playoff"
                    " round. `paths`: each opponent a team can meet in each"
                    " playoff round, with the chance of meeting him and of"
                    " meeting and beating him."
                ),
            ),
        ] = (),
        team_ids: Annotated[
            Sequence[int] | None,
            Field(
                min_length=1,
                description=(
                    "The teams the detail covers, by `team_id`; yours where"
                    " omitted. A game is covered where either side is named."
                ),
            ),
        ] = None,
        weeks: Annotated[
            Sequence[int] | None,
            Field(
                min_length=1,
                description=(
                    "The weeks the `players` and `lineups` detail covers; the"
                    " first still to be played where omitted. A result past what one call"
                    " returns is refused, saying how long it runs."
                ),
            ),
        ] = None,
        runs: Annotated[
            int,
            Field(
                ge=1,
                description=(
                    "Target seasons. A larger target extends matching work."
                    " The result gives the actual count. A saved estimate with"
                    " more draws can satisfy a smaller request."
                ),
            ),
        ] = SEASON_RUNS,
        seed: Annotated[
            int,
            Field(
                description=(
                    "Fixes each season's luck, so one seed gives every team the"
                    " same luck in every call."
                ),
            ),
        ] = SEASON_SEED,
        as_of: Annotated[
            AwareDatetime | None,
            Field(
                description=(
                    "What the model said as of this time, rather than a run now:"
                    " the run kept for the league as it stood then, with when"
                    " that league was read and the `model` version that played"
                    " it out. The reference's odds are kept whenever they"
                    " change, and only for the league as it stood, so nothing"
                    " else can be set beside this or `since`. Two runs with"
                    " different `model` versions differ partly because the"
                    " model itself changed, not only the league."
                ),
            ),
        ] = None,
        since: Annotated[
            AwareDatetime | None,
            Field(
                description=(
                    "Every run kept from this time to `as_of`, or to now, in"
                    " `kept`: the one in force at this time, then each change"
                    " after it, for the teams in `team_ids`."
                ),
            ),
        ] = None,
        league_as_of: Annotated[
            AwareDatetime | None,
            Field(
                description=(
                    "Plays the season out from the league as it stood at this"
                    " time, as recorded, in place of the league now: its"
                    " rosters, results, projections and injury news, with"
                    " nothing learned since. Everything else can be set beside"
                    " it, as of then. This is what the model says today about"
                    " that time; `as_of` is what it said then. `against` takes"
                    " its own, and one without it is played from the league"
                    " now, so give both the same time to weigh a move made"
                    " then, or `against` alone to see what has changed since."
                    " A time before something the model needs was recorded is"
                    " refused, saying when its record begins."
                ),
            ),
        ] = None,
        wait_seconds: Annotated[
            float | None,
            Field(
                ge=0,
                description="How long to wait for draws within this call. Zero queues or checks immediately. The target survives the wait.",
            ),
        ] = None,
        needed_by: Annotated[
            AwareDatetime | None,
            Field(
                description="When a decision needs the estimate, if there is a deadline."
            ),
        ] = None,
        refresh: Annotated[
            bool,
            Field(
                description="Refresh and record the league, matchups, projections, and NFL schedule before comparing. Historical sides stay pinned."
            ),
        ] = False,
    ) -> SeasonModelReport:
        """Plays the rest of the season out for every team's chance of the
        playoffs, a bye, and the title. Set a hypothetical now or at
        `league_as_of`. Use `as_of` for what the model said then.
        `fantasy_calculate_win_chance` answers this week's matchup live.

        Overrides replace only what they name. Scoring rules decide each
        projection. Rosters, trades, projections, and who plays decide the
        best lineup unless one is set. Lineups decide scores, scores decide
        matchups, and matchups decide the season. Accepted trades count from
        when ESPN processes them.

        `progress` dates the inputs and computation. Zero runs means no
        estimate yet. Ask again for continuing work. Previous and superseded
        answers belong to older inputs. Each chance carries sampling `error`.
        With `against`, the change and its `change_error` use paired draws.
        """
        started = time.monotonic()
        observed = datetime.now(UTC)
        installation = read_installation()
        if as_of is not None or since is not None:
            set_too = [
                name
                for name, value in (
                    ("rosters", rosters),
                    ("scoring", scoring),
                    ("projections", projections),
                    ("statuses", statuses),
                    ("trades", trades),
                    ("vetoed", vetoed),
                    ("lineups", lineups),
                    ("matchups", matchups),
                    ("refresh", refresh or None),
                    ("needed_by", needed_by),
                    ("wait_seconds", wait_seconds),
                    ("league_as_of", league_as_of),
                    ("against", against),
                    ("detail", detail or None),
                    ("weeks", weeks),
                    ("through", None if through == "season" else through),
                    ("runs", None if runs == SEASON_RUNS else runs),
                    ("seed", None if seed == SEASON_SEED else seed),
                )
                if value is not None
            ]
            if set_too:
                raise ValueError(
                    f"`{set_too[0]}` cannot be given with `as_of` or `since`: a"
                    " kept run holds each team's chance of the playoffs, a bye,"
                    " and the title for the league as it stood, and nothing else"
                )
            return await kept_runs(
                installation, as_of=as_of, since=since, team_ids=team_ids
            )
        scenarios = [
            SetValues(
                rosters=rosters,
                trades=trades,
                vetoed=vetoed,
                scoring=scoring,
                projections=projections,
                statuses=statuses,
                lineups=lineups,
                matchups=matchups,
                league_as_of=league_as_of,
            ),
            *(() if against is None else (against,)),
        ]
        refreshed = (
            await refresh_season(installation)
            if refresh and any(one.league_as_of is None for one in scenarios)
            else None
        )
        by_moment = {
            moment: await standing_of(
                installation,
                moment or refreshed,
                {
                    one.player_id
                    for scenario in scenarios
                    if scenario.league_as_of == moment
                    for one in scenario.rosters or ()
                },
            )
            for moment in dict.fromkeys(one.league_as_of for one in scenarios)
        }
        standings = [by_moment[one.league_as_of] for one in scenarios]
        selected = set(team_ids or (installation.team_id,))
        known = {team.team_id for team in standings[0].teams}
        if unknown := sorted(selected - known):
            raise ValueError(f"team {unknown[0]} is not in this league")
        if through == "games" and (
            playoff := [
                one.matchup_period
                for scenario, standing in zip(scenarios, standings, strict=True)
                for one in scenario.matchups or ()
                if one.matchup_period > standing.schedule.regular_season_matchup_periods
            ]
        ):
            raise ValueError(
                f"matchup period {playoff[0]} is in the playoffs, which are played"
                " only when `through` is `season`"
            )
        playable = {
            week
            for standing in standings
            for week in played_out_weeks(standing.schedule)
        }
        if outside := [week for week in weeks or () if week not in playable]:
            raise ValueError(f"week {outside[0]} is not one the model plays out")

        def overrides_of(scenario: SetValues, standing: _Standing) -> Overrides:
            every_week = played_out_weeks(standing.schedule)

            def weeks_of(named: tuple[int, ...] | None) -> Sequence[int]:
                return every_week if named is None else named

            return Overrides(
                trades=tuple(
                    Trade(
                        moves=_once(
                            ((move.player_id, move.team_id) for move in one.moves),
                            "a trade's move for player",
                        ),
                        accepted_at=one.accepted_at,
                    )
                    for one in scenario.trades or ()
                ),
                vetoed=frozenset(scenario.vetoed or ()),
                scoring=dict(
                    _scoring_rule(one)
                    for one in _once(
                        ((one.category, one) for one in scenario.scoring or ()),
                        "a scoring rule for category",
                    ).values()
                ),
                rosters=_once(
                    (
                        ((one.player_id, week), one.team_id)
                        for one in scenario.rosters or ()
                        for week in weeks_of(one.weeks)
                    ),
                    "a team for player and week",
                ),
                projections=_once(
                    (
                        ((one.player_id, week), one.points)
                        for one in scenario.projections or ()
                        for week in weeks_of(one.weeks)
                    ),
                    "a projection for player and week",
                ),
                plays=_once(
                    (
                        ((one.player_id, week), one.plays)
                        for one in scenario.statuses or ()
                        for week in weeks_of(one.weeks)
                    ),
                    "whether a player plays, for player and week",
                ),
                lineups=_once(
                    (
                        (
                            (one.team_id, week),
                            None if one.starters is None else frozenset(one.starters),
                        )
                        for one in scenario.lineups or ()
                        for week in weeks_of(one.weeks)
                    ),
                    "a lineup for team and week",
                ),
                chances=_once(
                    (
                        ((one.matchup_period, one.team_id), one.win_chance)
                        for one in scenario.matchups or ()
                    ),
                    "a win chance for matchup period and team",
                ),
            )

        def for_against[T](work: Callable[[], T]) -> T:
            try:
                return work()
            except ValueError as failure:
                raise ValueError(f"in `against`: {failure}") from failure

        given = [overrides_of(scenarios[0], standings[0])]
        if against is not None:
            given.append(for_against(lambda: overrides_of(against, standings[1])))
        reads = {
            moment: await season_reads(
                installation,
                standing,
                [
                    overrides
                    for overrides, scenario in zip(given, scenarios, strict=True)
                    if scenario.league_as_of == moment
                ],
            )
            for moment, standing in by_moment.items()
        }
        staged = [season_stages(reads[league_as_of], given[0])]
        if against is not None:
            staged.append(
                for_against(
                    lambda: season_stages(reads[against.league_as_of], given[1])
                )
            )
        wanted = set(detail)

        def report_of(
            stages: SeasonStages,
            standing: _Standing,
            played: int,
            odds: Sequence[TeamOdds] | None,
            then: Sequence[TeamOdds] | None = None,
            errors: Sequence[TeamOdds] | None = None,
        ) -> SeasonModelReport:
            """One run's report, and where another is compared, each chance's
            change from it. Without one, a team's own figures stand in for
            the other run's, and nothing is shown of them."""
            compared = then is not None
            shown_weeks = set(weeks or played_out_weeks(standing.schedule)[:1])
            then_by_id = {team.team_id: team for team in then or ()}
            errors_by_id = {team.team_id: team for team in errors or ()}

            def figure(
                share: float, then: float, error: float
            ) -> Chance | ChangedChance:
                return _figure(share, then, error, played, compared=compared)

            players = None
            if "players" in wanted:
                starting = {
                    (lineup.team_id, lineup.week): {
                        player.player.player_id for player in lineup.starters
                    }
                    for lineup in stages.lineups
                }
                players = tuple(
                    PlayerWeekRow(
                        **vars(_named(player.player, standing.nfl)),
                        team_id=player.team_id,
                        week=player.week,
                        projection=player.projection,
                        projection_set=player.projection_set,
                        spread=None
                        if player.position is None
                        else round(lineup_spread([player.starter()]), 1),
                        sits=player.sits,
                        sit_chance=1.0 if player.sits else round(player.sit_chance, 2),
                        started=player.player.player_id
                        in starting[(player.team_id, player.week)],
                    )
                    for player in stages.players
                    if player.team_id in selected and player.week in shown_weeks
                )
            lineup_rows = None
            if "lineups" in wanted:
                lineup_rows = tuple(
                    LineupRow(
                        team_id=lineup.team_id,
                        week=lineup.week,
                        starters=tuple(
                            player.player.player_id for player in lineup.starters
                        ),
                        set=lineup.set,
                        expected=round(lineup.score.mean, 1),
                        spread=round(lineup.score.spread, 1),
                    )
                    for lineup in stages.lineups
                    if lineup.team_id in selected and lineup.week in shown_weeks
                )
            games = None
            if "games" in wanted or through == "games":
                games = tuple(
                    GameRow(
                        matchup_period=game.matchup_period,
                        home_team_id=game.home,
                        away_team_id=game.away,
                        home_expected=round(game.home_score.mean, 1),
                        home_spread=round(game.home_score.spread, 1),
                        away_expected=round(game.away_score.mean, 1),
                        away_spread=round(game.away_score.spread, 1),
                        home_win_chance=_rounded(game.home_win_chance),
                        set=game.set,
                    )
                    for game in stages.games
                    if {game.home, game.away} & selected
                )

            def season_row(team: TeamOdds) -> SeasonRow:
                other = then_by_id.get(team.team_id, team)
                error = errors_by_id.get(team.team_id, team)
                then_wins = dict(other.wins)
                return SeasonRow(
                    team_id=team.team_id,
                    expected_points=_points(
                        team.points_for,
                        other.points_for,
                        error.points_for,
                        compared=compared,
                    ),
                    wins=tuple(
                        WinTotal(
                            wins=total,
                            chance=figure(share, then_wins.get(total, 0.0), gap),
                        )
                        for (total, share), (_, gap) in zip(
                            team.wins, error.wins, strict=True
                        )
                    ),
                    finish=tuple(
                        figure(share, was, gap)
                        for share, was, gap in zip(
                            team.finish, other.finish, error.finish, strict=True
                        )
                    ),
                    advanced=tuple(
                        figure(share, was, gap)
                        for share, was, gap in zip(
                            team.advanced, other.advanced, error.advanced, strict=True
                        )
                    ),
                )

            def path_rows(team: TeamOdds) -> Iterator[PathRow]:
                other = then_by_id.get(team.team_id, team)
                error = errors_by_id.get(team.team_id, team)
                for period, opponents, then_opponents, gaps in zip(
                    stages.season.playoff_periods,
                    team.opponents,
                    other.opponents,
                    error.opponents,
                    strict=True,
                ):
                    then_met = {one.team_id: one.met for one in then_opponents}
                    then_beaten = {one.team_id: one.beaten for one in then_opponents}
                    yield PathRow(
                        team_id=team.team_id,
                        matchup_period=period,
                        opponents=tuple(
                            OpponentRow(
                                team_id=opponent.team_id,
                                met=figure(
                                    opponent.met,
                                    then_met.get(opponent.team_id, 0.0),
                                    gap.met,
                                ),
                                beaten=figure(
                                    opponent.beaten,
                                    then_beaten.get(opponent.team_id, 0.0),
                                    gap.beaten,
                                ),
                            )
                            for opponent, gap in zip(opponents, gaps, strict=True)
                        ),
                    )

            season_rows = paths = None
            if odds is not None and "season" in wanted:
                season_rows = tuple(
                    season_row(team) for team in odds if team.team_id in selected
                )
            if odds is not None and "paths" in wanted:
                paths = tuple(
                    row
                    for team in odds
                    if team.team_id in selected
                    for row in path_rows(team)
                )
            by_id = {} if odds is None else {team.team_id: team for team in odds}

            def odds_row(team: Team) -> TeamOddsRow:
                odd = by_id.get(team.team_id)
                if odd is None:
                    return TeamOddsRow(team.team_id, team.name, None, None, None)
                other = then_by_id.get(odd.team_id, odd)
                error = errors_by_id.get(odd.team_id, odd)
                return TeamOddsRow(
                    team_id=team.team_id,
                    name=team.name,
                    playoffs=figure(odd.playoffs, other.playoffs, error.playoffs),
                    bye=figure(odd.bye, other.bye, error.bye),
                    title=figure(odd.title, other.title, error.title),
                )

            return SeasonModelReport(
                runs=None if odds is None else played,
                seed=None if odds is None else seed,
                teams=tuple(
                    odds_row(team)
                    for team in sorted(standing.teams, key=lambda team: team.team_id)
                ),
                players=players,
                lineups=lineup_rows,
                games=games,
                season=season_rows,
                paths=paths,
                league_as_of=None
                if standing.recorded is None
                else standing.recorded.read_at,
            )

        def reported(
            played: int,
            first: Sequence[TeamOdds] | None,
            second: Sequence[TeamOdds] | None,
            errors: Sequence[TeamOdds] | None,
        ) -> SeasonModelReport:
            report = report_of(staged[0], standings[0], played, first, second, errors)
            report = replace(report, model=model_version())
            if against is not None:
                report = replace(
                    report, against=report_of(staged[1], standings[1], played, second)
                )
            return report

        def checked(report: SeasonModelReport) -> SeasonModelReport:
            size = _rendered(report)
            if size > MAX_RESULT_CHARACTERS:
                raise ValueError(
                    f"the result runs to {size:,} characters, more than the"
                    f" {MAX_RESULT_CHARACTERS:,} one call returns: ask for less"
                    " detail, or name fewer teams or weeks"
                )
            return report

        # Most of a long result is the stages, so it is refused before the
        # seasons are played rather than after.
        stages_only = checked(reported(0, None, None, None))
        if through == "games":
            return stages_only
        counted = bool(wanted & {"season", "paths"})
        deadline = started + MODEL_SECONDS
        if wait_seconds is not None:
            deadline = min(deadline, time.monotonic() + wait_seconds)
        # An unmodified scenario must share the baseline's empty override key.
        settings = [
            {k: v for k, v in asdict(one).items() if v is not None} for one in scenarios
        ]
        overrides = (
            ""
            if settings == [{}]
            else json.dumps(settings, sort_keys=True, default=str)
        )
        job = season_runner.submit(
            staged[0].season,
            staged[1].season if against is not None else None,
            season=installation.season,
            league=installation.league_id,
            observed=refreshed or observed,
            overrides=overrides,
            runs=runs,
            seed=seed,
            detail=counted,
            needed=needed_by,
            waiting=time.time() + max(deadline - time.monotonic(), 0),
        )
        found = await asyncio.to_thread(season_runner.wait, job, runs, deadline)
        result = found.current
        estimate = result.estimate
        if estimate is None:
            report = replace(stages_only, runs=0, seed=seed)
        elif isinstance(estimate, SeasonOdds):
            report = reported(estimate.runs, estimate.teams, None, None)
        else:
            report = reported(
                estimate.runs, estimate.first, estimate.second, estimate.errors
            )
        previous = _previous_odds(found.previous)
        report = replace(
            report,
            progress=SeasonProgress(
                result.identity,
                result.observed,
                result.computed,
                found.target,
                found.continuing,
                found.superseded,
                found.changed,
                previous,
            ),
        )
        return checked(report)

    @server.tool()
    async def fantasy_enumerate_trade_packages(
        counterparty_team_ids: Annotated[
            Sequence[int] | None,
            Field(
                description=(
                    "The teams to search, by `team_id`; every team but yours"
                    " where omitted."
                ),
            ),
        ] = None,
        weeks: Annotated[
            int,
            Field(
                description=f"{HORIZON} Thinness and `exposure` are read over it.",
            ),
        ] = DEFAULT_HORIZON_WEEKS,
    ) -> PackageSearchReport:
        """Which trades are worth pricing exactly, out of every one the league
        allows.

        It returns the 1-for-1 to 2-for-2 packages that both sides gain from in
        points or in `exposure` falling, each half naming what that side
        `sends`. A side is offered only players at a position the other is thin
        at, as `owner_thin` and each counterparty's `thin` show. `exposure` is
        how far a roster sits from having somebody spare at every such
        position, added over the horizon. `counterparties` is one row per team
        searched, not a list of trades. An empty `packages` is an ordinary
        answer.

        `gain` is `fantasy_evaluate_trade`'s own figure for this period alone.
        A negative `gain` beside a falling `exposure` is a trade-off nothing
        here weighs. `drops_required`, from `drops_at` where a limit binds, is
        priced nowhere here: name the drops to that tool.

        A nonzero `truncated` means more was left out, not better. `locked_out`
        counts players whose trade could not land this period; while games are
        in progress that is most of a roster, so an empty answer then means
        search again once they finish. `offered` and `wanted` are each side's
        shortlist, and `fantasy_evaluate_trade` prices any package, locked-out
        players included.
        """
        installation = read_installation()
        _refuse_unsupported_horizon(weeks)
        reads = await search_of(installation, weeks=weeks)
        against = _counterparties(reads, installation.team_id, counterparty_team_ids)
        started = time.perf_counter()
        found = enumerate_trade_packages(
            _search_side(reads, installation.team_id),
            [_search_side(reads, team_id) for team_id in against],
            arrivals=reads.arrivals,
            horizon=reads.horizon,
            starting_slots=reads.starting,
            capacity=reads.capacity,
            position_limits=reads.position_limits,
            review=reads.review,
            now=reads.coverage.now,
        )
        _logger.info(
            "trade packages searched",
            extra={
                "league_id": installation.league_id,
                "team_id": installation.team_id,
                "weeks": weeks,
                "counterparties": len(against),
                "bounds": asdict(WORKING_BOUNDS),
                **asdict(found.tally),
                "truncated": found.truncated,
                "returned": len(found.packages),
                "seconds": round(time.perf_counter() - started, 3),
            },
        )
        return PackageSearchReport(
            packages=found.packages,
            counterparties=tuple(
                CounterpartyRow(
                    team_id=row.team_id,
                    thin=_named_positions(row.thin),
                    offered=row.offered,
                    wanted=row.wanted,
                    locked_out=row.locked_out,
                )
                for row in found.counterparties
            ),
            owner_thin=_named_positions(found.owner_thin),
            weeks=reads.coverage.periods,
            locked_out=found.locked_out,
            truncated=found.truncated,
            past_deadline=reads.trades_close <= reads.coverage.now,
        )

    @server.tool()
    async def fantasy_rank_available_players(
        positions: Annotated[
            Sequence[str] | None,
            Field(
                description=(
                    "The positions to return, named as `markets` names them; all"
                    " where omitted. Narrowing never moves a baseline."
                ),
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(
                description=(
                    "Players returned per position, at least one. Per position"
                    " because one cut over the whole pool would return whichever"
                    " positions happen to be tightly packed and hide the best"
                    " player at the rest."
                ),
            ),
        ] = DEFAULT_RANKING_LIMIT,
    ) -> AvailableRanking:
        """Price everyone nobody holds against the best left at his position.

        Replacement at a position is what the wire still holds there, so what a
        player is worth here is what he beats that by.

        `value_over_replacement` is therefore zero for each position's best
        available and negative behind him, which orders the pool within a
        position and says nothing across them. `markets` is what does compare
        positions: `outlier_gap` is what the best available beats the second
        best by, so a large one says the baseline falls away the moment
        somebody takes him. It is not on its own a reason to act. `pool_size`
        against `returned` says how much of the pool this shows.

        A player ESPN publishes no projection for prices nothing and is in
        neither, and so is one ESPN has ruled out of the week, who would
        otherwise set the baseline everyone else is scored against.

        Every figure is ESPN's projection for the week the league is on. What a
        team can do with an addition is a question about its roster, which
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
        pool = await pool_of(installation, league)
        ranking = _price_pool(league, pool, now=datetime.now(UTC))
        named_players = await named_against_schedule(installation, pool)
        taken: Counter[Position] = Counter()
        entries = []
        for entry in ranking.entries:
            if entry.position not in wanted or taken[entry.position] >= limit:
                continue
            taken[entry.position] += 1
            entries.append(
                RankedAvailable(
                    player_id=entry.player_id,
                    name=named_players[entry.player_id].name,
                    position=entry.position.value,
                    pro_team=named_players[entry.player_id].pro_team,
                    projection=entry.projection,
                    value_over_replacement=entry.value_over_replacement,
                )
            )
        return AvailableRanking(
            entries=tuple(entries),
            markets=_market_rows(
                [market for market in ranking.markets if market.position in wanted]
            ),
            pool_size=len(ranking.entries),
            returned=len(entries),
            scoring_period=_period(league),
            formula_version=FORMULA_VERSION,
        )

    @server.tool()
    async def fantasy_calculate_coverage_horizon(
        team_id: TeamId = None,
        weeks: Annotated[
            int,
            Field(
                description=HORIZON,
            ),
        ] = DEFAULT_HORIZON_WEEKS,
    ) -> CoverageHorizon:
        """Whether one team can legally fill its starts, week by week.

        Every position the lineup demands a start at is here for every week of
        the horizon, unfiltered: this is the whole answer for one team rather
        than a selection from the league's.

        `startable` counts the players the team could put in a seat that week:
        his eligibility reaches one, his club plays, no designation rules him
        out, and no lock has already settled where he sits. `coverage` is that
        count less `required`, so a negative one is a lineup the team cannot
        legally fill and a zero is one it fills exactly, with nothing spare.

        `required` is what the lineup demands at each position. A seat several
        positions can fill is demanded at none of them, a flex being covered by
        whoever a position has spare, so the counts here sum to fewer than the
        seats the lineup fields.

        Only the week in play carries locks and a per-game designation; the
        weeks after it are byes, roster counts and the designations that hold a
        player out until they are lifted. Points do not enter at all: this says
        whether a lineup can be filled and never how well.
        """
        _refuse_unsupported_horizon(weeks)
        installation = read_installation()
        reads = await coverage_reads(installation, weeks=weeks)
        wanted = installation.team_id if team_id is None else team_id
        if wanted not in reads.teams:
            raise ValueError(
                f"this league has no team {wanted}; it fields {sorted(reads.teams)}"
            )
        return CoverageHorizon(
            rows=_coverage_rows(
                reads.named_players,
                _coverage_grid(reads, reads.teams[wanted], team_id=wanted),
            ),
            weeks=reads.periods,
            required=_demanded(reads.required),
            formula_version=FORMULA_VERSION,
        )

    @server.tool()
    async def fantasy_survey_positional_market(
        weeks: Annotated[
            int,
            Field(
                description=(
                    f"{HORIZON} A nonzero `truncated` is answered by a shorter one."
                ),
            ),
        ] = DEFAULT_HORIZON_WEEKS,
    ) -> MarketSurvey:
        """Where every team in the league is thin, and where it has to spare.

        The whole team/position/week grid is computed and both of its tails
        come back: coverage at or below zero, where a team has nothing spare
        and a negative one cannot fill its starts at all, the near misses one
        deep behind them, and the surplus deep enough to trade from. The
        comfortable middle, which says nothing in either direction, is counted
        in `omitted`. Early in a season the middle is thin, since a position
        the lineup starts one of is filled by exactly one player on most teams
        and sits on the boundary; the byes that pull those cells apart arrive
        later.

        `truncated` is what the cap on one answer dropped, and every deficit
        survives it before any surplus does.

        Each row reads as `fantasy_calculate_coverage_horizon` describes, and
        that tool is where one team's complete unfiltered grid comes from.

        `markets` prices the wire the same way `fantasy_rank_available_players`
        does, so a deficit here can be read against what filling it would cost.
        A thin position nobody is available at is a trade rather than a claim,
        and that is the pair those two figures make.
        """
        _refuse_unsupported_horizon(weeks)
        installation = read_installation()
        reads = await coverage_reads(installation, weeks=weeks)
        ranking = _price_pool(
            reads.league, await pool_of(installation, reads.league), now=reads.now
        )
        selection = select_survey_rows(
            [
                cell
                for team, players in sorted(reads.teams.items())
                for cell in _coverage_grid(reads, players, team_id=team)
            ]
        )
        return MarketSurvey(
            markets=_market_rows(ranking.markets),
            rows=_survey_rows(selection.rows),
            weeks=reads.periods,
            required=_demanded(reads.required),
            pool_size=len(ranking.entries),
            grid_size=selection.grid_size,
            omitted=selection.omitted,
            truncated=selection.truncated,
            near_miss=NEAR_MISS,
            surplus_floor=SURPLUS_FLOOR,
            formula_version=FORMULA_VERSION,
        )

    @server.tool()
    async def fantasy_calculate_waiver_priority_context() -> WaiverPriorityContext:
        """Where your claim stands in the order, and what winning one costs.

        A league pricing claims in budget, which
        `fantasy_calculate_fab_context` answers, or running no waivers is
        refused.

        A successful claim sends you to the back at once, so your next one in
        the same run competes from `rank_after_claim`, behind every team marked
        `passed_by_claim`. An unsuccessful claim leaves your place untouched,
        so rank your claims in true preference.

        `order_model` decides for how long: `reset` rebuilds the order from the
        reverse of the playoff seeding as each fantasy week opens, so a win
        costs the place for that week's remaining runs; `rolling` never
        rebuilds it, so the teams marked `passed_by_claim`, against the season
        left to claim in, are what a win costs.

        `rank` is your place and `order` the league's, first to last.
        `claims_first` marks a team whose claim on the same player beats yours,
        unless it has already won an earlier claim in the run. A team with
        `open_roster_spots` can claim without giving a player up, except at a
        position it holds the league's limit of.

        `acquisition_type` is ESPN's own token and says when a player reaches
        waivers, not how a claim is settled.
        """
        installation = read_installation()
        league = await league_of(installation)
        _refuse_other_allocation(league, ClaimAllocation.PRIORITY)
        season, league_id = installation.season, installation.league_id
        teams = await read_teams(espn, season=season, league_id=league_id)
        rosters = await read_rosters(espn, season=season, league_id=league_id)
        order = waiver_order(
            {team.team_id: team.waiver_rank for team in teams},
            team_id=installation.team_id,
            model=_order_model(league),
        )
        capacity = league.roster.roster_capacity
        return WaiverPriorityContext(
            acquisition_type=league.acquisition.acquisition_type,
            order_model=order.model,
            team_id=installation.team_id,
            rank=order.rank,
            rank_after_claim=order.rank_after_claim,
            order=_places(
                order,
                {
                    roster.team_id: _open_spots(roster, capacity=capacity)
                    for roster in rosters
                },
            ),
        )

    @server.tool()
    async def fantasy_compile_claims(
        drop_order: Annotated[
            Sequence[int],
            Field(
                description=(
                    "Your players you would give up, least valuable first, from"
                    " the bench review; each on your roster once. The kicker or"
                    " defense you carry is spent only on a need at his position,"
                    " and a drop whose game this week starts before the run is"
                    " skipped: he stays until ESPN turns the week over at its"
                    " Tuesday run. A claim at a position you hold the league's"
                    " limit of gives up the first of yours there instead, as"
                    " ESPN refuses any other drop."
                ),
            ),
        ],
        bench_pickups: Annotated[
            Sequence[int],
            Field(
                description=(
                    "Players on waivers for the bench, best first, from the bench"
                    " review, each claimable at the next run."
                ),
            ),
        ] = (),
        order: Annotated[
            Sequence[Step],
            Field(
                description=(
                    "The order the claims are tried in. Each step's `unit` names"
                    " a need or pickup by the `chain` its claims carry, and for a"
                    " need `take` is how many of its next targets to try, all the"
                    " rest where omitted. A need split by the order keeps its drop"
                    " for its later targets. Omitted, every need is tried, most"
                    " valuable first, then every pickup; a need or pickup a given"
                    " order leaves out is not claimed."
                ),
            ),
        ] = (),
    ) -> ClaimPlan:
        """The waiver claims to file at the next waiver run, for this week's
        lineup and your bench.

        The lineup's needs come from the same solve `fantasy_find_week_targets`
        answers: each target you do not hold, then his fallbacks, stopping
        before one of yours or a free agent. Only players clearing at the next
        run whose game has not kicked off by then are claimed; anyone else is
        passed over for whoever follows him. A kicker or defense need replaces
        the one you carry, and is left out where he has played by the run.

        A need's targets all give up the same drop, so one lands at most; past
        the drops, a claim needs a free place. Past 20 claims the list is cut,
        and `cut` counts what went: a pickup's lower drops first, then the
        deepest fallbacks of the latest needs, so the cut changes who leaves
        rather than who arrives.

        `claims` is the list to file, the first tried first, with the ids
        `espn_submit_waiver_claim` takes; `drop` is null where it needs a free
        place. `problems` is what the list cannot fix by itself: an ineligible
        player in injured reserve, which makes every claim fail until he leaves
        it, a target who is a free agent and is added first, or a list still
        past 20.
        """
        installation = read_installation()
        solve = await week_solve(installation)
        league, roster, schedule = solve.league, solve.roster, solve.schedule
        _refuse_other_allocation(league, ClaimAllocation.PRIORITY)
        players, named = solve.players, solve.named_players
        if unknown := sorted({*drop_order, *bench_pickups} - set(players)):
            raise ValueError(f"ESPN knows no player with id {unknown}")
        rostered = {entry.player.player_id for entry in roster.entries}
        if stray := [player for player in drop_order if player not in rostered]:
            raise ValueError(f"drops not on your roster: {stray}")
        if len(set(drop_order)) < len(drop_order):
            raise ValueError("the drop order names a player twice")

        now = datetime.now(UTC)

        def on_waivers(player_id: int) -> bool:
            return players[player_id].pool_status == ON_WAIVERS

        run = min(
            (
                when
                for player in solve.pool
                if player.pool_status == ON_WAIVERS
                and (when := player.waiver_clears_at) is not None
                and when > now
            ),
            default=None,
        )

        turns_over = turnover(schedule, solve.period)

        def locked(player_id: int) -> bool:
            return run is not None and _locked(
                players[player_id],
                at=run,
                schedule=schedule,
                period=solve.period,
                turnover=turns_over,
            )

        # A player whose game kicks off before the run clears a week later, so
        # a claim on him at this run would not land this week.
        def claimable(player_id: int) -> bool:
            return (
                on_waivers(player_id)
                and players[player_id].waiver_clears_at == run
                and not locked(player_id)
            )

        if unclaimable := [
            player_id
            for player_id in bench_pickups
            if players[player_id].on_team_id or not claimable(player_id)
        ]:
            raise ValueError(
                f"bench pickups not claimable at the next run: {unclaimable}"
            )

        # A kicker or defense is streamed: the one coming in replaces the one
        # the roster carries, which no other claim may spend.
        streamed = {
            position: [
                entry.player.player_id
                for entry in roster.entries
                if entry.player.default_position_id == position
                and entry.lineup_slot_id != INJURED_RESERVE_SLOT
            ]
            for position in STREAMED_POSITIONS
        }

        def own_drop(player_id: int) -> int | None:
            held = streamed.get(players[player_id].default_position_id, [])
            return held[0] if held else None

        taken_names: set[str] = set()

        def chain_name(name: str) -> str:
            unique, count = name, 1
            while unique in taken_names:
                count += 1
                unique = f"{name} ({count})"
            taken_names.add(unique)
            return unique

        problems = []
        needs: list[LineupNeed] = []
        for target in solve.found.targets:
            if not on_waivers(target.player_id):
                problems.append(
                    f"{named[target.player_id].name} is a free agent: add him "
                    "before filing claims"
                )
                continue
            seat = [target.player_id, *(f.player_id for f in target.fallbacks)]
            claims = []
            for player_id in seat:
                if players[player_id].on_team_id or not on_waivers(player_id):
                    break
                if claimable(player_id):
                    claims.append(player_id)
            drop = own_drop(claims[0]) if claims else None
            # A kicker or defense who has played by the run stays until the
            # week turns over, so nothing can replace him at this run.
            if claims and not (drop is not None and locked(drop)):
                first = named[claims[0]]
                needs.append(
                    LineupNeed(
                        name=chain_name(f"{first.position} {first.name}"),
                        targets=tuple(claims),
                        drop=drop,
                    )
                )
        pickups = [
            BenchPickup(
                name=chain_name(f"bench {named[player_id].name}"), target=player_id
            )
            for player_id in bench_pickups
        ]

        drops = [
            player_id
            for player_id in drop_order
            if not any(player_id in held for held in streamed.values())
            and not locked(player_id)
        ]

        limits = _position_limits(league)
        by_position = _by_position(roster)
        on_reserve = {
            entry.player.player_id
            for entry in roster.entries
            if entry.lineup_slot_id == INJURED_RESERVE_SLOT
        }
        carried = [player_id for held in streamed.values() for player_id in held]
        counted = {*drop_order, *bench_pickups, *carried}
        counted |= {player_id for need in needs for player_id in need.targets}
        planned = plan_claims(
            needs,
            pickups,
            drops=drops,
            order=order,
            cap=CLAIM_CAP,
            position_limits=PositionLimits(
                positions={
                    player_id: position
                    for player_id in counted - on_reserve
                    if (
                        position := POSITIONS.get(
                            players[player_id].default_position_id
                        )
                    )
                    is not None
                },
                held=by_position,
                limits=limits,
                position_drops=[
                    player_id for player_id in carried if not locked(player_id)
                ],
            ),
        )
        for excess in positions_over(by_position, limits):
            problems.append(
                f"your roster holds {excess.held} at {excess.position.value}, past"
                f" the league's limit of {excess.limit}, so ESPN refuses every"
                " claim that does not bring it back within"
            )
        problems.extend(
            dict.fromkeys(
                f"{named[left.add].name} is left out: a claim on him would leave"
                f" {left.position.value} past the league's limit of"
                f" {limits[left.position]}"
                for left in planned.left_out
            )
        )

        for entry in roster.entries:
            if entry.lineup_slot_id != INJURED_RESERVE_SLOT:
                continue
            unfit = RESERVE_UNFIT.get(_designation(entry.player, now=now))
            if unfit is not None:
                problems.append(
                    f"{entry.player.name} is in injured reserve {unfit}, which "
                    "makes every claim fail until he leaves it"
                )
        if len(planned.lines) > CLAIM_CAP:
            problems.append(
                f"the list runs to {len(planned.lines)} claims, past the "
                f"{CLAIM_CAP} filed at most even with every lower drop and "
                "fallback cut: leave needs or pickups out of the order"
            )
        return ClaimPlan(
            claims=tuple(
                ClaimRow(
                    chain=line.chain,
                    add=named[line.add].name,
                    add_id=line.add,
                    drop=None if line.drop is None else named[line.drop].name,
                    drop_id=line.drop,
                )
                for line in planned.lines
            ),
            cut=len(planned.cut),
            problems=tuple(problems),
        )

    @server.tool()
    async def fantasy_calculate_fab_context() -> FabContext:
        """What each team can still spend, and what has been bid in this league.

        A league settling claims on waiver position, which
        `fantasy_calculate_waiver_priority_context` answers, or running no
        waivers is refused.

        `budget` is what every team began the season with and `minimum_bid` the
        least ESPN accepts; a bid outside either is refused on submission.
        State a figure as a share of both the season's budget and what is left.

        `spent` is ESPN's own count, and ESPN's count of acquisitions is known
        to stay at zero through successful claims, so `spent` at zero across
        the league may be a stuck counter rather than a league that has not
        bid.

        `committed` is what your own outstanding claims would spend, already
        taken out of your `remaining`. ESPN shows no team another's pending
        claims, so every other team's `remaining` is the most it could bring,
        not what it has kept back.

        `bids` is your outstanding claims beside the claims the league has
        executed, newest first. A `status` still reading `PENDING` is either
        outstanding or was defeated, which ESPN does not separate. `bid` stays
        the amount offered even where the claim was cancelled.
        """
        installation = read_installation()
        league = await league_of(installation)
        _refuse_other_allocation(league, ClaimAllocation.BUDGET)
        season, league_id = installation.season, installation.league_id
        teams = await read_teams(espn, season=season, league_id=league_id)
        outstanding = await read_pending_transactions(
            espn, season=season, league_id=league_id
        )
        records = [
            *outstanding,
            *await read_transactions(espn, season=season, league_id=league_id),
        ]
        claims = waiver_claims(records)
        added = await named_as_read(
            installation,
            sorted(
                {
                    item.player_id
                    for record in claims
                    for item in record.items
                    if item.action == ADDED
                }
            ),
        )
        committed = sum(
            record.bid_amount
            for record in waiver_claims(outstanding)
            if record.team_id == installation.team_id
        )
        standing = budget_standing(
            {team.team_id: team.acquisition_budget_spent for team in teams},
            budget=league.acquisition.acquisition_budget,
            owner=installation.team_id,
            committed=committed,
        )
        return FabContext(
            acquisition_type=league.acquisition.acquisition_type,
            team_id=installation.team_id,
            budget=league.acquisition.acquisition_budget,
            minimum_bid=league.acquisition.minimum_bid,
            committed=committed,
            teams=tuple(_team_budget(team) for team in standing),
            bids=_bids(claims, records, added),
            bids_seen=len(claims),
        )

    return server


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    build_server().run()
