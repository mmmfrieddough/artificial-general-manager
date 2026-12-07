"""Agent-facing stdio MCP adapter for ESPN Fantasy."""

import asyncio
import json
import sqlite3
import sys
import unicodedata
from bisect import bisect_right
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from importlib.metadata import version
from typing import Annotated, Literal

from espn_fantasy import (
    AUTO_DRAFT_NAMES,
    FREE_AGENCY,
    LAST_PROJECTED_WEEK,
    LINEUP_SLOT_NAMES,
    NFL_SCHEDULE_MAX_AGE,
    POSITION_NAMES,
    WAIVER_CLAIM,
    AcquisitionRules,
    BoxScoreSide,
    ConnectionCheck,
    ConnectionHealth,
    ConnectionIdentity,
    DraftPick,
    DraftSchedule,
    EspnCredentials,
    FantasyLeague,
    LeagueSchedule,
    LineupEntry,
    Matchup,
    MatchupSide,
    NflSeasonSchedule,
    Player,
    PlayoffSimulation,
    Roster,
    RosterEntry,
    RosterStructure,
    ScoringRule,
    SimulationOdds,
    StandingsRules,
    StatLine,
    Team,
    TeamRecord,
    TeamWeekKind,
    TradeAnswer,
    TradeRules,
    Transaction,
    TransactionItem,
    WeekScore,
    WinLoss,
    check_connection,
    check_credentials,
    read_activity_since,
    read_box_scores,
    read_draft_board,
    read_draft_record,
    read_draft_schedule,
    read_fan_leagues,
    read_league,
    read_league_schedule,
    read_nfl_season_schedule,
    read_pending_transactions,
    read_players,
    read_roster,
    read_rosters,
    read_teams,
    read_template_players,
    read_transactions,
    simulation_odds,
    slot_name,
    staged_credentials,
    stat_name,
)
from espn_fantasy.activity import (
    ActivityTopic,
    author_team,
    describe_setting,
    settings_changes,
)
from espn_fantasy.league_activity import Activity, activities
from espn_fantasy.transport import EspnHttpClient, EspnTransportError
from espn_fantasy.writes import LINEUP_ITEM
from fantasy_engine import (
    UNPROJECTED,
    LineCandidate,
    Position,
    ProjectedWeek,
    SeasonValue,
    season_value,
    starter_lines,
)
from fantasy_engine.scoring import ScoringRule as Rule
from fantasy_engine.scoring import score
from fantasy_mcp import NamedPlayer, Server
from fantasy_state import (
    DRAFT_DAY,
    POLL_INTERVAL,
    REST_OF_SEASON,
    SEASON,
    SIMULATION,
    TEMPLATE,
    WEEK,
    Installation,
    NotConfigured,
    PlayerChange,
    ProjectionChange,
    ProjectionSnapshot,
    SimulationChange,
    SqliteProjectionSnapshots,
    UnknownSchema,
    bind_league,
    bound_league,
    history_path,
    install_credentials,
    is_bound,
    open_activity_topics,
    open_espn_cache,
    open_history,
    open_snapshots,
    read_credentials,
    read_installation,
)
from fantasy_telemetry import configure, log_file
from mcp.server.mcpserver import MCPServer
from pydantic import Field

from .estimates import (
    LINEUP_SLOTS,
    OFFENCE,
    POSITIONS,
    OutEstimate,
    backup_estimate,
    last_game,
    replacement,
    scoring,
    was_projected,
    weekly_move,
    withheld,
)
from .freshness import (
    COMING_WEEKS,
    Freshness,
    FreshnessOf,
    assess,
    played_week,
)
from .passer_history import passer_history
from .writes import (
    AcquisitionWrite,
    AcquisitionWriteReason,
    BoardWrite,
    LineupWriteReason,
    TradeWrite,
    TradeWriteReason,
    WriteOutcome,
    configured_write_mode,
    submit_claim_cancel,
    submit_claim_order,
    submit_draft_board,
    submit_lineup,
    submit_roster_move,
    submit_trade_answer,
    submit_trade_proposal,
    submit_waiver_claim,
)

SERVICE = "espn-fantasy-mcp"


@dataclass(frozen=True)
class ConnectionStatus:
    status: ConnectionHealth | Literal["not_configured"]
    detail: str
    league: ConnectionIdentity | None


@dataclass(frozen=True)
class Kickoff:
    at: datetime
    games: int


@dataclass(frozen=True)
class WeekKickoffs:
    scoring_period: int
    kickoffs: tuple[Kickoff, ...]
    untimed_games: int


@dataclass(frozen=True)
class LeagueOverview:
    league_id: int
    name: str
    season: int
    size: int
    current_scoring_period: int
    current_matchup_period: int
    first_scoring_period: int
    final_scoring_period: int
    playoff_team_count: int
    is_active: bool
    next_waiver_run: datetime | None
    weeks: tuple[WeekKickoffs, ...]


@dataclass(frozen=True)
class ScoringLine:
    category: str
    points: float
    by_position: Mapping[str, float]
    is_reverse: bool


@dataclass(frozen=True)
class LineupRules:
    slots: Mapping[str, int]
    lineup_lock: str
    roster_lock: str
    uses_undroppable_list: bool


@dataclass(frozen=True)
class LeagueSettings:
    scoring_type: str
    scoring: tuple[ScoringLine, ...]
    lineup: LineupRules
    acquisition: AcquisitionRules
    trade: TradeRules
    standings: StandingsRules


def _week_kickoffs(nfl: NflSeasonSchedule, scoring_period: int) -> WeekKickoffs:
    # Each game is keyed under both of its teams.
    games = {
        game.game_id: game
        for game in nfl.games.values()
        if game.scoring_period == scoring_period
    }.values()
    timed = Counter(game.kickoff for game in games if game.kickoff is not None)
    return WeekKickoffs(
        scoring_period=scoring_period,
        kickoffs=tuple(
            Kickoff(at=at, games=count) for at, count in sorted(timed.items())
        ),
        untimed_games=sum(game.kickoff is None for game in games),
    )


def _scoring_line(rule: ScoringRule) -> ScoringLine:
    return ScoringLine(
        category=stat_name(rule.stat_id),
        points=rule.points,
        by_position={
            # ESPN keys these 16 for a defence, which is the same id in the
            # position and lineup slot spaces, so no read distinguishes them.
            _position(position): points
            for position, points in rule.points_overrides.items()
        },
        is_reverse=rule.is_reverse,
    )


def _lineup_rules(roster: RosterStructure) -> LineupRules:
    return LineupRules(
        slots={
            slot_name(roster.lineup_slot_names, slot): count
            for slot, count in roster.lineup_slot_counts.items()
            if count
        },
        lineup_lock=roster.lineup_lock,
        roster_lock=roster.roster_lock,
        uses_undroppable_list=roster.uses_undroppable_list,
    )


@dataclass(frozen=True)
class PlayerWeek:
    """What a player's NFL team does in the scoring period being reported."""

    kind: Literal["scheduled", "bye", "not_published"]
    opponent: str | None
    is_home: bool | None
    kickoff: datetime | None


type PlayerPool = Literal["available", "rostered", "all"]
type PlayerSort = Literal["above_line", "line_gap", "week", "owned"]

IN_DOUBT: frozenset[str] = frozenset(("QUESTIONABLE", "DOUBTFUL", "OUT"))
"""ESPN's designations for a starter who may sit. It reverts last week's Out to
Questionable only on Tuesday afternoon, so an Out it still projects may be
last week's."""

POOL_STATUSES: Mapping[PlayerPool, tuple[str, ...]] = {
    "available": ("FREEAGENT", "WAIVERS"),
    "rostered": ("ONTEAM",),
    "all": ("FREEAGENT", "WAIVERS", "ONTEAM"),
}

FEWEST_RECENT_RESULTS = 1
"""ESPN refuses a window of none, and a read whose rows carry no past results
asks for the cheapest it accepts."""

MAX_LISTED_PLAYERS = 60
"""The most rows one players list returns across all its groups. A row runs to
about 850 characters as the runtime renders it, and the runtime cuts a result
at 64,000."""


@dataclass(frozen=True)
class ListedPlayer(NamedPlayer):
    status: str
    waiver_clears_at: datetime | None
    fantasy_team: str | None
    injury: str | None
    game: PlayerWeek
    projected_points: float | None
    freshness: Freshness
    rest_of_season: SeasonValue
    rest_of_season_freshness: Freshness
    percent_owned: float | None
    if_starter_out: OutEstimate | None


@dataclass(frozen=True)
class PlayerGroup:
    position: str | None
    matched: int
    more_available: bool
    players: tuple[ListedPlayer, ...]


@dataclass(frozen=True)
class PlayerList:
    week: int
    sort: PlayerSort
    age_seconds: float
    groups: tuple[PlayerGroup, ...]


@dataclass(frozen=True)
class SeasonWeek:
    scoring_period: int
    game: PlayerWeek
    points: float | None


@dataclass(frozen=True)
class PlayerCard(NamedPlayer):
    status: str
    waiver_clears_at: datetime | None
    fantasy_team: str | None
    injury: str | None
    bye_week: int | None
    eligible: tuple[str, ...]
    locks: tuple[str, ...]
    percent_owned: float | None
    current_scoring_period: int
    projected_points: float | None
    freshness: Freshness
    current_period_points: float | None
    season_points: float | None
    rest_of_season: SeasonValue
    rest_of_season_freshness: Freshness
    weeks: tuple[SeasonWeek, ...]
    age_seconds: float


@dataclass(frozen=True)
class PlayerProjections(NamedPlayer):
    rest_of_season: SeasonValue
    rest_of_season_freshness: Freshness
    projections: Mapping[int, float | Literal["bye"] | None]
    freshness: Mapping[int, Freshness]
    estimated: Mapping[int, float]
    estimated_per_game: float | None
    if_out: tuple[OutEstimate, ...]
    if_out_withheld: str | None


PENDING: frozenset[Freshness] = frozenset(("likely stale", "unclear"))
"""Where a projection may still lack a game whose result is known, which is
where an estimate of what it will become applies."""


@dataclass(frozen=True)
class PlayerHistory:
    player_id: int
    weeks: Mapping[int, Mapping[datetime, float | None]]
    season: Mapping[datetime, float | None]
    rest_of_season: Mapping[datetime, float | None]
    statuses: Mapping[datetime, str | None]


@dataclass(frozen=True)
class RecordingGap:
    start: datetime
    end: datetime


@dataclass(frozen=True)
class ProjectionHistory:
    recorded_since: datetime | None
    last_polled: datetime | None
    gaps: tuple[RecordingGap, ...]
    players: tuple[PlayerHistory, ...]


@dataclass(frozen=True)
class TeamSimulationHistory:
    team_id: int
    draft_day: SimulationOdds | None
    title_chance: Mapping[datetime, float]
    bye_chance: Mapping[datetime, float]
    playoff_chance: Mapping[datetime, float]


@dataclass(frozen=True)
class SimulationHistory:
    recorded_since: datetime | None
    last_read: datetime | None
    teams: tuple[TeamSimulationHistory, ...]


GAP = 3 * POLL_INTERVAL
"""Two polls missed in a row, since polls run a little more than an interval
apart: one failed read is ordinary and dates a change no worse than ten
minutes, while a stretch past this is the installation down or ESPN refusing
it."""


MAX_HISTORY_CHANGES = 1000
"""The most changes one history returns. A change runs to at most about 50
characters as the runtime renders it, and the runtime cuts a result at 64,000."""


def _polled(at: float) -> datetime:
    # Whole seconds, since a poll dates a change no closer than the poll before.
    return datetime.fromtimestamp(int(at), UTC)


def _shown(
    figures: Iterable[tuple[float, float | None]],
) -> dict[datetime, float | None]:
    """Each change that moves the figure to the two places ESPN shows it. ESPN
    often revises a stat behind a projection without moving the league's
    points that far, and the record keeps every such revision."""
    shown: dict[datetime, float | None] = {}
    last: float | None | Literal["unseen"] = "unseen"
    for seen_at, points in figures:
        figure = None if points is None else round(points, 2)
        if figure != last:
            shown[_polled(seen_at)] = figure
            last = figure
    return shown


def _player_history(
    player_id: int,
    changes: Iterable[ProjectionChange],
    details: Iterable[PlayerChange],
    weeks: Sequence[int] | None,
    rules: Mapping[int, Rule],
) -> PlayerHistory:
    mine = [detail for detail in details if detail.player_id == player_id]
    # A history can hold a player's details from before it held his position.
    first_position = next(
        (detail.position_id for detail in mine if detail.position_id is not None), None
    )

    def position_ids(attempt_id: int) -> tuple[int, ...]:
        # The position the record held for him when the projection was seen,
        # or else the first it held, for the league's rules that score a
        # position apart. The search needs `details` oldest first.
        then = bisect_right(mine, attempt_id, key=lambda detail: detail.attempt_id)
        position_id = mine[then - 1].position_id if then else None
        if position_id is None:
            position_id = first_position
        if position_id is None:
            return ()
        return (position_id, LINEUP_SLOTS.get(position_id, position_id))

    by_split: dict[tuple[str, int | None], list[tuple[float, float | None]]] = {}
    for change in changes:
        if change.player_id == player_id:
            points = (
                None
                if change.stats is None
                else score(
                    change.stats,
                    rules,
                    position_ids=position_ids(change.attempt_id),
                )
            )
            by_split.setdefault((change.split, change.week), []).append(
                (change.seen_at, points)
            )
    shown = (
        sorted(week for split, week in by_split if week is not None)
        if weeks is None
        else sorted(set(weeks))
    )
    statuses: dict[datetime, str | None] = {}
    last: str | None | Literal["unseen"] = "unseen"
    for detail in mine:
        if detail.injury_status != last:
            statuses[_polled(detail.seen_at)] = detail.injury_status
            last = detail.injury_status
    return PlayerHistory(
        player_id=player_id,
        weeks={week: _shown(by_split.get((WEEK, week), ())) for week in shown},
        season=_shown(by_split.get((SEASON, None), ())),
        rest_of_season=_shown(by_split.get((REST_OF_SEASON, None), ())),
        statuses=statuses,
    )


def _team_simulation(
    team_id: int, changes: Iterable[SimulationChange]
) -> TeamSimulationHistory:
    draft_day: SimulationOdds | None = None
    runs: list[tuple[datetime, SimulationOdds]] = []
    for change in changes:
        if change.team_id != team_id:
            continue
        exact = simulation_odds(change.results)
        # ESPN's 4,000 seasons pin a chance down no closer than about a point,
        # so a finer move between runs is chance.
        odds = SimulationOdds(
            title_chance=round(exact.title_chance, 2),
            bye_chance=round(exact.bye_chance, 2),
            playoff_chance=round(exact.playoff_chance, 2),
        )
        if change.run == DRAFT_DAY:
            draft_day = odds
        else:
            runs.append((datetime.fromtimestamp(int(change.run_at), UTC), odds))

    def moves(figure: Callable[[SimulationOdds], float]) -> dict[datetime, float]:
        """Each run that moved the figure, since a settled one repeats run after
        run."""
        kept: dict[datetime, float] = {}
        last: float | None = None
        for ran_at, odds in runs:
            if figure(odds) != last:
                kept[ran_at] = last = figure(odds)
        return kept

    return TeamSimulationHistory(
        team_id=team_id,
        draft_day=draft_day,
        title_chance=moves(lambda odds: odds.title_chance),
        bye_chance=moves(lambda odds: odds.bye_chance),
        playoff_chance=moves(lambda odds: odds.playoff_chance),
    )


@dataclass(frozen=True)
class RosterSlot:
    slot: str
    player_id: int
    name: str
    position: str
    pro_team: str
    injury: str | None
    bye_week: int | None
    game: PlayerWeek
    eligible: tuple[str, ...]
    locks: tuple[str, ...]
    projected_points: float | None
    freshness: Freshness
    current_period_points: float | None


@dataclass(frozen=True)
class TeamRoster:
    team_id: int
    team_name: str
    owners: tuple[str, ...]
    is_yours: bool
    scoring_period: int
    players: tuple[RosterSlot, ...]


@dataclass(frozen=True)
class _SeasonPool:
    """What each player is projected for each week from the league's current
    one to its last, by week and player id, and what his weeks come to."""

    projections: Mapping[int, Mapping[int, float]]
    values: Mapping[int, SeasonValue]
    clubs: Mapping[tuple[int, int], Sequence[Player]]
    """The current week's players by NFL team and position."""

    def value(self, player_id: int) -> SeasonValue:
        return self.values.get(player_id, UNPROJECTED)


STATUS_NAMES = {
    "ONTEAM": "rostered",
    "FREEAGENT": "free agent",
    "WAIVERS": "waivers",
}


@dataclass(frozen=True)
class _LeagueNames:
    """What a row is written against, from the three reads that carry it."""

    teams: Mapping[int, Team]
    slots: Mapping[int, str]
    startable: Mapping[str, int]
    """The slots this league starts, by the name it starts them under, which is
    both what `eligible` is cut to and what names one to ask for."""

    seats: Mapping[str, int]
    """How many of each of those the league fields, by the same name."""

    nfl: NflSeasonSchedule
    current_scoring_period: int
    season_periods: range
    size: int
    """The teams the league is configured for, each fielding `seats`."""


def _refuse_outside_season(names: _LeagueNames, weeks: Iterable[int]) -> None:
    outside = sorted(set(weeks) - set(names.season_periods))
    if outside:
        season = names.season_periods
        raise ValueError(
            f"this league's season runs weeks {season[0]} to {season[-1]}, so "
            f"it has no week {', '.join(map(str, outside))}"
        )


def _seat_list(seats: Mapping[str, int]) -> str:
    """The seats a lineup is made of, one name per seat, so a league fielding
    two of a slot reads as two places to fill rather than one."""
    return ", ".join(
        name for name in sorted(seats) for _ in range(seats[name]) if seats[name]
    )


def _position(position_id: int) -> str:
    return POSITION_NAMES.get(position_id, f"position {position_id}")


def _abbrev(names: _LeagueNames, team_id: int) -> str:
    pro_team = names.nfl.teams.get(team_id)
    return f"NFL team {team_id}" if pro_team is None else pro_team.abbrev


def _bye_week(player: Player, names: _LeagueNames) -> int | None:
    pro_team = names.nfl.teams.get(player.pro_team_id)
    return None if pro_team is None else pro_team.bye_week


def _game(player: Player, names: _LeagueNames, scoring_period: int) -> PlayerWeek:
    week = names.nfl.team_week(player.pro_team_id, scoring_period)
    game = week.game
    if game is None:
        kind: Literal["bye", "not_published"] = (
            "bye" if week.kind is TeamWeekKind.BYE else "not_published"
        )
        return PlayerWeek(kind=kind, opponent=None, is_home=None, kickoff=None)
    return PlayerWeek(
        kind="scheduled",
        opponent=_abbrev(names, game.opponent_of(player.pro_team_id)),
        is_home=game.home_team_id == player.pro_team_id,
        kickoff=game.kickoff,
    )


def _eligible(player: Player, names: _LeagueNames) -> tuple[str, ...]:
    """Where this league's lineup could start him, which `position` does not
    settle: the flex slots admit different sets."""
    startable = set(names.startable.values())
    return tuple(
        slot_name(names.slots, slot)
        for slot in sorted(player.eligible_slots)
        if slot in startable
    )


def _locks(player: Player) -> tuple[str, ...]:
    return tuple(
        lock
        for lock, closed in (
            ("lineup", player.lineup_locked),
            ("roster", player.roster_locked),
            ("trade", player.trade_locked),
        )
        if closed
    )


def _roster_slot(
    entry: RosterEntry, names: _LeagueNames, freshness: FreshnessOf
) -> RosterSlot:
    player = entry.player
    return RosterSlot(
        slot=slot_name(names.slots, entry.lineup_slot_id),
        player_id=player.player_id,
        name=player.name,
        position=_position(player.default_position_id),
        pro_team=_abbrev(names, player.pro_team_id),
        injury=player.injury_status,
        bye_week=_bye_week(player, names),
        game=_game(player, names, names.current_scoring_period),
        eligible=_eligible(player, names),
        locks=_locks(player),
        projected_points=None if entry.projection is None else entry.projection.points,
        freshness=freshness(player.pro_team_id, player.default_position_id),
        current_period_points=None if entry.result is None else entry.result.points,
    )


def _points(line: StatLine | None) -> float | None:
    return None if line is None else line.points


def _folded(text: str) -> str:
    """Lowercased with accents and punctuation dropped, so `pineiro` meets
    `Piñeiro` and `aj` meets `A.J.`."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(
        character
        for character in decomposed
        if character.isalnum() or character.isspace()
    )


def _sort_key(
    player: Player,
    sort: PlayerSort,
    value: SeasonValue,
    *,
    season: int,
    week: int,
) -> tuple[float | None, ...]:
    """Highest first, so each figure is negated, and every figure is led by
    whether it is missing, so a player with none comes after all who have one."""

    def descending(figure: float | None) -> tuple[bool, float]:
        return figure is None, 0.0 if figure is None else -figure

    if sort == "owned":
        return descending(player.percent_owned)
    if sort == "week":
        return descending(
            _points(player.pregame_projection(season=season, scoring_period=week))
            or 0.0
        )
    if sort == "line_gap":
        return descending(value.line_gap)
    # Most of the pool is never projected above a line, and among them the
    # gap is what says who is nearest to it.
    return (
        *descending(value.expected_points_above_line),
        *descending(value.line_gap),
    )


def _listed_player(
    player: Player,
    names: _LeagueNames,
    *,
    season: int,
    week: int,
    freshness: FreshnessOf,
    season_freshness: FreshnessOf,
    value: SeasonValue,
    if_starter_out: OutEstimate | None,
) -> ListedPlayer:
    team = names.teams.get(player.on_team_id)
    return ListedPlayer(
        **vars(_named_player(player, names)),
        status=STATUS_NAMES.get(player.pool_status, player.pool_status),
        waiver_clears_at=player.waiver_clears_at,
        fantasy_team=None if team is None else team.name,
        injury=player.injury_status,
        game=_game(player, names, week),
        projected_points=_points(
            player.pregame_projection(season=season, scoring_period=week)
        ),
        freshness=freshness(player.pro_team_id, player.default_position_id),
        rest_of_season=value,
        rest_of_season_freshness=season_freshness(
            player.pro_team_id, player.default_position_id
        ),
        percent_owned=player.percent_owned,
        if_starter_out=if_starter_out,
    )


def _player_card(
    player: Player,
    names: _LeagueNames,
    *,
    season: int,
    age_seconds: float,
    freshness: FreshnessOf,
    season_freshness: FreshnessOf,
    value: SeasonValue,
) -> PlayerCard:
    team = names.teams.get(player.on_team_id)
    current = names.current_scoring_period
    return PlayerCard(
        **vars(_named_player(player, names)),
        status=STATUS_NAMES.get(player.pool_status, player.pool_status),
        waiver_clears_at=player.waiver_clears_at,
        fantasy_team=None if team is None else team.name,
        injury=player.injury_status,
        bye_week=_bye_week(player, names),
        eligible=_eligible(player, names),
        locks=_locks(player),
        percent_owned=player.percent_owned,
        current_scoring_period=current,
        projected_points=_points(
            player.pregame_projection(season=season, scoring_period=current)
        ),
        freshness=freshness(player.pro_team_id, player.default_position_id),
        current_period_points=_points(
            player.weekly_result(season=season, scoring_period=current)
        ),
        season_points=_points(player.season_result(season=season)),
        rest_of_season=value,
        rest_of_season_freshness=season_freshness(
            player.pro_team_id, player.default_position_id
        ),
        weeks=tuple(
            SeasonWeek(
                scoring_period=period,
                game=_game(player, names, period),
                points=_points(
                    player.weekly_result(season=season, scoring_period=period)
                ),
            )
            for period in names.season_periods
        ),
        age_seconds=age_seconds,
    )


def _team_roster(
    roster: Roster, names: _LeagueNames, *, your_team_id: int, freshness: FreshnessOf
) -> TeamRoster:
    team = names.teams[roster.team_id]
    entries = sorted(
        roster.entries,
        # Bench before IR falls out of ESPN's own numbering, 20 then 21.
        key=lambda entry: (
            entry.lineup_slot_id not in set(names.startable.values()),
            entry.lineup_slot_id,
            entry.player.player_id,
        ),
    )
    return TeamRoster(
        team_id=roster.team_id,
        team_name=team.name,
        owners=team.owners,
        is_yours=roster.team_id == your_team_id,
        scoring_period=names.current_scoring_period,
        players=tuple(_roster_slot(entry, names, freshness) for entry in entries),
    )


@dataclass(frozen=True)
class SlotPlacement:
    slot: str
    player_id: int | None
    """Nothing where the seat is to be left empty, which the platform accepts."""


@dataclass(frozen=True)
class LineupChange(NamedPlayer):
    from_slot: str
    to_slot: str


@dataclass(frozen=True)
class LineupResult:
    """A lineup write, with every slot named the way the roster names it."""

    outcome: WriteOutcome
    moves: tuple[LineupChange, ...]
    transaction_id: str | None
    reason: LineupWriteReason | None
    detail: str | None


@dataclass(frozen=True)
class TradedPlayer(NamedPlayer):
    from_team_id: int
    to_team_id: int


@dataclass(frozen=True)
class TradeResult:
    """One trade action, and what became of it."""

    outcome: WriteOutcome
    offer: tuple[TradedPlayer, ...]
    transaction_id: str | None
    reason: TradeWriteReason | None
    detail: str | None


@dataclass(frozen=True)
class AcquisitionResult:
    """An add, a drop, or a claim, and what became of it."""

    outcome: WriteOutcome
    added: NamedPlayer | None
    dropped: NamedPlayer | None
    transaction_id: str | None
    reason: AcquisitionWriteReason | None
    detail: str | None


@dataclass(frozen=True)
class ClaimsResult:
    """A claim withdrawn or a team's claims reordered, and what became of it."""

    outcome: WriteOutcome
    transaction_id: str | None
    reason: AcquisitionWriteReason | None
    detail: str | None


@dataclass(frozen=True)
class DraftResultPick:
    overall_pick_number: int
    round_number: int
    round_pick_number: int
    team_id: int
    player_id: int
    name: str | None
    slot: str
    made_by: str


@dataclass(frozen=True)
class DraftResults:
    drafted: bool
    slot_count: int
    picks: tuple[DraftResultPick, ...]


def _draft_result_pick(
    pick: DraftPick, players: Mapping[int, NamedPlayer]
) -> DraftResultPick:
    made = pick.auto_draft_type_id
    return DraftResultPick(
        overall_pick_number=pick.overall_pick_number,
        round_number=pick.round_number,
        round_pick_number=pick.round_pick_number,
        team_id=pick.team_id,
        player_id=pick.player_id,
        name=_named(players, pick.player_id).name,
        slot=slot_name(LINEUP_SLOT_NAMES, pick.lineup_slot_id),
        made_by=AUTO_DRAFT_NAMES.get(made, f"auto draft type {made}"),
    )


@dataclass(frozen=True)
class MatchupSideRow:
    team_id: int
    team_name: str
    is_yours: bool
    points: float
    projected_points: float | None
    pregame_projected_points: float | None
    win_probability: float | None


@dataclass(frozen=True)
class MatchupRow:
    matchup_id: int
    playoff_bracket: str | None
    winner: str
    home: MatchupSideRow
    away: MatchupSideRow | None


@dataclass(frozen=True)
class MatchupReport:
    matchup_period: int
    scoring_periods: tuple[int, ...]
    is_current: bool
    matchups: tuple[MatchupRow, ...]


@dataclass(frozen=True)
class BoxScoreRow:
    slot: str
    player_id: int | None
    name: str | None
    position: str | None
    pro_team: str | None
    projected_points: float | None
    freshness: Freshness | None
    """Nothing on a seat nobody filled."""
    points: float | None


@dataclass(frozen=True)
class BoxScoreTeam:
    team_id: int
    team_name: str
    is_yours: bool
    points: float | None
    projected_points: float | None
    lineup: tuple[BoxScoreRow, ...]


@dataclass(frozen=True)
class BoxScoreReport:
    matchup_period: int
    week: int
    home: BoxScoreTeam
    away: BoxScoreTeam | None


@dataclass(frozen=True)
class Fixture:
    home_team_id: int
    home_team: str
    away_team_id: int | None
    away_team: str | None
    involves_you: bool
    playoff_bracket: str | None


@dataclass(frozen=True)
class SchedulePeriod:
    matchup_period: int
    scoring_periods: tuple[int, ...]
    fixtures: tuple[Fixture, ...]


@dataclass(frozen=True)
class RemainingSchedule:
    current_matchup_period: int
    regular_season_matchup_periods: int
    periods: tuple[SchedulePeriod, ...]


@dataclass(frozen=True)
class TransactionMove:
    action: str
    player_id: int
    name: str | None
    position: str | None
    pro_team: str | None
    from_team_id: int
    from_team: str | None
    to_team_id: int
    to_team: str | None
    from_slot: str | None
    to_slot: str | None


@dataclass(frozen=True)
class PendingTransaction:
    transaction_id: str
    stage: str
    team_id: int
    team_name: str
    is_yours: bool
    scoring_period: int
    bid_amount: int | None
    claim_order: int | None
    proposed_at: datetime
    processes_at: datetime | None
    expires_at: datetime | None
    moves: tuple[TransactionMove, ...]


type ActivityKind = Literal[
    "add_drop", "waiver_claim", "trade", "settings", "lineup", "draft"
]

DEFAULT_ACTIVITY_KINDS: tuple[ActivityKind, ...] = (
    "add_drop",
    "waiver_claim",
    "trade",
    "settings",
)
"""What a question about the league's activity is nearly always about. A
lineup change and a draft pick each file a record of their own, and a draft
alone is one per pick."""

FEED_KINDS = frozenset({"trade", "settings"})
"""The kinds the activity feed adds to: what changed in the league's settings,
and the players and end of a trade between two other teams."""


@dataclass(frozen=True)
class VetoVoteRow:
    team_id: int
    team_name: str
    at: datetime


@dataclass(frozen=True)
class ActivityRow:
    transaction_id: str
    kind: str
    outcome: str
    detail: str | None
    team_id: int | None
    team_name: str | None
    is_yours: bool
    scoring_period: int | None
    filed_at: datetime
    settled_at: datetime | None
    due_at: datetime | None
    accepted_at: datetime | None
    veto_votes: tuple[VetoVoteRow, ...]
    bid_amount: int | None
    moves: tuple[TransactionMove, ...]


@dataclass(frozen=True)
class HeadToHead:
    opponent_team_id: int
    record: WinLoss


@dataclass(frozen=True)
class StandingsRow:
    team_id: int
    name: str
    abbrev: str
    owners: tuple[str, ...]
    record: TeamRecord
    division: str | None
    division_record: WinLoss | None
    head_to_head: tuple[HeadToHead, ...]
    playoff_seed: int
    waiver_rank: int
    transactions_locked: bool
    is_yours: bool
    weekly_scores: tuple[WeekScore, ...]
    playoff_outlook: PlayoffSimulation | None


def _team_name(team_id: int, teams: Mapping[int, Team]) -> str:
    return f"team {team_id}" if (team := teams.get(team_id)) is None else team.name


def _matchup_side(
    side: MatchupSide, teams: Mapping[int, Team], *, your_team_id: int
) -> MatchupSideRow:
    return MatchupSideRow(
        team_id=side.team_id,
        team_name=_team_name(side.team_id, teams),
        is_yours=side.team_id == your_team_id,
        points=side.points,
        projected_points=side.projected_points,
        pregame_projected_points=side.pregame_projected_points,
        win_probability=side.win_probability,
    )


def _matchup_row(
    matchup: Matchup, teams: Mapping[int, Team], *, your_team_id: int
) -> MatchupRow:
    return MatchupRow(
        matchup_id=matchup.matchup_id,
        playoff_bracket=matchup.bracket,
        winner=matchup.winner,
        home=_matchup_side(matchup.home, teams, your_team_id=your_team_id),
        away=(
            None
            if matchup.away is None
            else _matchup_side(matchup.away, teams, your_team_id=your_team_id)
        ),
    )


def _lineup_row(
    entry: LineupEntry, names: _LeagueNames, freshness: FreshnessOf
) -> BoxScoreRow:
    return BoxScoreRow(
        slot=slot_name(names.slots, entry.lineup_slot_id),
        player_id=entry.player_id,
        name=entry.name,
        position=_position(entry.default_position_id),
        pro_team=_abbrev(names, entry.pro_team_id),
        projected_points=_points(entry.projection),
        freshness=freshness(entry.pro_team_id, entry.default_position_id),
        points=_points(entry.result),
    )


def _box_score_team(
    side: BoxScoreSide,
    names: _LeagueNames,
    *,
    your_team_id: int,
    freshness: FreshnessOf,
) -> BoxScoreTeam:
    starting = set(names.startable.values())
    filled = Counter(entry.lineup_slot_id for entry in side.lineup)
    placed = [
        (entry.lineup_slot_id, _lineup_row(entry, names, freshness))
        for entry in sorted(side.lineup, key=lambda entry: entry.player_id)
    ]
    # ESPN sends nothing for a seat nobody filled.
    unfilled = [
        (
            slot,
            BoxScoreRow(
                slot=name,
                player_id=None,
                name=None,
                position=None,
                pro_team=None,
                projected_points=None,
                freshness=None,
                points=None,
            ),
        )
        for name, slot in names.startable.items()
        for _ in range(names.seats[name] - filled[slot])
    ]
    rows = sorted(
        placed + unfilled,
        # Bench before IR falls out of ESPN's own numbering, 20 then 21.
        key=lambda row: (row[0] not in starting, row[0]),
    )
    return BoxScoreTeam(
        team_id=side.team_id,
        team_name=side.team_name,
        is_yours=side.team_id == your_team_id,
        points=side.points,
        projected_points=side.projected_points,
        lineup=tuple(row for _, row in rows),
    )


def _fixture(
    matchup: Matchup, teams: Mapping[int, Team], *, your_team_id: int
) -> Fixture:
    away = None if matchup.away is None else matchup.away.team_id
    return Fixture(
        home_team_id=matchup.home.team_id,
        home_team=_team_name(matchup.home.team_id, teams),
        away_team_id=away,
        away_team=None if away is None else _team_name(away, teams),
        involves_you=your_team_id in {matchup.home.team_id, away},
        playoff_bracket=matchup.bracket,
    )


def _named(players: Mapping[int, NamedPlayer], player_id: int) -> NamedPlayer:
    return players.get(player_id) or NamedPlayer(
        player_id=player_id, name=None, position=None, pro_team=None
    )


def _named_player(player: Player, names: _LeagueNames) -> NamedPlayer:
    return NamedPlayer(
        player_id=player.player_id,
        name=player.name,
        position=_position(player.default_position_id),
        pro_team=_abbrev(names, player.pro_team_id),
    )


def _holder(team_id: int, teams: Mapping[int, Team]) -> str | None:
    return None if team_id == FREE_AGENCY else _team_name(team_id, teams)


def _move(
    item: TransactionItem, names: _LeagueNames, players: Mapping[int, NamedPlayer]
) -> TransactionMove:
    player = _named(players, item.player_id)
    lineup = item.action == LINEUP_ITEM
    return TransactionMove(
        action=item.action,
        player_id=item.player_id,
        name=player.name,
        position=player.position,
        pro_team=player.pro_team,
        from_team_id=item.from_team_id,
        from_team=_holder(item.from_team_id, names.teams),
        to_team_id=item.to_team_id,
        to_team=_holder(item.to_team_id, names.teams),
        from_slot=slot_name(names.slots, item.from_lineup_slot_id) if lineup else None,
        to_slot=slot_name(names.slots, item.to_lineup_slot_id) if lineup else None,
    )


def _moves(
    transaction: Transaction,
    names: _LeagueNames,
    players: Mapping[int, NamedPlayer],
) -> tuple[TransactionMove, ...]:
    return tuple(_move(item, names, players) for item in transaction.items)


def _pending_transaction(
    transaction: Transaction,
    names: _LeagueNames,
    players: Mapping[int, NamedPlayer],
    *,
    your_team_id: int,
    bids: bool,
) -> PendingTransaction:
    return PendingTransaction(
        transaction_id=transaction.transaction_id,
        stage=transaction.stage,
        team_id=transaction.team_id,
        team_name=_team_name(transaction.team_id, names.teams),
        is_yours=transaction.team_id == your_team_id,
        scoring_period=transaction.scoring_period,
        # Zero is a bid a league with no minimum accepts, so what decides
        # whether there is one to report is the league's own budget setting
        # rather than the amount.
        bid_amount=transaction.bid_amount if bids else None,
        claim_order=(
            transaction.claim_order if transaction.stage == WAIVER_CLAIM else None
        ),
        proposed_at=transaction.proposed_at,
        processes_at=transaction.processed_at,
        expires_at=transaction.lapses_at,
        moves=_moves(transaction, names, players),
    )


def _activity_row(
    activity: Activity,
    names: _LeagueNames,
    players: Mapping[int, NamedPlayer],
    *,
    your_team_id: int,
    bids: bool,
) -> ActivityRow:
    record = activity.record
    return ActivityRow(
        transaction_id=activity.transaction_id,
        kind=activity.kind,
        outcome=activity.outcome,
        detail=activity.detail,
        team_id=record.team_id,
        team_name=_team_name(record.team_id, names.teams),
        is_yours=record.team_id == your_team_id,
        scoring_period=record.scoring_period,
        filed_at=record.proposed_at,
        settled_at=activity.settled_at,
        due_at=activity.due_at,
        accepted_at=activity.accepted_at,
        veto_votes=tuple(
            VetoVoteRow(
                team_id=vote.team_id,
                team_name=_team_name(vote.team_id, names.teams),
                at=vote.at,
            )
            for vote in activity.veto_votes
        ),
        bid_amount=record.bid_amount if bids else None,
        moves=_moves(record, names, players),
    )


def _settings_row(
    topic: ActivityTopic, names: _LeagueNames, *, your_team_id: int
) -> ActivityRow:
    author = (
        author_team(topic.messages[0], names.teams.values()) if topic.messages else None
    )
    changes = (
        describe_setting(
            message,
            team=lambda team_id: _team_name(team_id, names.teams),
            quote=json.dumps,
        )
        for message in topic.messages
    )
    at = topic.occurred_at or datetime.min.replace(tzinfo=UTC)
    return ActivityRow(
        transaction_id=topic.topic_id,
        kind="settings",
        outcome="changed",
        detail="; ".join(changes),
        team_id=None if author is None else author.team_id,
        team_name=None if author is None else author.name,
        is_yours=author is not None and author.team_id == your_team_id,
        scoring_period=None,
        filed_at=at,
        settled_at=at,
        due_at=None,
        accepted_at=None,
        veto_votes=(),
        bid_amount=None,
        moves=(),
    )


def open_connection() -> EspnHttpClient:
    return EspnHttpClient(credentials=read_credentials, cache=open_espn_cache())


def open_probe(credentials: EspnCredentials) -> EspnHttpClient:
    """A client for one pair, reaching no shared cache: a check has to be
    answered by ESPN under the pair being checked."""
    return EspnHttpClient(credentials=lambda: credentials)


async def set_credentials(
    candidate: EspnCredentials,
    probe: Callable[[EspnCredentials], EspnHttpClient] = open_probe,
) -> ConnectionStatus:
    """Install `candidate`, already accepted by `staged_credentials`, as the
    ESPN cookies this installation authenticates with.

    The pair in place is replaced only once ESPN accepts the new one, and
    survives every other outcome. Where a league is already bound, a pair that
    no longer manages its recorded team is refused too, so a rotation cannot
    quietly move the installation to another account. Nothing submitted comes
    back.
    """
    client = probe(candidate)
    try:
        checked = await check_credentials(client)
        bound = bound_league()
        if checked.health == "valid" and bound is not None:
            # A league is only read here to protect one already bound: an
            # unbound installation has nothing this could invalidate.
            checked = await check_connection(
                client,
                season=bound.season,
                league_id=bound.league_id,
                swid=candidate.swid,
                expected_team_id=bound.team_id,
            )
    finally:
        await client.aclose()
    if checked.health == "valid":
        install_credentials(candidate)
    return _status(checked)


FRESHNESS_MAX_AGE = 300.0
"""Seconds the whole pool's read behind a freshness check is reused for. ESPN
publishes the batches that change the answer a few times a day."""


SEASON_MAX_AGE = 300.0
"""Seconds each week's whole pool, read for the rest of the season's figures,
is reused for. A later week's projections move when ESPN takes in a game, in
batches a few times a day."""


def build_server(
    connect: Callable[[], EspnHttpClient] = open_connection,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> MCPServer:
    server = Server(name="espn-fantasy", version=version("espn-fantasy-mcp"))
    espn = connect()
    # A settled week stays settled, so it is not read again.
    settled_weeks: set[int] = set()
    snapshots: list[SqliteProjectionSnapshots] = []

    def taken(
        season: int, week: int, nfl: NflSeasonSchedule
    ) -> Mapping[int, ProjectionSnapshot]:
        """The week's games' final-whistle snapshots, which the events service
        takes, and none where it has taken none or its file cannot be read."""
        try:
            if not snapshots:
                snapshots.append(open_snapshots())
        except (OSError, UnknownSchema, sqlite3.Error):
            return {}
        return snapshots[0].read(
            season=season,
            game_ids=set(nfl.game_ids(week)),
        )

    async def freshness_for(
        installation: Installation, names: _LeagueNames, *, weeks: Iterable[int]
    ) -> Callable[[int], FreshnessOf]:
        """For each of `weeks`, whether a projection for it has taken in its
        player's most recent game, from one read at most. A week's own
        projection is the one in force before its games, so it waits on the
        week before, which settles first."""

        def settled(team: int, position: int) -> Freshness:
            return "settled"

        def unchecked(team: int, position: int) -> Freshness:
            return "unchecked"

        now = clock()
        played = played_week(names.nfl, now)
        if (
            played is None
            or played in settled_weeks
            or all(week <= played for week in weeks)
        ):
            return lambda week: settled
        later: FreshnessOf = unchecked
        try:
            read = await read_template_players(
                espn,
                season=installation.season,
                scoring_period=played,
                also_projected=range(
                    played + 1, min(played + COMING_WEEKS, LAST_PROJECTED_WEEK) + 1
                ),
                recent_results=FEWEST_RECENT_RESULTS,
                max_age=FRESHNESS_MAX_AGE,
            )
        except EspnTransportError:
            pass
        else:
            assessment = assess(
                read.players,
                names.nfl,
                season=installation.season,
                week=played,
                now=now,
                snapshots=taken(installation.season, played, names.nfl),
            )
            if assessment is not None:
                if assessment.settled:
                    settled_weeks.add(played)
                later = assessment.of
        return lambda week: later if week > played else settled

    held_pools: dict[int, tuple[int, datetime, _SeasonPool]] = {}

    async def season_pool(
        installation: Installation, names: _LeagueNames
    ) -> _SeasonPool:
        """Every player's weeks from the one the league is on to its last,
        against the lines the whole pool draws each week. A league answers one
        week's projections a read, so this is a read of the pool per week."""
        now = clock()
        held = held_pools.get(installation.league_id)
        if (
            held is not None
            and held[0] == names.current_scoring_period
            and (now - held[1]).total_seconds() < SEASON_MAX_AGE
        ):
            return held[2]
        reads = await asyncio.gather(
            *(
                read_players(
                    espn,
                    season=installation.season,
                    league_id=installation.league_id,
                    scoring_period=period,
                    limit=None,
                    recent_results=FEWEST_RECENT_RESULTS,
                    max_age=SEASON_MAX_AGE,
                )
                for period in names.season_periods
                if period >= names.current_scoring_period
            )
        )
        seats = {names.startable[name]: count for name, count in names.seats.items()}
        lines: dict[int, Mapping[Position, float]] = {}
        weeks: dict[int, tuple[Position, list[ProjectedWeek]]] = {}
        projections: dict[int, dict[int, float]] = {}
        clubs: dict[tuple[int, int], list[Player]] = {}
        for read in reads:
            period = read.scoring_period
            projected = projections.setdefault(period, {})
            candidates = []
            for player in read.players:
                if period == names.current_scoring_period:
                    clubs.setdefault(
                        (player.pro_team_id, player.default_position_id), []
                    ).append(player)
                position = POSITIONS.get(player.default_position_id)
                points = _points(
                    player.pregame_projection(
                        season=installation.season, scoring_period=period
                    )
                )
                if points is not None:
                    projected[player.player_id] = points
                week = names.nfl.team_week(player.pro_team_id, period)
                # A defence carries a projection in its bye week too.
                if position is None or points is None or week.kind is TeamWeekKind.BYE:
                    continue
                candidates.append(
                    LineCandidate(
                        position=position,
                        slots=frozenset(player.eligible_slots),
                        projection=points,
                    )
                )
                kickoff = None if week.game is None else week.game.kickoff
                if kickoff is None or kickoff > now:
                    weeks.setdefault(player.player_id, (position, []))[1].append(
                        ProjectedWeek(scoring_period=period, points=points)
                    )
            lines[period] = starter_lines(candidates, seats=seats, teams=names.size)
        pool = _SeasonPool(
            projections=projections,
            values={
                player_id: season_value(position, played, lines=lines)
                for player_id, (position, played) in weeks.items()
            },
            clubs=clubs,
        )
        held_pools[installation.league_id] = (names.current_scoring_period, now, pool)
        return pool

    async def backup_estimates(
        installation: Installation,
        names: _LeagueNames,
        pool: _SeasonPool,
        starters: Sequence[Player],
    ) -> tuple[dict[int, tuple[OutEstimate, ...]], dict[int, str]]:
        """What ESPN can be expected to project each starter's replacement for
        the week the league is on if it rules him out, and why each player
        given none gets none. Each club's last game week is read only where
        someone may get one."""
        season, week = installation.season, names.current_scoring_period
        now = clock()
        estimates: dict[int, tuple[OutEstimate, ...]] = {}
        refused: dict[int, str] = {}
        mates: dict[int, list[Player]] = {}
        for starter in starters:
            mates[starter.player_id] = [
                player
                for player in pool.clubs.get(
                    (starter.pro_team_id, starter.default_position_id), ()
                )
                if player.player_id != starter.player_id
            ]
            reason = withheld(
                starter,
                mates[starter.player_id],
                season=season,
                week=week,
                nfl=names.nfl,
                now=now,
            )
            if reason is not None:
                refused[starter.player_id] = reason
        eligible = [starter for starter in starters if starter.player_id not in refused]
        if not eligible:
            return estimates, refused
        defences = {
            team_id: players[0]
            for (team_id, position_id), players in pool.clubs.items()
            if position_id == 16 and players
        }
        last_games = {
            starter.player_id: game
            for starter in eligible
            if (game := last_game(starter.pro_team_id, week=week, nfl=names.nfl))
        }
        earlier = sorted({game.scoring_period for game in last_games.values()})
        replaced = {
            starter.player_id: quarterback
            for starter in eligible
            if starter.default_position_id == 1
            and starter.player_id in last_games
            and (
                quarterback := replacement(
                    starter, mates[starter.player_id], season=season, week=week
                )
            )
            is not None
        }
        # The whole pool rather than the clubs' ids: a club's skill group and
        # its opponents' defences, over every starter in doubt, run to hundreds
        # of ids, more than one filter header is known to carry.
        league, reads = await asyncio.gather(
            read_league(espn, season=season, league_id=installation.league_id),
            asyncio.gather(
                *(
                    read_players(
                        espn,
                        season=season,
                        league_id=installation.league_id,
                        scoring_period=then,
                        limit=None,
                        recent_results=FEWEST_RECENT_RESULTS,
                        results_of=names.nfl.game_ids(then),
                        max_age=SEASON_MAX_AGE,
                    )
                    for then in earlier
                )
            ),
        )
        past = {
            read.scoring_period: {player.player_id: player for player in read.players}
            for read in reads
        }
        # Only a first week of an absence reads a replacement's own history.
        first_weeks = {
            starter_id: quarterback
            for starter_id, quarterback in replaced.items()
            if was_projected(
                starter_id,
                past,
                season=season,
                week=last_games[starter_id].scoring_period,
            )
        }
        histories = await asyncio.gather(
            *(
                passer_history(
                    espn,
                    player_id=quarterback.player_id,
                    season=season,
                    week=week,
                    through=last_games[starter_id].scoring_period,
                    max_age=SEASON_MAX_AGE,
                )
                for starter_id, quarterback in first_weeks.items()
            )
        )
        known = {
            quarterback.player_id: own
            for quarterback, own in zip(first_weeks.values(), histories, strict=True)
            if own is not None
        }
        rules = scoring(league.scoring_rules)
        for starter in eligible:
            found = backup_estimate(
                starter,
                mates[starter.player_id],
                club=[
                    player
                    for position_id in OFFENCE
                    for player in pool.clubs.get((starter.pro_team_id, position_id), ())
                ],
                defences=defences,
                season=season,
                week=week,
                nfl=names.nfl,
                past=past,
                rules=rules,
                named=lambda player: _named_player(player, names),
                histories=known,
            )
            if isinstance(found, str):
                refused[starter.player_id] = found
            else:
                estimates[starter.player_id] = found
        return estimates, refused

    @server.tool()
    async def espn_get_auth_status() -> ConnectionStatus:
        """Whether this installation reaches its ESPN league, asked of ESPN now.

        `not_configured`: no credentials, or no league bound to them. `detail`
        says which half is missing. Credentials are installed from the owner's
        message carrying them, and `espn_set_league` binds the league.
        `valid`: the pair is live, ESPN opened the bound league with it, and it
        owns the team recorded there. `league` names what it opened.
        `invalid`: ESPN refused the pair outright, or the pair owns another
        team in the league, or it owns none at all, which is what a reassigned
        team or an account removed from the league looks like.
        `suspected_invalid`: ESPN refused without saying why, which a stale
        pair would explain and so would ESPN pushing back on the client.
        `upstream_unavailable`: ESPN gave no usable answer, which is no
        evidence about the credentials.
        `unknown`: nothing was learned, because ESPN was not asked or answered
        about something else. Asking again later is the move; nothing the owner
        supplies changes it.
        """
        try:
            credentials = read_credentials()
        except NotConfigured as absent:
            return ConnectionStatus(
                status="not_configured", detail=absent.detail, league=None
            )
        try:
            installation = read_installation()
        except NotConfigured as absent:
            # Read alone, a missing league looks like a missing connection and
            # sends the owner back for cookies that are already installed.
            return ConnectionStatus(
                status="not_configured",
                detail=f"the ESPN cookies are installed, but {absent.detail}",
                league=None,
            )
        # The adapter's own client, so repeated status calls answer under the
        # request budget and the cooldown that stop this knocking at an ESPN
        # already pushing back.
        checked = await check_connection(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            swid=credentials.swid,
            expected_team_id=installation.team_id,
        )
        return _status(checked)

    @server.tool()
    async def espn_list_leagues() -> tuple[FantasyLeague, ...]:
        """Every fantasy-football league the installed credentials hold a team in.

        What the owner picks from before a league is bound, and the only place
        `league_id` comes from. `season` is the season each entry belongs to, so
        a league played several years running appears once per season, and
        `is_commissioner` says whether this account runs that league.

        No team name: ESPN does not report one here, and reading the league
        itself is what names the team. Reports what the account's own profile
        claims, which ESPN serves to anyone holding the `SWID`, so a league
        listed here is still opened and verified before anything is bound.
        """
        credentials = read_credentials()
        return await read_fan_leagues(espn, swid=credentials.swid)

    @server.tool()
    async def espn_set_league(league_id: int) -> ConnectionStatus:
        """Bind this installation to one of the leagues it can see, once.

        `league_id` comes from `espn_list_leagues`, and the season and the team
        come with it rather than being asked for: where that league was played
        across several seasons, the newest of them is the one bound. Nothing is
        bound unless ESPN opens that league with the installed pair and the
        `SWID` owns a team in it.

        Available only while nothing is bound. The owner replaces credentials
        by sending fresh cookies, which leaves the binding alone;
        moving the installation to a different league is not something this
        can do.
        """
        if is_bound():
            raise ValueError(
                "this installation is already bound to a league; "
                "fresh cookies from the owner replace the pair it uses"
            )
        credentials = read_credentials()
        return _status(
            await bind_league(espn, swid=credentials.swid, league_id=league_id)
        )

    @server.tool()
    async def espn_get_league_overview() -> LeagueOverview:
        """This league's identity, and where its season currently stands.

        `current_scoring_period` is the week the league is on, and the week to
        ask other reads for. `current_matchup_period` is the matchup that week
        belongs to, and the two part company wherever a matchup covers more
        than one week, so neither stands in for the other.
        `first_scoring_period` and `final_scoring_period` bound the league's
        own season, which need not run to the end of the NFL's.

        `size` is the team count the league is configured for, a cap rather
        than a count of the teams that filled it.

        `next_waiver_run` is the soonest time any player now on waivers
        clears, and so the next run a claim processes at. It is null where
        nobody is on waivers or the league has none.

        `weeks` holds the NFL kickoffs of the week before the current one, the
        current one, and the one after, within the season. Each kickoff counts
        the games starting then, and `untimed_games` those the NFL has not
        timed yet.
        """
        installation = read_installation()
        season, league_id = installation.season, installation.league_id
        league = await read_league(espn, season=season, league_id=league_id)
        nfl = await read_nfl_season_schedule(
            espn, season=season, max_age=NFL_SCHEDULE_MAX_AGE
        )
        waivers = await read_players(
            espn,
            season=season,
            league_id=league_id,
            scoring_period=league.current_scoring_period,
            pool_statuses=("WAIVERS",),
        )
        current = league.current_scoring_period
        return LeagueOverview(
            league_id=league.league_id,
            name=league.name,
            season=league.season,
            size=league.size,
            current_scoring_period=league.current_scoring_period,
            current_matchup_period=league.current_matchup_period,
            first_scoring_period=league.first_scoring_period,
            final_scoring_period=league.final_scoring_period,
            playoff_team_count=league.playoff_team_count,
            is_active=league.is_active,
            next_waiver_run=min(
                (
                    player.waiver_clears_at
                    for player in waivers.players
                    if player.waiver_clears_at is not None
                ),
                default=None,
            ),
            weeks=tuple(
                _week_kickoffs(nfl, period)
                for period in (current - 1, current, current + 1)
                if league.first_scoring_period <= period <= league.final_scoring_period
            ),
        )

    @server.tool()
    async def espn_get_league_settings() -> LeagueSettings:
        """The rules this league enforces, as ESPN holds them.

        `scoring_type` is ESPN's own token for how a matchup is decided, and
        `scoring` carries one entry per category the league scores, named as
        ESPN's own scoring page names it. `points` is awarded per unit of that
        category. `by_position` scores it differently for the positions it
        names, and most defensive categories are scored that way alone, with
        `points` left at zero: reading `points` by itself gives a defence
        nothing on those. `is_reverse` marks a category settled by league
        ranking rather than by the stat, where `points` is not points per
        unit. A category this does not name arrives as `stat 240`.

        `lineup.slots` is how many of each slot a team carries, and a slot the
        league does not field is absent rather than present at zero. `Bench`
        and `IR` hold a player without starting one, and every other slot
        scores. `OP` is the only starting slot besides `QB` that a
        quarterback is eligible for, so those two counts together are how many
        quarterbacks the lineup can start, and `FLEX` takes none. A slot
        arriving as `slot 22` is one nothing here has decoded: what it admits
        is unknown, and that quarterback count cannot be read off a lineup
        fielding one. `lineup.lineup_lock` and `lineup.roster_lock` are ESPN's
        own tokens for when a started player and the roster itself lock, and a
        league may set the roster one coarser than the lineup one.

        `acquisition.acquisition_type` is the only field saying whether the
        league runs waivers at all rather than straight free agency. Every
        other field in the block stays populated either way, the budget and
        the minimum bid included where `uses_acquisition_budget` is false, so
        a figure there is no evidence the league spends one. `waiver_hours` is
        how long a player sits, a duration and not an hour of day. When a
        claim processes is not a setting: `espn_get_league_overview` reports
        the next waiver run. A claiming team drops to last whichever way
        `waiver_order_reset` is set; true also rebuilds the order from the
        reverse of the playoff seeding as each fantasy week opens.
        `matchup_limit_per_scoring_period` says which of the two windows an
        acquisition cap is spent over, and they differ wherever a matchup
        covers more than one week. `locks_teams_not_eligible_for_place` is the
        place behind the league's playoff transaction lock, null where the
        league locks no team.

        `trade.deadline` is a moment. `trade.review_window_hours` and
        `trade.veto_votes_required` are independent numbers: ESPN reports no
        review mode anywhere in these settings, and this pair does not encode
        one. A window of zero is a setting a league can hold rather than a
        sign that review is switched off.

        `standings.seeding_tiebreaker` is the criterion the league separates
        teams tied on record by first, before ESPN's fixed sequence. The two
        matchup tie rules decide a level score in the regular season and in
        the playoffs, `NONE` leaving it a tie, and `compares` names the slot or
        stat a rule compares. `consolation_ladder` is whether the teams that
        miss the playoffs play on through the playoff weeks.

        A limit that is null is no limit, wherever one appears. The remaining
        tokens are ESPN's own.
        """
        installation = read_installation()
        league = await read_league(
            espn, season=installation.season, league_id=installation.league_id
        )
        return LeagueSettings(
            scoring_type=league.scoring_type,
            scoring=tuple(_scoring_line(rule) for rule in league.scoring_rules),
            lineup=_lineup_rules(league.roster),
            acquisition=league.acquisition,
            trade=league.trade,
            standings=league.standings,
        )

    @server.tool()
    async def espn_get_standings() -> tuple[StandingsRow, ...]:
        """Every team in the league, ordered by the standing ESPN publishes.

        The order is `playoff_seed`, which ESPN publishes before a game has
        been played. Where ESPN has not seeded the league it is zero on every
        team, and this order falls back to ESPN's own listing, which is not a
        ranking. A record of all zeroes is a season that has not started
        rather than a read that came back empty.

        `is_yours` marks the team this installation manages. `team_id` is
        what matches a row to its roster in `espn_get_all_rosters`; `abbrev`
        is not unique, so two teams may carry the same one. `owners` are the
        names ESPN holds for the team's owners, as typed, so one can be a
        placeholder; it is empty where ESPN reports no owner. `waiver_rank`
        is the team's place in the waiver order, `1` at the front.
        `transactions_locked` is ESPN's own lock on the team's adds, drops and
        trades.

        `weekly_scores` is what the team scored in each week ESPN has
        settled, in order. The week in progress is not there, and neither is
        a matchup period covering two weeks, whose score is a total over both.

        `head_to_head` is the team's regular-season record against each
        opponent it has met, by `opponent_team_id`. `division` and
        `division_record` are null in a league without divisions; elsewhere
        the record is ESPN's count against the rest of the team's division.

        `playoff_outlook` is ESPN's own. `clinch` is `UNKNOWN` while nothing
        is settled and `ELIMINATED` once the playoffs are out of reach, and
        otherwise names what the team has secured: `PLAYOFFS` a berth,
        `DIVISION` its division, `TOP_SEED` the first seed, each with a `_BYE`
        suffix where a first-round bye comes with it, and `BYE` alone.
        `playoff_chance` runs from 0 to 1, and `likely_record` is the final
        regular-season record ESPN's simulation lands on most often.
        `playoff_outlook` is null where ESPN sent none.
        """
        installation = read_installation()
        schedule, teams = await schedule_and_teams(installation)

        def row(team: Team) -> StandingsRow:
            division = schedule.division_name(team.division_id)
            return StandingsRow(
                team_id=team.team_id,
                name=team.name,
                abbrev=team.abbrev,
                owners=team.owners,
                record=team.record,
                division=division,
                division_record=None if division is None else team.division_record,
                head_to_head=tuple(
                    HeadToHead(opponent_team_id=opponent, record=record)
                    for opponent, record in sorted(
                        schedule.head_to_head(team.team_id).items()
                    )
                ),
                playoff_seed=team.playoff_seed,
                waiver_rank=team.waiver_rank,
                transactions_locked=team.transaction_locked,
                is_yours=team.team_id == installation.team_id,
                weekly_scores=schedule.weekly_scores(team.team_id),
                playoff_outlook=team.playoff_outlook,
            )

        return tuple(
            row(team)
            for team in sorted(teams.values(), key=lambda team: team.playoff_seed)
        )

    async def schedule_and_teams(
        installation: Installation,
    ) -> tuple[LeagueSchedule, dict[int, Team]]:
        """The fantasy schedule and the names to write it against, which the
        schedule itself carries none of."""
        season, league_id = installation.season, installation.league_id
        schedule = await read_league_schedule(espn, season=season, league_id=league_id)
        teams = await read_teams(espn, season=season, league_id=league_id)
        return schedule, {team.team_id: team for team in teams}

    @server.tool()
    async def espn_get_matchups(
        matchup_period: Annotated[int | None, Field(ge=1)] = None,
    ) -> MatchupReport:
        """Who played whom in one matchup period, and what each side scored.

        Defaults to the period the league is on. Pass an earlier one to answer
        what a past matchup did. A matchup period is not a week:
        `scoring_periods` names the weeks this one counts, a playoff round can
        count two, and the week the league is on comes from
        `espn_get_league_overview` as `current_scoring_period` rather than
        from here.

        `points` is what a side has scored in this period, kept current while
        the period is played, and a period whose games have not started is a
        real zero rather than a figure nobody published.
        `projected_points` is ESPN's projection as play stands: the points
        already scored plus the pregame projection for what is still to be
        played. `pregame_projected_points` is ESPN's projection from before
        the period's first game, which it does not revise as games are played.
        ESPN projects the period in progress and no other, so a null on any
        other period says nothing about the team.

        `win_probability` is ESPN's own chance, from 0 to 1, that the side
        wins, served for the period in progress only. ESPN builds it as though
        every starter on a side has his best week at once, so it sits too
        close to even: `fantasy_calculate_win_chance` is the calculated chance
        for the same matchup, and the two are different figures.

        `away` is null where the period left a team unpaired. That is a
        fantasy bye, meaning a week with no opponent and nothing to do with
        the NFL bye week a player carries on `espn_get_roster`. ESPN never
        decides a bye.

        `winner` is ESPN's own token, `UNDECIDED` until the period is settled,
        and what it reads then is not a set this states. `is_yours` marks the
        team this installation manages, and `team_id` matches a side to its
        standings row and its roster. `playoff_bracket` names a playoff
        matchup's bracket as ESPN's playoffs page heads it, and is null where
        ESPN names none, as in the regular season.

        A period ESPN has published no matchups for is refused rather than
        answered, which is what a playoff round looks like before the bracket
        that fills it is determined.
        """
        installation = read_installation()
        schedule, teams = await schedule_and_teams(installation)
        wanted = (
            schedule.current_matchup_period
            if matchup_period is None
            else matchup_period
        )
        periods = schedule.matchup_periods()
        if wanted not in periods:
            held = f"{periods[0]} to {periods[-1]}" if periods else "none"
            raise ValueError(
                f"this league holds no matchup period {wanted}; it holds {held}"
            )
        matchups = schedule.for_matchup_period(wanted)
        if not matchups:
            raise ValueError(
                f"ESPN has published no matchups for period {wanted}, "
                "which is what a playoff round looks like before the bracket "
                "that fills it is determined"
            )
        return MatchupReport(
            matchup_period=wanted,
            scoring_periods=schedule.scoring_periods[wanted],
            is_current=wanted == schedule.current_matchup_period,
            matchups=tuple(
                _matchup_row(matchup, teams, your_team_id=installation.team_id)
                for matchup in matchups
            ),
        )

    @server.tool()
    async def espn_get_box_score(
        week: Annotated[int | None, Field(ge=1)] = None,
        team_id: int | None = None,
    ) -> BoxScoreReport:
        """One matchup's box score for one week: both lineups slot by slot,
        with each player's projection for the week beside what he scored.

        What reviews a lineup decision after the fact, and follows a matchup
        player by player while it is played. `espn_get_matchups` is every
        matchup's score at once, and `espn_get_roster` the lineup as it
        stands now.

        `week` is an NFL week of this league's season, the one the league is
        on unless named. `team_id` picks the matchup that team plays, yours
        unless named, by the `team_id` on its standings row. A past week shows
        each lineup as it stood that week, and a week still to come shows it as
        it stands now. A matchup period covering two weeks is read one week at
        a time, and `matchup_period` names the period the week belongs to.

        `home` and `away` are the two sides, and `is_yours` marks your team.
        `away` is null where the period left the team unpaired, a fantasy bye.

        `points` on a side is what its starters scored in the week, so far
        while it is played, and null for a week not yet started.
        `projected_points` on a side is ESPN's pregame projection for its
        starters, which it does not revise as games are played.

        `lineup` runs the starters in slot order, then the bench and injured
        reserve. `slot` is where the player sat that week. A starting slot
        nobody filled is a row whose `player_id` is null; it scored nothing.

        `projected_points` on a row is ESPN's pregame projection for him that
        week, null where ESPN projected nothing for him, which counts as zero.
        `points` is what he scored in it, so far while his game is played, and
        a bench player's points are what he would have added had he started.
        **A null `points` is unknown, never zero**: before his game, in his
        team's bye week, and in a week he did not play.

        `freshness` reads as `espn_find_players` describes it, and is null on a
        seat nobody filled.
        """
        installation = read_installation()
        names = await league_names(installation, holders=False)
        wanted = names.current_scoring_period if week is None else week
        _refuse_outside_season(names, [wanted])
        team = installation.team_id if team_id is None else team_id
        box_scores = await read_box_scores(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            scoring_period=wanted,
        )
        if not box_scores:
            raise ValueError(
                f"ESPN has published no matchups for week {wanted}, which is "
                "what a playoff round looks like before the bracket that fills "
                "it is determined"
            )
        playing = [
            box
            for box in box_scores
            if team
            in {box.home.team_id, None if box.away is None else box.away.team_id}
        ]
        if not playing:
            raise ValueError(f"team {team} plays no matchup in week {wanted}")
        (box,) = playing
        fresh = await freshness_for(installation, names, weeks=[wanted])

        def side(team: BoxScoreSide) -> BoxScoreTeam:
            return _box_score_team(
                team, names, your_team_id=installation.team_id, freshness=fresh(wanted)
            )

        return BoxScoreReport(
            matchup_period=box.matchup_period,
            week=wanted,
            home=side(box.home),
            away=None if box.away is None else side(box.away),
        )

    @server.tool()
    async def espn_get_schedule() -> RemainingSchedule:
        """Who every team still has to play, from the period in progress on.

        Fixtures rather than results: nothing here carries points or a
        projection, and `espn_get_matchups` is what reports a period's score,
        the period in progress included.

        `periods` runs in matchup-period order, and the first is the period
        the league is on, so its fixtures are being played rather than
        awaited. It runs to the end of the league's season, which is past
        `regular_season_matchup_periods`: every period beyond that count is a
        playoff round. `scoring_periods` names the NFL weeks each period
        counts, and a round covering two is one lineup decision for both of
        them.

        `fixtures` is empty on a playoff round, because ESPN publishes no
        pairing for one until the bracket is determined. That is a round
        nobody is drawn against yet rather than a week the league does not
        play. Once a round is drawn, `playoff_bracket` names each fixture's
        bracket; it is null where ESPN names none, as in the regular season.

        `away_team` is null where the period left a team unpaired, a fantasy
        bye rather than an NFL one. `involves_you` marks the fixtures this
        installation's own team plays, and `home_team_id` and `away_team_id`
        match a side to its standings row and its roster.
        """
        installation = read_installation()
        schedule, teams = await schedule_and_teams(installation)
        return RemainingSchedule(
            current_matchup_period=schedule.current_matchup_period,
            regular_season_matchup_periods=schedule.regular_season_matchup_periods,
            periods=tuple(
                SchedulePeriod(
                    matchup_period=period,
                    scoring_periods=schedule.scoring_periods[period],
                    fixtures=tuple(
                        _fixture(matchup, teams, your_team_id=installation.team_id)
                        for matchup in schedule.for_matchup_period(period)
                    ),
                )
                for period in schedule.matchup_periods()
                if period >= schedule.current_matchup_period
            ),
        )

    @server.tool()
    async def espn_get_pending_transactions() -> tuple[PendingTransaction, ...]:
        """What is still outstanding, as far as this account can see it.

        A waiver claim is visible only to the team that filed it, so a claim
        another team has in is absent here rather than settled, and nothing
        distinguishes the two. Trades this account is party to do arrive.

        An empty result is the dependable sign that nothing this account can
        see is outstanding.

        `stage` is ESPN's own token for the view being read rather than a
        property of the transaction, and one id reports a different token in
        the history. Matching a record across the two views on it mismatches;
        `transaction_id` is the identity that holds.

        `team_id` is the team that filed the transaction and `is_yours` marks
        it as this installation's own, so a trade offered to you is another
        team's record and reads false.

        `moves` is what the transaction does, one entry per player, each named
        beside his `player_id`. `from_team` and `to_team` name the sides he
        leaves and joins, and are null on the side that is the free-agent pool
        rather than a team, whose id is `0`. The ids match a team to its
        standings row.

        `bid_amount` is null where this league does not acquire on a budget,
        which is not a bid of nothing. Where it does, zero is a real bid and
        one a league with no minimum accepts. ESPN carries the field on every
        record including a trade, where it is always zero and means nothing.

        `claim_order` is where one of your waiver claims stands among your
        own, `1` first, and null on everything else. A new claim goes in at the
        end, and `espn_reorder_waiver_claims` changes the order. In a league
        that bids, how ESPN numbers claims beside their bids is not
        established, so read it there alongside `bid_amount`.

        `proposed_at` is when the transaction was filed. `processes_at` is when
        ESPN is due to act on it: on a waiver claim the run it processes at,
        and on an accepted trade the end of its review, when it executes
        unless a veto ends it first. `expires_at` is when an offer nobody has
        answered lapses. Each is null where ESPN publishes none.
        """
        installation = read_installation()
        season, league_id = installation.season, installation.league_id
        league = await read_league(espn, season=season, league_id=league_id)
        names = await league_names(installation)
        pending = await read_pending_transactions(
            espn, season=season, league_id=league_id, claim_order=True
        )
        players = await named_players(
            installation,
            names,
            (item.player_id for transaction in pending for item in transaction.items),
        )
        return tuple(
            _pending_transaction(
                transaction,
                names,
                players,
                your_team_id=installation.team_id,
                bids=league.acquisition.uses_acquisition_budget,
            )
            for transaction in pending
        )

    @server.tool()
    async def espn_get_league_activity(
        kinds: Sequence[ActivityKind] | None = None,
        team_id: int | None = None,
        player_id: int | None = None,
        transaction_id: str | None = None,
        since_week: Annotated[int | None, Field(ge=1)] = None,
        limit: Annotated[int, Field(ge=1, le=40)] = 15,
    ) -> tuple[ActivityRow, ...]:
        """What the league has done, one row per move, newest first.

        What is still waiting on an answer or a run is
        `espn_get_pending_transactions`, which is the dependable view of that.

        `kinds` picks what to show: `add_drop` (a free-agent add, a drop, or
        both at once), `waiver_claim`, `trade`, `settings` (a change to the
        league's settings), `lineup` and `draft`. Left out, it shows the first
        four. `team_id` keeps the moves that team
        filed or that took a player to or from it, and `player_id` the moves
        involving that player, which is how to ask what happened to him.
        `transaction_id` finds the one row an id belongs to, whatever its kind:
        the move's own id, or the id of a record that settled it, such as the
        run that granted a claim, which is the id an event names.

        ESPN keeps the history by week. This reads back one week at a time
        from the week the league is on, until `limit` rows match or the
        season's first week has been read. `since_week` reads back to that
        week instead, and `limit` then keeps the newest. Every week read is
        one request to ESPN, so a narrow filter over a long season costs more
        than a broad one.

        This is the reading account's history rather than the league's:
        another team's waiver claim is absent while it waits, and appears only
        once it has run or been withdrawn. A trade between two other teams
        takes its players and its end from the league's activity feed, as do
        settings changes, and the feed is read back as far as the history was.

        `outcome` is what became of the move. An add or drop, a lineup
        change and a draft pick are `executed` when filed. A waiver claim is
        `pending` until its run, then `granted` or `failed`, with ESPN's own
        reason in `detail`; a claim its filer withdrew is `canceled`. A trade
        is `pending` while the offer is unanswered and `accepted` while it
        waits out the league's review, then `executed`, `vetoed`, `declined`
        by the team it was offered to, `withdrawn` by its proposer, `lapsed`
        unanswered, or `canceled` by ESPN before it lapsed. A settings change
        is `changed`. Anything else carries ESPN's own status, lowercased.

        `team_id` and `team_name` are the team that filed it, and `is_yours`
        marks this installation's own, so an offer made to you is another
        team's row.

        `settled_at` is when its outcome happened, null while pending or
        accepted. Rows are ordered by `settled_at`, or `filed_at` where nothing
        has settled, so a claim filed last week and granted last night counts
        as last night. `due_at` is when ESPN is due to act: the run a pending
        claim processes at, or the end of an accepted trade's review, when it
        executes unless a veto ends it first. It is null otherwise, and
        wherever ESPN publishes none.

        `accepted_at` is when a trade was accepted, and `veto_votes` each
        team's vote to veto it with when it was cast.

        A `settings` row has `detail` naming each setting changed with its
        old and new value: a number as ESPN gives it, a draft date as a time,
        and anything else quoted. `team_id` and `team_name` are the team of
        the member who changed it, null where that member holds none. It has no `scoring_period` and no moves.

        `bid_amount` is null where this league does not acquire on a budget.
        Where it does, ESPN carries it on every row including a trade, where
        it is zero and means nothing.

        `moves` is what the transaction moved or would have moved, one entry
        per player, each named beside his `player_id`. `action` is ESPN's own
        token: `ADD`, `DROP`, `TRADE`, `DRAFT` or `LINEUP`. `from_team` and
        `to_team` name the sides, and are null for the free-agent pool, whose
        id is `0`. A `LINEUP` move names no team, since the row's own team is
        the one it moves within, and is the only move carrying `from_slot` and
        `to_slot`. On a row that did not go through, the moves are what was
        asked for and never happened.

        A transaction whose own record was not read, because it lies in a week
        not read or because ESPN shows this account only what answered it,
        appears built from that answer, and its `filed_at` is then when the
        answer was filed.
        """
        installation = read_installation()
        season, league_id = installation.season, installation.league_id
        league = await read_league(espn, season=season, league_id=league_id)
        names = await league_names(installation)
        current = names.current_scoring_period
        if since_week is not None and since_week > current:
            raise ValueError(
                f"the league is on week {current}, so there is no week "
                f"{since_week} to read back to"
            )
        wanted = set(kinds or DEFAULT_ACTIVITY_KINDS)

        def matches(activity: Activity) -> bool:
            if transaction_id is not None:
                return transaction_id == activity.transaction_id or any(
                    record.transaction_id == transaction_id
                    and record.related_transaction_id == activity.transaction_id
                    for record in records.values()
                )
            items = activity.record.items
            return (
                activity.kind in wanted
                and (
                    team_id is None
                    or activity.record.team_id == team_id
                    or any(
                        team_id in (item.from_team_id, item.to_team_id)
                        for item in items
                    )
                )
                and (
                    player_id is None
                    or any(item.player_id == player_id for item in items)
                )
            )

        def setting_matches(row: ActivityRow) -> bool:
            if transaction_id is not None:
                return row.transaction_id == transaction_id
            return (
                "settings" in wanted
                and player_id is None
                and (team_id is None or row.team_id == team_id)
            )

        records: dict[str, Transaction] = {}
        found: list[Activity] = []
        for period in range(current, (since_week or 1) - 1, -1):
            for record in await read_transactions(
                espn, season=season, league_id=league_id, scoring_period=period
            ):
                records[record.transaction_id] = record
            found = [
                activity
                for activity in activities(records.values())
                if matches(activity)
            ]
            if since_week is None and len(found) >= (
                limit if transaction_id is None else 1
            ):
                break
        settings: list[ActivityRow] = []
        if wanted & FEED_KINDS or transaction_id is not None:
            # The feed is read back as far as the history was, so a row from
            # either covers the same stretch of the season.
            since = min(
                (record.proposed_at for record in records.values()), default=None
            )
            with closing(open_activity_topics(installation.team_id)) as held:
                feed = await read_activity_since(
                    espn, season=season, league_id=league_id, since=since, store=held
                )
            found = [
                activity
                for activity in activities(records.values(), feed)
                if matches(activity)
            ]
            settings = [
                row
                for topic in settings_changes(feed, since=since)
                if setting_matches(
                    row := _settings_row(
                        topic, names, your_team_id=installation.team_id
                    )
                )
            ]
        shown = sorted(
            found,
            key=lambda activity: activity.settled_at or activity.record.proposed_at,
            reverse=True,
        )[:limit]
        players = await named_players(
            installation,
            names,
            (item.player_id for activity in shown for item in activity.record.items),
        )
        rows = [
            _activity_row(
                activity,
                names,
                players,
                your_team_id=installation.team_id,
                bids=league.acquisition.uses_acquisition_budget,
            )
            for activity in shown
        ] + settings
        rows.sort(key=lambda row: row.settled_at or row.filed_at, reverse=True)
        return tuple(rows[:limit])

    async def league_names(
        installation: Installation, *, holders: bool = True
    ) -> _LeagueNames:
        """`holders` is off where every row is a player nobody holds, since the
        teams read exists to name the one that does."""
        season, league_id = installation.season, installation.league_id
        league = await read_league(espn, season=season, league_id=league_id)
        teams = (
            await read_teams(espn, season=season, league_id=league_id)
            if holders
            else ()
        )
        nfl = await read_nfl_season_schedule(
            espn, season=season, max_age=NFL_SCHEDULE_MAX_AGE
        )
        slots = league.roster.lineup_slot_names
        return _LeagueNames(
            teams={team.team_id: team for team in teams},
            slots=slots,
            startable={
                slot_name(slots, slot): slot
                for slot in sorted(league.roster.starting_slot_counts)
            },
            seats={
                slot_name(slots, slot): count
                for slot, count in sorted(league.roster.starting_slot_counts.items())
            },
            nfl=nfl,
            current_scoring_period=league.current_scoring_period,
            season_periods=range(
                league.first_scoring_period, league.final_scoring_period + 1
            ),
            size=league.size,
        )

    async def named_players(
        installation: Installation, names: _LeagueNames, player_ids: Iterable[int]
    ) -> Mapping[int, NamedPlayer]:
        """The players these ids name, from one read however many there are."""
        wanted = sorted(set(player_ids))
        if not wanted:
            return {}
        read = await read_players(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            scoring_period=names.current_scoring_period,
            player_ids=wanted,
        )
        return {
            player.player_id: _named_player(player, names) for player in read.players
        }

    async def named_ids(
        installation: Installation, player_ids: Iterable[int]
    ) -> Mapping[int, NamedPlayer]:
        """As `named_players`, for a result with no league read of its own,
        and reading nothing where there is nobody to name."""
        wanted = tuple(player_ids)
        if not wanted:
            return {}
        names = await league_names(installation, holders=False)
        return await named_players(installation, names, wanted)

    async def named_after_write(
        installation: Installation, player_ids: Iterable[int]
    ) -> Mapping[int, NamedPlayer]:
        """The write has gone by now, so a read that fails here leaves its
        players unnamed rather than turning its outcome into an error the
        agent would answer by sending it again."""
        try:
            return await named_ids(installation, player_ids)
        except EspnTransportError:
            return {}

    @server.tool()
    async def espn_get_roster(team_id: int | None = None) -> TeamRoster:
        """One team's roster as it currently stands, bench and all.

        Yours where no `team_id` is given, and any other team by the `team_id`
        on its standings row.

        `slot` is where the player sits now, and the order runs starters,
        then bench, then injured reserve. `eligible` is where else this
        league's lineup could start him, which `position` does not settle: the
        flex slots admit different sets, and a player can be eligible at more
        than one position. A slot ESPN defines and this does not name arrives
        as `slot 22`.

        `injury` is ESPN's own designation, absent on every defence and on a
        player it publishes none for, which is unknown rather than available.
        `locks` names what has already closed for this player, and is empty
        while nothing has.

        `bye_week` is the week this player's NFL team does not play, the same
        week for every player on that team, and it is null where ESPN
        publishes no bye for the team he is listed under, which is unknown
        rather than a player who plays every week. Compare it against
        `scoring_period` rather than against a matchup period, which can cover
        two. It is what to read to plan a week ahead; `game` is what the period
        in front of you holds.

        `game` is what this player's NFL team does in `scoring_period`, and
        `kind` says which of three things that is. `scheduled` carries the
        `opponent` and whether the player is at home. `bye` is the week his
        team sits out. `not_published` is a week ESPN lists no game for, which
        is unknown rather than a week off. A missing projection settles none of
        the three.

        `kickoff` is the scheduled start of that game, and it is null on a
        scheduled game ESPN has not timed yet, which is most of the
        last weeks of the season until the NFL sets them. A game with no
        kickoff is still a game he plays.

        `projected_points` is ESPN's pregame projection for the scoring period
        `scoring_period` names, which it does not revise as games are played,
        and is null where ESPN published none, which counts as zero.
        `current_period_points` is what the player has scored in that period
        so far, and is null before his game or where ESPN published no figure,
        which is unknown rather than zero. Another week's
        projection comes from `espn_get_projections`, and every other figure
        from `espn_get_player`.

        `freshness` reads as `espn_find_players` describes it.
        """
        installation = read_installation()
        names = await league_names(installation)
        wanted = installation.team_id if team_id is None else team_id
        if wanted not in names.teams:
            raise ValueError(f"ESPN lists no team {wanted} in this league")
        roster = await read_roster(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            team_id=wanted,
            scoring_period=names.current_scoring_period,
        )
        current = names.current_scoring_period
        freshness = (await freshness_for(installation, names, weeks=[current]))(current)
        return _team_roster(
            roster, names, your_team_id=installation.team_id, freshness=freshness
        )

    @server.tool()
    async def espn_get_all_rosters() -> tuple[TeamRoster, ...]:
        """Every team's roster at once, in the shape `espn_get_roster` describes.

        Several times the size of one roster, so ask `espn_get_roster` where a
        single team is the question. This is what answers one asked of the
        whole league: who holds a player, or what every team has.
        """
        installation = read_installation()
        names = await league_names(installation)
        rosters = await read_rosters(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            scoring_period=names.current_scoring_period,
        )
        current = names.current_scoring_period
        freshness = (await freshness_for(installation, names, weeks=[current]))(current)
        return tuple(
            _team_roster(
                roster, names, your_team_id=installation.team_id, freshness=freshness
            )
            for roster in rosters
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

        `time_per_selection` is the seconds a team holds the clock for one
        pick and `slot_count` how many picks the draft holds, published in
        full before the first one is made. ESPN publishes no end time, so the
        slot count at that rate is the longest the room can run.

        `in_progress` and `drafted` are what close the board to writes. Read
        them again immediately before writing: ESPN can set `in_progress`
        ahead of the scheduled start, so elapsed time is no substitute for
        either flag.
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
    async def espn_get_draft_results() -> DraftResults:
        """Every pick of the draft, once the draft has finished.

        ESPN fills the record when the draft ends and not before, so there is
        no partial state to read and nothing to poll for. `slot_count` is how
        many picks the draft holds rather than how many have been made, and a
        defence carries a negative `player_id` as it does everywhere else.

        `slot` is the lineup slot the pick landed in, spelled the way a roster
        row spells it, and `made_by` is the mechanism ESPN recorded against the
        pick: `owner`, `commissioner`, `autopick from queue`, or `autopick from
        rankings`. An id nothing here has decoded keeps its number instead, as
        `slot 22` or `auto draft type 9`. `name` names the player picked, and
        `team_id` matches a row of `espn_get_standings`.
        """
        installation = read_installation()
        record = await read_draft_record(
            espn, season=installation.season, league_id=installation.league_id
        )
        players = await named_ids(
            installation, (pick.player_id for pick in record.picks)
        )
        return DraftResults(
            drafted=record.drafted,
            slot_count=record.slot_count,
            picks=tuple(_draft_result_pick(pick, players) for pick in record.picks),
        )

    @server.tool()
    async def espn_find_players(
        positions: Annotated[Sequence[str] | None, Field(min_length=1)] = None,
        pool: PlayerPool | None = None,
        team_id: int | None = None,
        name: Annotated[str | None, Field(min_length=1)] = None,
        sort: PlayerSort = "above_line",
        behind_starter_in_doubt: bool = False,
        week: Annotated[int | None, Field(ge=1)] = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 10,
        offset: Annotated[int, Field(ge=0)] = 0,
    ) -> PlayerList:
        """The league's players list, filtered and sorted.

        What answers who is the best available at a position, who sits on
        waivers, and which id belongs to a name you have. `espn_get_player` is
        one player's full card, and `espn_get_projections` his projection for
        weeks other than this one.

        `pool` is `available` (free agents and players on waivers together),
        `rostered` (held by a team), or `all`. It defaults to `available`,
        except that a `name` or a `team_id` with no `pool` looks at everyone.

        `name` searches by name, ignoring case, accents and punctuation, and
        keeps a player whose name contains every word given: `pineiro` finds
        Eddy Piñeiro and `aj brown` finds A.J. Brown. `team_id` keeps one
        fantasy team's players, by the `team_id` on its standings row.

        `behind_starter_in_doubt` keeps only the players next in line behind a
        club-mate ESPN still projects as his club's top player at the position
        while designating him questionable, doubtful or out, for the week the
        league is on alone, and fills each one's `if_starter_out`: what ESPN
        can be expected to project him once it rules `starter` out, read as
        `espn_get_projections` describes an entry of `if_out`, so a club-mate
        who did more of the last game's work may appear too, `named_by` `last
        game`. It is his figure in the branch where the starter sits, and only
        that branch. Otherwise `if_starter_out` is null.

        `positions` names lineup slots as `espn_get_league_settings` names
        them, and keeps the players this league could start there, which is
        wider than the position a player is listed at: `FLEX` takes everyone
        the flex admits. Each slot named is a group of its own, in the order
        named, and `limit` and `offset` apply to each, so a player eligible at
        two named slots appears in both. Without it there is one group over
        every position. A call returns at most 60 players over all its groups,
        so the slots named times `limit` cannot pass 60.

        `sort` orders each group highest first: `above_line` by
        `expected_points_above_line` and, among players level on it, by
        `line_gap`;
        `line_gap` by that alone; `week` by `projected_points`, a missing one
        counting as zero; `owned` by `percent_owned`. A player with no figure for the sort comes last, and
        ties go by `player_id`, so the order holds between calls: reach the
        rest of a group with `offset` rather than a larger `limit`.

        `status` is `free agent`, `waivers`, or `rostered`: a free agent is
        added outright and a player on waivers is claimed. `waiver_clears_at`
        is set on a player on waivers alone: the waiver run a claim on him
        processes at, after which he can be added outright. `fantasy_team`
        names the team holding him.

        `week` is the week of this league's season each row's `game` and
        `projected_points` describe, the one the league is on unless named. It
        never changes who is in the pool.

        `projected_points` is ESPN's pregame projection for `week` under this
        league's scoring, which it does not revise as games are played. It is
        the only forecast there is, and where it is absent it counts as zero.
        `rest_of_season` runs from the week the league is on to its final
        scoring period and no further, and reads each week against his
        position's line: the projection of the last player there who would
        start if every team filled its starting slots from the whole pool by
        that week's projections. The line follows the league's size, its
        slots and that week's byes and absences, and never any team's roster.
        `games` counts the weeks he is projected to play. A bye, a week ESPN
        projects nothing for, a game already kicked off, and a week projected
        under a tenth of his typical one, which is how ESPN has marked a week
        it expects him to miss, are not games, so a missed week lowers
        `games` and neither average.
        `per_game` is his average projection over those weeks, and `line_gap`
        his average distance from the line over them: above zero he is
        starter quality when he plays, and below it how far short he falls.
        `points_above_line` adds up what each of those weeks is projected above
        its line, a week below the line adding nothing: what he is projected
        to add to a starting lineup, so a starter out for some weeks keeps the
        weeks he is back, and a player a point short every week has none. It
        allows nothing for injuries still to come, and
        `expected_points_above_line` is it discounted at his position's
        measured rate of games missed.
        `rest_of_season_freshness` is `freshness` for the weeks after any game
        played, so it waits on that game whatever `week` is.
        `percent_owned` is the share of all ESPN leagues rostering him: who the
        market rates, not a forecast.

        **A null `projected_points` is ESPN projecting nothing, which counts
        as zero, and a null rest-of-season figure is a player with no games to
        read it over.** A total can be negative, and each is ESPN's central
        estimate with no spread published beside it.

        `injury` is ESPN's designation, absent on every defence and on players
        it publishes none for, which is unknown rather than available.

        `game` is what his NFL team does in `week`. `scheduled` carries the
        `opponent`, whether he is at home, and the `kickoff`, which is null
        where the NFL has not timed the game yet. `bye` is the week his team
        sits out. `not_published` is a week ESPN lists no game for, which is
        unknown rather than a week off.

        `age_seconds` is how long ago ESPN last confirmed these figures. Zero
        is a figure ESPN stands behind now, and anything above it was reused.

        `freshness` says whether `projected_points` has taken in the
        player's most recent game. ESPN works each game's result into the
        projections for the weeks after it in batches over the next day or
        two, and a result can move them a long way. ESPN publishes nothing
        about this: the value is this system's judgement, from how the
        projections themselves have moved. `settled`: it has, and
        nothing more is expected. `likely fresh`: the first update carrying it
        has landed, though ESPN has sometimes added to it the next day. `not
        played`, `stale` (in play), `likely stale` and `unclear`: the
        projection may not reflect that game yet. `unchecked`: the check could
        not run, so nothing is known either way. A kicker's verdict is his own,
        since ESPN moves kickers in a later pass than the rest of his game.
        """
        installation = read_installation()
        season = installation.season
        searched: PlayerPool = (
            "all" if name is not None or team_id is not None else "available"
        )
        chosen = searched if pool is None else pool
        names = await league_names(
            installation, holders=chosen != "available" or team_id is not None
        )
        if team_id is not None and team_id not in names.teams:
            raise ValueError(f"ESPN lists no team {team_id} in this league")
        slots: tuple[str | None, ...] = (None,)
        slot_ids = None
        if positions is not None:
            slots = tuple(dict.fromkeys(positions))
            unknown = sorted(set(positions) - set(names.startable))
            if unknown:
                raise ValueError(
                    f"this league starts no {', '.join(unknown)}; "
                    f"it fields {', '.join(sorted(names.startable))}"
                )
            if len(slots) * limit > MAX_LISTED_PLAYERS:
                raise ValueError(
                    f"{len(slots)} positions of {limit} is more than the "
                    f"{MAX_LISTED_PLAYERS} players one call returns; name fewer "
                    f"positions or a smaller limit"
                )
            slot_ids = [names.startable[slot] for slot in slots if slot is not None]
        wanted = names.current_scoring_period if week is None else week
        _refuse_outside_season(names, [wanted])
        if behind_starter_in_doubt and wanted != names.current_scoring_period:
            raise ValueError(
                "behind_starter_in_doubt answers for the week the league is on, "
                f"week {names.current_scoring_period}, alone"
            )
        # Unbounded, because ESPN sorts a bounded read by ownership alone and
        # publishes no count of what a filter matched.
        read = await read_players(
            espn,
            season=season,
            league_id=installation.league_id,
            scoring_period=wanted,
            pool_statuses=POOL_STATUSES[chosen],
            slot_ids=slot_ids,
            limit=None,
            recent_results=FEWEST_RECENT_RESULTS,
        )
        words = [] if name is None else _folded(name).split()
        found = [
            player
            for player in read.players
            if (team_id is None or player.on_team_id == team_id)
            and all(word in _folded(player.name) for word in words)
        ]

        final = names.season_periods[-1]
        ahead, fresh = await asyncio.gather(
            season_pool(installation, names),
            freshness_for(installation, names, weeks=[wanted, final]),
        )
        promotions: dict[int, OutEstimate] = {}
        if behind_starter_in_doubt:
            estimates, _ = await backup_estimates(
                installation,
                names,
                ahead,
                [
                    player
                    for players in ahead.clubs.values()
                    for player in players
                    if player.injury_status in IN_DOUBT
                ],
            )
            promotions = {
                estimate.replacement.player_id: estimate
                for found in estimates.values()
                for estimate in found
            }
            found = [player for player in found if player.player_id in promotions]
        found.sort(
            key=lambda player: (
                *_sort_key(
                    player,
                    sort,
                    ahead.value(player.player_id),
                    season=season,
                    week=wanted,
                ),
                player.player_id,
            )
        )
        groups = []
        for slot in slots:
            matched = [
                player
                for player in found
                if slot is None or names.startable[slot] in player.eligible_slots
            ]
            page = matched[offset : offset + limit]
            groups.append(
                PlayerGroup(
                    position=slot,
                    matched=len(matched),
                    more_available=offset + len(page) < len(matched),
                    players=tuple(
                        _listed_player(
                            player,
                            names,
                            season=season,
                            week=wanted,
                            freshness=fresh(wanted),
                            season_freshness=fresh(final),
                            value=ahead.value(player.player_id),
                            if_starter_out=promotions.get(player.player_id),
                        )
                        for player in page
                    ),
                )
            )
        return PlayerList(
            week=wanted, sort=sort, age_seconds=read.age_seconds, groups=tuple(groups)
        )

    @server.tool()
    async def espn_get_player(player_id: int) -> PlayerCard:
        """One player's card: what ESPN publishes about him this season, under
        this league's scoring.

        For when one player's detail matters. `player_id` comes from
        `espn_find_players`, a roster, or any other result naming him, and a
        defence carries a negative one. An id ESPN does not know is refused.

        `status`, `waiver_clears_at`, `fantasy_team`, `percent_owned`,
        `injury`, `rest_of_season`, `rest_of_season_freshness`, `age_seconds`
        and `freshness` read as `espn_find_players` describes them.

        `eligible` is where this league's lineup could start him, which
        `position` does not settle: the flex slots admit different sets. A
        slot ESPN defines and this does not name arrives as `slot 22`. `locks`
        names what has already closed for him, and is empty while nothing has.
        `bye_week` is the week his NFL team does not play, null where ESPN
        publishes no bye for the team he is listed under.

        `projected_points` is ESPN's pregame projection for
        `current_scoring_period`, the week the league is on, which it does not
        revise as games are played, and is null where ESPN publishes none,
        which counts as zero. It is the only forecast there is, and the only
        week projected here: `espn_get_projections` is where the rest of the
        league's weeks are.
        `current_period_points` is what he has scored in that week so far,
        null before his game. `season_points` is what he has scored this
        season, a game already played this week included.

        `weeks` runs over this league's season, first scoring period to final.
        `game` is what his NFL team does that week, in the shape
        `espn_find_players` describes, and `points` is what he scored in it.
        `points` is null for a week not yet played, a bye, and a week ESPN
        holds no figure for.

        **A null `points` is unknown, never zero.** ESPN sends a total of zero
        for a figure it holds no data for, and this reports that as null. A
        week really worth nothing is a real zero.
        """
        installation = read_installation()
        names = await league_names(installation)
        current = names.current_scoring_period
        read = await read_players(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            scoring_period=current,
            player_ids=[player_id],
            # One game a week at most, so this many reaches back to the
            # season's first.
            recent_results=current,
        )
        if not read.players:
            raise ValueError(f"ESPN knows no player {player_id}")
        (player,) = read.players
        final = names.season_periods[-1]
        ahead, fresh = await asyncio.gather(
            season_pool(installation, names),
            freshness_for(installation, names, weeks=[current, final]),
        )
        return _player_card(
            player,
            names,
            season=installation.season,
            age_seconds=read.age_seconds,
            freshness=fresh(current),
            season_freshness=fresh(final),
            value=ahead.value(player.player_id),
        )

    @server.tool()
    async def espn_get_projections(
        player_ids: Annotated[Sequence[int], Field(min_length=1, max_length=50)],
        weeks: Annotated[Sequence[Annotated[int, Field(ge=1)]], Field(min_length=1)],
        estimate_pending: bool = False,
        estimate_if_out: bool = False,
    ) -> tuple[PlayerProjections, ...]:
        """ESPN's weekly projections for named players over named weeks, to
        compare players across weeks or to look ahead.

        A week outside this league's season is refused, and so is an id ESPN
        does not know. The weeks come back in week order. The weeks after the
        current one come with the rest-of-season figures at no further cost,
        so name every one the question needs. **A week before the current one
        costs a read of ESPN** each, however many players it covers.

        `projections` maps each week named to ESPN's pregame projection for
        it under this league's scoring, or to `bye` in the week his NFL team
        does not play. Null is a week ESPN holds no projection for, usually
        one it expects him to miss, which counts as zero. A defence's bye reads
        `bye` too, although ESPN publishes a projection for it that week.

        `freshness` maps each week named to how `espn_find_players` describes
        it for that week's projection. `rest_of_season` and
        `rest_of_season_freshness` read as `espn_find_players` describes them.

        `estimate_pending`, off unless asked, fills `estimated` for each week
        whose projection is `likely stale` or `unclear`, and
        `estimated_per_game` where `rest_of_season` is: what ESPN can be
        expected to move it to once it takes in the player's last game. It is
        this system's estimate, never ESPN's figure, and ESPN's replaces it
        when it lands. ESPN has moved each projected stat by a share of how
        far the result beat or missed it, chasing carries and targets about
        twice as far as yards and touchdowns hardly at all, so a big game
        moves a projection a point or two, not ten. A kicker or a defence gets
        none, since theirs barely move with their own stats, and a projection
        that already holds the game gets none.

        `estimate_if_out`, off unless asked, fills `if_out` for a player who is
        his club's top projection at his position: this system's estimate of
        what ESPN will project the club-mate who replaces him if it rules him
        out, always for the league's current week, `week`, whatever `weeks`
        names. ESPN's figure replaces it when it lands. The first entry's
        `replacement` is the club-mate ESPN projects next highest, `named_by`
        `projection`. With `basis` `rebuilt` the starter played their club's
        last game, and the replacement's line is rebuilt on ESPN's own
        arithmetic from the club's lines and box score for it and ESPN's lines
        for this week, scored by this league's rules: a running back, receiver
        or tight end takes over the share of the club's targets and carries
        ESPN hands a promoted player, at his own rates per touch, and a
        quarterback takes the club's passing at the volume and rates ESPN
        gives a promoted passer, from his own earlier starts where he has any.
        With `already promoted` the starter missed that game and ESPN promoted
        the replacement for it: a running back's, receiver's or tight end's
        line is rebuilt the same way from that promotion, his shares moved
        toward his shares of the game, and a quarterback's figure for it is
        moved by how far his game beat it per touch. No estimate is below his
        figure now, which is ESPN's for the branch in which the starter plays.
        Where ESPN promoted the replacement named, its figure has landed from
        `low` to `high` eight times in ten, measured on PPR scoring, so in
        another league every range is rougher.
        `doubt` is a sentence where ESPN may promote someone else instead, and
        then a second entry, `named_by` `last game`, may follow for the
        club-mate not ruled out who did more of the work in that game,
        estimated the same way: the first is the likelier, the second the
        fallback. `if_out_withheld` says why a player gets none:
        kickers and defences get none, nor does a player ESPN no longer
        projects, since its figures for his club-mates are then its own, nor
        one whose club's last game shows no passer line, and a league scoring
        a stat ESPN shows on the replacement's line that the rebuilt one
        cannot carry gets none either. This reads each club's last game week
        once, and a replacement quarterback's earlier seasons until it finds
        his last start.
        """
        installation = read_installation()
        season = installation.season
        names = await league_names(installation, holders=False)
        _refuse_outside_season(names, weeks)
        ids = list(dict.fromkeys(player_ids))
        periods = sorted(set(weeks))
        final = names.season_periods[-1]
        # The pool holds the current week too, but that week is read afresh for
        # these players whatever the pool's age: a lineup is set on it, and its
        # read is what shows whether ESPN knows them.
        current = names.current_scoring_period
        pooled = {period for period in periods if period > current}
        (ahead, fresh), reads = await asyncio.gather(
            asyncio.gather(
                season_pool(installation, names),
                freshness_for(installation, names, weeks=[*periods, final]),
            ),
            asyncio.gather(
                *(
                    read_players(
                        espn,
                        season=season,
                        league_id=installation.league_id,
                        scoring_period=period,
                        player_ids=ids,
                        recent_results=FEWEST_RECENT_RESULTS,
                    )
                    for period in sorted({current, *periods} - pooled)
                )
            ),
        )
        by_week = {
            read.scoring_period: {player.player_id: player for player in read.players}
            for read in reads
        }
        known = by_week[current]
        unknown = [str(player_id) for player_id in ids if player_id not in known]
        if unknown:
            raise ValueError(f"ESPN knows no player {', '.join(unknown)}")

        def projected(player: Player, period: int) -> float | Literal["bye"] | None:
            if _game(player, names, period).kind == "bye":
                return "bye"
            if period in pooled:
                return ahead.projections[period].get(player.player_id)
            read = by_week[period].get(player.player_id)
            return (
                None
                if read is None
                else _points(
                    read.pregame_projection(season=season, scoring_period=period)
                )
            )

        played = played_week(names.nfl, clock())
        moves: dict[int, float] = {}
        if estimate_pending and played is not None:
            last = await read_players(
                espn,
                season=season,
                league_id=installation.league_id,
                scoring_period=played,
                player_ids=ids,
                recent_results=FEWEST_RECENT_RESULTS,
            )
            league = await read_league(
                espn, season=season, league_id=installation.league_id
            )
            rules = scoring(league.scoring_rules)
            for player in last.players:
                move = weekly_move(
                    position_id=player.default_position_id,
                    projected=player.pregame_projection(
                        season=season, scoring_period=played
                    ),
                    result=player.weekly_result(season=season, scoring_period=played),
                    rules=rules,
                )
                if move is not None:
                    moves[player.player_id] = move

        backups: tuple[Mapping[int, tuple[OutEstimate, ...]], Mapping[int, str]] = (
            {},
            {},
        )
        if estimate_if_out:
            backups = await backup_estimates(
                installation, names, ahead, [known[player_id] for player_id in ids]
            )
        out_estimates, out_withheld = backups

        def estimated(player: Player) -> dict[int, float]:
            move = moves.get(player.player_id)
            out: dict[int, float] = {}
            for period in periods:
                figure = projected(player, period)
                status = fresh(period)(player.pro_team_id, player.default_position_id)
                if move is not None and isinstance(figure, float) and status in PENDING:
                    out[period] = figure + move
            return out

        def estimated_per_game(player: Player) -> float | None:
            move = moves.get(player.player_id)
            per_game = ahead.value(player.player_id).per_game
            status = fresh(final)(player.pro_team_id, player.default_position_id)
            if move is None or per_game is None or status not in PENDING:
                return None
            # ESPN moves every week still to come by the same amount.
            return per_game + move

        return tuple(
            PlayerProjections(
                **vars(_named_player(player, names)),
                rest_of_season=ahead.value(player.player_id),
                rest_of_season_freshness=fresh(final)(
                    player.pro_team_id, player.default_position_id
                ),
                projections={period: projected(player, period) for period in periods},
                freshness={
                    period: fresh(period)(
                        player.pro_team_id, player.default_position_id
                    )
                    for period in periods
                },
                estimated=estimated(player),
                estimated_per_game=estimated_per_game(player),
                if_out=out_estimates.get(player.player_id, ()),
                if_out_withheld=out_withheld.get(player.player_id),
            )
            for player in (known[player_id] for player_id in ids)
        )

    @server.tool()
    async def espn_get_projection_history(
        player_ids: Annotated[Sequence[int], Field(min_length=1, max_length=10)],
        weeks: Annotated[
            Sequence[Annotated[int, Field(ge=1, le=LAST_PROJECTED_WEEK)]] | None,
            Field(min_length=1),
        ] = None,
    ) -> ProjectionHistory:
        """How and when ESPN changed named players' projections and injury
        designations this season, as this installation recorded them.

        What answers when a projection moved and from what to what, whether a
        designation changed beside it, and whether ESPN has updated a player
        since his last game. The record is this installation's own, and ESPN
        is asked only for this league's scoring.

        The recorder polls ESPN every five minutes while the installation
        runs and keeps only what changed, so a change is dated by the first
        poll that saw it and happened after the poll before. Where that poll
        came more than fifteen minutes earlier, the installation stopped or
        asleep or ESPN refusing it, `gaps` lists the stretch, and a change
        first seen at its end may have come at any point during it. Each history
        maps those times, oldest first, to the figure from then on, kept only
        where the figure moves to the two places ESPN shows: ESPN often revises
        a stat behind a projection without moving this league's points that
        far. The first entry is the first figure the recorder saw, which may
        have stood for some time before it.

        `weeks` maps each week to ESPN's projection for it. `season` is ESPN's
        season projection, which totals the weeks still to come, so it falls
        as each is played. `rest_of_season` is ESPN's own rest-of-season
        figure, which it has left unchanged for weeks at a time, and not the
        rest-of-season value `espn_get_projections` works out. A null figure
        is ESPN publishing no projection, which counts as zero. `statuses`
        maps the first designation the recorder saw and each change after it
        to the designation from then on, null where ESPN carries none.

        Each figure is the projected stat line ESPN publishes, which is the
        same in every league, scored by this league's rules with the position
        the record held for the player then, or else the first it held, which
        is how ESPN reaches this league's projection too.

        The `weeks` argument narrows the weekly histories to the weeks named,
        each present even where nothing was recorded; left out, every week
        recorded comes back. The season, rest-of-season and status histories
        come back whatever it names. ESPN revises every week still to come in
        batches a few times a day: each week's history moves on about two days
        in five and the season's on most days. A busy player's histories
        together run to several hundred changes by December, so a call that
        leaves out `weeks` fits only one or two such players. Name the weeks
        the question is about. A call returning more than 1,000 changes is
        refused, saying how many it holds.

        A player the recorder never saw comes back empty, which is also what
        an id ESPN does not know looks like. `recorded_since` is when the
        recorder's polling began this season and `last_polled` its latest
        poll, and both are null before it has polled. Nothing after
        `last_polled` was observed. A history can also hold figures seen
        before polling began, so entries can predate `recorded_since`: each
        was seen when it is dated, but how long it had stood and what it did
        before the next entry went unobserved.
        """
        installation = read_installation()
        season = installation.season
        ids = list(dict.fromkeys(player_ids))
        polled: tuple[float, float] | None = None
        gaps: tuple[tuple[float, float], ...] = ()
        changes: tuple[ProjectionChange, ...] = ()
        details: tuple[PlayerChange, ...] = ()
        if history_path().exists():
            with closing(open_history(readonly=True)) as history:
                polled = history.read_between(source=TEMPLATE, season=season)
                gaps = history.gaps(source=TEMPLATE, season=season, longer_than=GAP)
                changes = history.projection_changes(season=season, player_ids=ids)
                details = history.player_changes(season=season, player_ids=ids)
        league = await read_league(
            espn, season=season, league_id=installation.league_id
        )
        rules = scoring(league.scoring_rules)
        players = tuple(
            _player_history(player_id, changes, details, weeks, rules)
            for player_id in ids
        )
        unnarrowed = sum(
            len(player.season) + len(player.rest_of_season) + len(player.statuses)
            for player in players
        )
        held = unnarrowed + sum(
            sum(map(len, player.weeks.values())) for player in players
        )
        if held > MAX_HISTORY_CHANGES:
            # Naming weeks narrows only the weekly histories, and one week
            # can be narrowed no further.
            fewer_weeks = (weeks is None or len(set(weeks)) > 1) and (
                unnarrowed <= MAX_HISTORY_CHANGES
            )
            raise ValueError(
                f"these players' history holds {held} changes, more than the "
                f"{MAX_HISTORY_CHANGES} one call returns; name fewer players"
                + (", or only the weeks the question is about" if fewer_weeks else "")
            )
        # Only a stretch ending where an entry was first seen widens how that
        # entry is dated, which also keeps the gaps within the entries' count.
        entered = {
            moment
            for player in players
            for history in (
                *player.weeks.values(),
                player.season,
                player.rest_of_season,
                player.statuses,
            )
            for moment in history
        }
        return ProjectionHistory(
            recorded_since=None if polled is None else _polled(polled[0]),
            last_polled=None if polled is None else _polled(polled[1]),
            gaps=tuple(
                RecordingGap(_polled(start), _polled(end))
                for start, end in gaps
                if _polled(end) in entered
            ),
            players=players,
        )

    @server.tool()
    async def espn_get_simulation_history(
        team_ids: Annotated[
            Sequence[int] | None, Field(min_length=1, max_length=4)
        ] = None,
    ) -> SimulationHistory:
        """ESPN's own simulation of this league's season, as this installation
        recorded it: each team's chance of the title, a first-round bye and the
        playoffs, run by run.

        What answers what ESPN gives a team, to set beside the season odds, and
        how ESPN's figures moved. ESPN plays the rest of the season out 4,000
        times each night and after some changes during the day, so its chances
        also shift a little between runs by chance. They are a check, not a
        target.

        `team_ids` defaults to this installation's team. Each history maps when
        ESPN made a run to the figure from then on, from 0 to 1 to the whole
        percent, kept only where it moved. `draft_day` is ESPN's run at the
        draft. The recorder reads every three hours while the installation runs,
        so a run ESPN replaced in between is missing. `recorded_since` is its
        first read this season and `last_read` its latest, both null before one.
        A team it never saw comes back empty. A call returning more than 1,000
        changes is refused, saying how many it holds.
        """
        installation = read_installation()
        season = installation.season
        ids = list(dict.fromkeys(team_ids or (installation.team_id,)))
        read: tuple[float, float] | None = None
        changes: tuple[SimulationChange, ...] = ()
        if history_path().exists():
            with closing(open_history(readonly=True)) as history:
                read = history.read_between(source=SIMULATION, season=season)
                changes = history.simulation_changes(
                    season=season, league_id=installation.league_id, team_ids=ids
                )
        teams = tuple(_team_simulation(team_id, changes) for team_id in ids)
        held = sum(
            len(team.title_chance) + len(team.bye_chance) + len(team.playoff_chance)
            for team in teams
        )
        if held > MAX_HISTORY_CHANGES:
            raise ValueError(
                f"these teams' history holds {held} changes, more than the "
                f"{MAX_HISTORY_CHANGES} one call returns"
                + ("; name fewer teams" if len(ids) > 1 else "")
            )
        return SimulationHistory(
            recorded_since=None if read is None else _polled(read[0]),
            last_read=None if read is None else _polled(read[1]),
            teams=teams,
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

    @server.tool()
    async def espn_set_lineup(placements: Sequence[SlotPlacement]) -> LineupResult:
        """Set your starting lineup for the week the league is on.

        `placements` names every starting seat this league fields, once
        each, with the player to start there. Slots are named as
        `espn_get_league_settings` and `espn_get_roster` name them, and a
        league fielding two of a slot takes two entries under that name. A
        seat you mean to leave empty is named with a null `player_id`; the
        platform accepts an empty seat.

        A lineup that does not account for every seat is refused rather than
        applied, so a partial one cannot quietly bench the players it forgot.
        Everyone rostered and not placed here is benched, which is what makes
        naming all the seats the whole of the instruction.

        A player on injured reserve stays there; activating one is a roster
        move rather than a lineup change, and naming him is refused.

        Nothing here checks the lineup is legal. Bring one
        `fantasy_validate_lineup_change` or `fantasy_optimize_current_lineup`
        produced, and read what comes back rather than assuming: ESPN refuses
        what is left, and that refusal is the only legality check on this path.

        The lineup you send is applied against your roster as it stands when
        this runs, not against an earlier reading, so it is safe close to a
        deadline.

        `moves` is what the change does, each player named beside his
        `player_id`, and a dry run reports it having sent nothing. Only the
        players it names are touched. It is empty where the lineup already
        stands as asked, and empty too where this installation permits no
        writes.

        Four outcomes come back and they ask different things of you:

        `accepted`: ESPN took the change and said so. `transaction_id` is what
        it filed the change under.
        `refused`: it did not land, and the lineup is as it was. `reason` names
        the condition where this can name one, and `detail` is ESPN's own words
        for it, which is usually the only thing that says why.
        `unacknowledged`: it may have landed. Settle it by reading the roster
        back, never by sending it again.
        `not_submitted`: it never reached ESPN, and it is the only outcome a
        resend is safe for. `reason` is `already_set` where the lineup is
        already the one you asked for, the write mode where this installation
        permits no writes or plans them without sending, and `cooling_down`
        where the adapter is holding back from ESPN.
        """
        installation = read_installation()
        credentials = read_credentials()
        names = await league_names(installation, holders=False)
        named = Counter(placement.slot for placement in placements)
        unknown = sorted(named.keys() - names.startable.keys())
        if unknown:
            raise ValueError(
                f"this league starts no {', '.join(unknown)}; "
                f"it fields {_seat_list(names.seats)}"
            )
        if named != Counter(names.seats):
            raise ValueError(
                f"a lineup names every starting seat once, and this names "
                f"{_seat_list(named) or 'none'}; this league fields "
                f"{_seat_list(names.seats)}. Give a seat nobody is to start "
                f"a null player_id rather than leaving it out"
            )
        placed: dict[int, int] = {}
        for placement in placements:
            if placement.player_id is None:
                continue
            if placement.player_id in placed:
                raise ValueError(f"player {placement.player_id} is placed twice")
            placed[placement.player_id] = names.startable[placement.slot]
        write = await submit_lineup(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            team_id=installation.team_id,
            scoring_period=names.current_scoring_period,
            member_id=credentials.swid,
            placements=placed,
            mode=configured_write_mode(),
        )
        players = await named_after_write(
            installation, (move.player_id for move in write.moves)
        )
        return LineupResult(
            outcome=write.outcome,
            moves=tuple(
                LineupChange(
                    **vars(_named(players, move.player_id)),
                    from_slot=slot_name(names.slots, move.from_slot_id),
                    to_slot=slot_name(names.slots, move.to_slot_id),
                )
                for move in write.moves
            ),
            transaction_id=write.transaction_id,
            reason=write.reason,
            detail=write.detail,
        )

    async def trade_result(
        installation: Installation, write: TradeWrite
    ) -> TradeResult:
        players = await named_after_write(
            installation, (item.player_id for item in write.offer)
        )
        return TradeResult(
            outcome=write.outcome,
            offer=tuple(
                TradedPlayer(
                    **vars(_named(players, item.player_id)),
                    from_team_id=item.from_team_id,
                    to_team_id=item.to_team_id,
                )
                for item in write.offer
            ),
            transaction_id=write.transaction_id,
            reason=write.reason,
            detail=write.detail,
        )

    async def trade_answer(action: TradeAnswer, transaction_id: str) -> TradeResult:
        installation = read_installation()
        return await trade_result(
            installation,
            await submit_trade_answer(
                espn,
                action=action,
                season=installation.season,
                league_id=installation.league_id,
                team_id=installation.team_id,
                member_id=read_credentials().swid,
                transaction_id=transaction_id,
                mode=configured_write_mode(),
            ),
        )

    @server.tool()
    async def espn_propose_trade(
        to_team_id: int,
        you_send: Sequence[int] = (),
        you_receive: Sequence[int] = (),
    ) -> TradeResult:
        """Offer a trade to another team.

        `to_team_id` is the counterparty, named the way
        `espn_get_standings` names a team. `you_send` and `you_receive` are
        player ids, taken the way `espn_get_roster` and `espn_find_players`
        report them. Either side may be empty, which is a gift; both empty is
        refused.

        Every player is checked against the roster actually holding him when
        this runs, because the offer has to say which team he leaves. One
        neither side is holding is refused rather than offered, so a stale
        reading cannot become an offer for a player somebody already traded
        away.

        Nothing here checks the trade is legal or wise. Bring one
        `fantasy_evaluate_trade` has answered on. A locked player, a deadline
        already passed, and a package this league does not permit are ESPN's
        to refuse, and that refusal is the only legality check on this path.

        The offer stands until the other team answers it or ESPN expires it:
        48 hours after it is made, or at the league's trade deadline if that
        comes first. A deadline moved later afterwards does not extend it.
        `espn_get_pending_transactions` carries the offer once it is filed,
        with the moment it lapses as `expires_at`.

        `offer` is what the trade moves, each player named beside his
        `player_id`, and a dry run reports it having sent nothing. It is empty
        where this installation permits no writes.

        Four outcomes come back and they ask different things of you:

        `accepted`: ESPN took the offer and said so. `transaction_id` is what
        it filed the offer under, where ESPN named one; where it did not, read
        the offer back from `espn_get_pending_transactions` for its id.
        `refused`: it did not land, so no offer stands and nothing moved.
        `offer` is still the package ESPN turned down. `reason` names the
        condition where this can name one, and `detail` is ESPN's own words
        for it, which is usually the only thing that says why.
        `unacknowledged`: it may have landed. Settle it by reading the pending
        transactions back, never by sending it again: a second send is a
        second offer.
        `not_submitted`: it never reached ESPN, and it is the only outcome a
        resend is safe for. `reason` is the write mode where this installation
        permits no writes or plans them without sending, and `cooling_down`
        where the adapter is holding back from ESPN.
        """
        installation = read_installation()
        return await trade_result(
            installation,
            await submit_trade_proposal(
                espn,
                season=installation.season,
                league_id=installation.league_id,
                team_id=installation.team_id,
                counterparty_team_id=to_team_id,
                member_id=read_credentials().swid,
                sends=you_send,
                receives=you_receive,
                mode=configured_write_mode(),
            ),
        )

    @server.tool()
    async def espn_cancel_trade(transaction_id: str) -> TradeResult:
        """Withdraw an offer this team made and the other has not answered.

        `transaction_id` is the offer's own id, as
        `espn_get_pending_transactions` reports it. An offer another team made
        is not yours to withdraw; decline it instead.

        Withdrawing files a record pointing back at the offer rather than
        removing it. `espn_get_pending_transactions` going empty of the offer
        is what says the withdrawal landed.

        Four outcomes come back and they ask different things of you:

        `accepted`: ESPN took the withdrawal and said so. `transaction_id` is
        the record it filed, where ESPN named one.
        `refused`: it did not land, and the offer stands. `reason` names the
        condition where this can name one, and `detail` is ESPN's own words
        for it. An offer already answered or expired is refused here.
        `unacknowledged`: it may have landed. Settle it by reading the pending
        transactions back rather than by sending it again.
        `not_submitted`: it never reached ESPN. `reason` is the write mode
        where this installation permits no writes or plans them without
        sending, and `cooling_down` where the adapter is holding back from
        ESPN. There is nothing to preview here, so a dry run reports only that
        it sent nothing.
        """
        return await trade_answer("cancel", transaction_id)

    @server.tool()
    async def espn_accept_trade(transaction_id: str) -> TradeResult:
        """Accept an offer another team made to this one.

        `transaction_id` is the offer's own id, as
        `espn_get_pending_transactions` reports it.

        **Accepting is not executing.** The trade then waits out this league's
        review window, which `espn_get_league_settings` reports as revision
        hours, and the rosters do not move until it ends. In season, a window
        that would end after any of the trade's players kicks off runs instead
        to the end of the scoring period, so those players play the week for
        the teams they are on. `processes_at` in
        `espn_get_pending_transactions` is when it is due. A league that
        reviews for no hours executes at once. During review the trade is
        visible to every team, and where the league requires veto votes it can
        still be stopped.

        Nothing here checks the trade is worth taking. Bring one
        `fantasy_evaluate_trade` has answered on, and read the roster back
        once the window has passed rather than assuming the players moved.

        Four outcomes come back and they ask different things of you:

        `accepted`: ESPN took the acceptance and said so. `transaction_id` is
        the record it filed, where ESPN named one.
        `refused`: it did not land, and the offer is as it was. `reason` names
        the condition where this can name one, and `detail` is ESPN's own
        words for it. An offer already withdrawn or expired is refused here.
        `unacknowledged`: it may have landed. Settle it by reading the pending
        transactions back rather than by sending it again: an acceptance that
        landed leaves the trade there for the whole review window, at a stage
        of its own rather than as an offer awaiting an answer.
        `not_submitted`: it never reached ESPN. `reason` is the write mode
        where this installation permits no writes or plans them without
        sending, and `cooling_down` where the adapter is holding back from
        ESPN. There is nothing to preview here, so a dry run reports only that
        it sent nothing.
        """
        return await trade_answer("accept", transaction_id)

    @server.tool()
    async def espn_reject_trade(transaction_id: str) -> TradeResult:
        """Decline an offer another team made to this one.

        `transaction_id` is the offer's own id, as
        `espn_get_pending_transactions` reports it. The decline carries no
        message to the counterparty; ESPN accepts one and nothing here sends
        it.

        Declining files a record pointing back at the offer rather than
        removing it. `espn_get_pending_transactions` going empty of the offer
        is what says the decline landed.

        Declining is final for that offer. There is no counter here: a
        different package is a fresh `espn_propose_trade`.

        Four outcomes come back and they ask different things of you:

        `accepted`: ESPN took the decline and said so. `transaction_id` is the
        record it filed, where ESPN named one.
        `refused`: it did not land, and the offer stands. `reason` names the
        condition where this can name one, and `detail` is ESPN's own words
        for it. An offer already withdrawn or expired is refused here.
        `unacknowledged`: it may have landed. Settle it by reading the pending
        transactions back rather than by sending it again.
        `not_submitted`: it never reached ESPN. `reason` is the write mode
        where this installation permits no writes or plans them without
        sending, and `cooling_down` where the adapter is holding back from
        ESPN. There is nothing to preview here, so a dry run reports only that
        it sent nothing.
        """
        return await trade_answer("reject", transaction_id)

    async def acquisition(
        submit: Callable[..., Awaitable[AcquisitionWrite]], **move: int | None
    ) -> AcquisitionResult:
        installation = read_installation()
        write = await submit(
            espn,
            season=installation.season,
            league_id=installation.league_id,
            team_id=installation.team_id,
            member_id=read_credentials().swid,
            mode=configured_write_mode(),
            **move,
        )
        add, drop = (
            (None, None)
            if write.move is None
            else (
                write.move.add,
                write.move.drop,
            )
        )
        players = await named_after_write(
            installation, (pid for pid in (add, drop) if pid is not None)
        )
        return AcquisitionResult(
            outcome=write.outcome,
            added=None if add is None else _named(players, add),
            dropped=None if drop is None else _named(players, drop),
            transaction_id=write.transaction_id,
            reason=write.reason,
            detail=write.detail,
        )

    @server.tool()
    async def espn_add_free_agent(player_id: int) -> AcquisitionResult:
        """Add a free agent to your roster outright, into a place already free.

        `player_id` is taken the way `espn_find_players` reports it, and he
        lands on your bench. Only a player whose `status` is `free agent` is
        added this way; one on waivers is claimed instead.

        This drops nobody, so it needs a free place on the roster.
        `fantasy_validate_transaction` says whether there is one, and
        `espn_add_drop` makes room and fills it as one transaction.

        It executes at once rather than waiting on a waiver run. Nothing here
        checks the add is legal or wise: ESPN refuses what is left, and that
        refusal is the only legality check on this path.

        `added` is the player the add names, and a dry run reports it having
        sent nothing. It is empty where this installation permits no writes.

        Four outcomes come back and they ask different things of you:

        `accepted`: ESPN took the write and said so. `transaction_id` is what
        it filed it under, where ESPN named one.
        `refused`: it did not land, and the roster is as it was. `reason` names
        the condition where this can name one, and `detail` is ESPN's own words
        for it, which is usually the only thing that says why.
        `unacknowledged`: it may have landed. Settle it by reading the player back
        with `espn_get_player`, never by sending it again: his `status` moves
        at once, while a roster read has gone on listing a dropped player
        after the drop landed.
        `not_submitted`: it never reached ESPN, and it is the only outcome a
        resend is safe for. `reason` is the write mode where this installation
        permits no writes or plans them without sending, and `cooling_down`
        where the adapter is holding back from ESPN.
        """
        return await acquisition(submit_roster_move, add=player_id, drop=None)

    @server.tool()
    async def espn_drop_player(player_id: int) -> AcquisitionResult:
        """Release a player from your roster, adding nobody in his place.

        `player_id` is taken the way `espn_get_roster` reports it, and he is
        checked against your roster as it stands when this runs: one it does
        not hold is refused rather than sent.

        A dropped player goes to waivers for this league's waiver period, and
        any team can claim him there. Getting him back is a claim like
        anyone else's, so this is not undone by adding him again.

        `dropped` is the player the drop names, and a dry run reports it having
        sent nothing. It is empty where this installation permits no writes.

        Four outcomes come back and they ask different things of you:

        `accepted`: ESPN took the write and said so. `transaction_id` is what
        it filed it under, where ESPN named one.
        `refused`: it did not land, and the roster is as it was. `reason` names
        the condition where this can name one, and `detail` is ESPN's own words
        for it, which is usually the only thing that says why.
        `unacknowledged`: it may have landed. Settle it by reading the player back
        with `espn_get_player`, never by sending it again: his `status` moves
        at once, while a roster read has gone on listing a dropped player
        after the drop landed.
        `not_submitted`: it never reached ESPN, and it is the only outcome a
        resend is safe for. `reason` is the write mode where this installation
        permits no writes or plans them without sending, and `cooling_down`
        where the adapter is holding back from ESPN.
        """
        return await acquisition(submit_roster_move, add=None, drop=player_id)

    @server.tool()
    async def espn_add_drop(
        add_player_id: int, drop_player_id: int
    ) -> AcquisitionResult:
        """Add a free agent and release a player from your roster as one move.

        `add_player_id` is a free agent, taken the way `espn_find_players`
        reports him, and lands on your bench. `drop_player_id` is checked
        against your roster as it stands when this runs: one it does not hold
        is refused rather than sent. A player on waivers is claimed instead,
        with `espn_submit_waiver_claim` or `espn_submit_faab_claim`.

        Both happen or neither does, so the roster is never left a player short
        in between. It executes at once, and the dropped player goes to waivers
        for this league's waiver period.

        Nothing here checks the pair is legal or wise. Bring one
        `fantasy_simulate_roster_change` has priced, and read what comes back
        rather than assuming: ESPN refuses what is left, and that refusal is the
        only legality check on this path.

        `added` and `dropped` are the players the move names, and a dry run
        reports them having sent nothing. Both are empty where this
        installation permits no writes.

        Four outcomes come back and they ask different things of you:

        `accepted`: ESPN took the write and said so. `transaction_id` is what
        it filed it under, where ESPN named one.
        `refused`: it did not land, and the roster is as it was. `reason` names
        the condition where this can name one, and `detail` is ESPN's own words
        for it, which is usually the only thing that says why.
        `unacknowledged`: it may have landed. Settle it by reading the player back
        with `espn_get_player`, never by sending it again: his `status` moves
        at once, while a roster read has gone on listing a dropped player
        after the drop landed.
        `not_submitted`: it never reached ESPN, and it is the only outcome a
        resend is safe for. `reason` is the write mode where this installation
        permits no writes or plans them without sending, and `cooling_down`
        where the adapter is holding back from ESPN.
        """
        return await acquisition(
            submit_roster_move, add=add_player_id, drop=drop_player_id
        )

    @server.tool()
    async def espn_submit_waiver_claim(
        player_id: int, drop_player_id: int | None = None
    ) -> AcquisitionResult:
        """Claim a player on waivers, in a league that claims without bidding.

        `player_id` is a player whose `status` is `waivers`, taken the way
        `espn_find_players` reports him. `drop_player_id` is who goes if the
        claim succeeds, checked against your roster as it stands when this
        runs; leave it out only where the roster will have a place free when
        the claim processes. A league that bids for players takes its claims
        through `espn_submit_faab_claim`, and one sent here is refused.

        The claim waits for the waiver run that `waiver_clears_at` names, and
        nothing moves until then. Whether it succeeds is the run's to decide,
        by waiver priority against every other team's claims on him.
        `espn_cancel_waiver_claim` withdraws it while it is pending, and
        `espn_reorder_waiver_claims` sets where it stands among your claims.

        `added` and `dropped` are the players the claim names, and a dry run
        reports them having sent nothing. Both are empty where this
        installation permits no writes. Once filed, the claim is in
        `espn_get_pending_transactions` until the run settles it.

        Four outcomes come back and they ask different things of you:

        `accepted`: ESPN took the write and said so. `transaction_id` is what
        it filed it under, where ESPN named one.
        `refused`: it did not land, and the roster is as it was. `reason` names
        the condition where this can name one, and `detail` is ESPN's own words
        for it, which is usually the only thing that says why.
        `unacknowledged`: it may have landed. Settle it by reading the pending
        transactions back, never by sending it again.
        `not_submitted`: it never reached ESPN, and it is the only outcome a
        resend is safe for. `reason` is the write mode where this installation
        permits no writes or plans them without sending, and `cooling_down`
        where the adapter is holding back from ESPN.
        """
        return await acquisition(
            submit_waiver_claim, add=player_id, drop=drop_player_id, bid=None
        )

    @server.tool()
    async def espn_submit_faab_claim(
        player_id: int,
        bid: Annotated[int, Field(ge=0)],
        drop_player_id: int | None = None,
    ) -> AcquisitionResult:
        """Bid on a player on waivers, in a league that acquires on a budget.

        `player_id` is a player whose `status` is `waivers`, taken the way
        `espn_find_players` reports him, and `bid` is what you offer from your
        budget. `drop_player_id` is who goes if the bid wins, checked against
        your roster as it stands when this runs; leave it out only where the
        roster will have a place free when the claim processes. A league with
        no budget takes its claims through `espn_submit_waiver_claim`, and one
        sent here is refused.

        `espn_get_league_settings` carries the budget and the minimum bid, and
        ESPN refuses a bid outside them. Nothing is reserved when the bid is
        filed, so bids still pending count against the budget only in your own
        arithmetic.

        The claim waits for the waiver run that `waiver_clears_at` names, and
        nothing moves until then. `espn_cancel_waiver_claim` withdraws it
        while it is pending.

        `added` and `dropped` are the players the bid names, and a dry run
        reports them having sent nothing. Both are empty where this
        installation permits no writes. Once filed, the bid is in
        `espn_get_pending_transactions` until the run settles it.

        Four outcomes come back and they ask different things of you:

        `accepted`: ESPN took the write and said so. `transaction_id` is what
        it filed it under, where ESPN named one.
        `refused`: it did not land, and the roster is as it was. `reason` names
        the condition where this can name one, and `detail` is ESPN's own words
        for it, which is usually the only thing that says why.
        `unacknowledged`: it may have landed. Settle it by reading the pending
        transactions back, never by sending it again.
        `not_submitted`: it never reached ESPN, and it is the only outcome a
        resend is safe for. `reason` is the write mode where this installation
        permits no writes or plans them without sending, and `cooling_down`
        where the adapter is holding back from ESPN.
        """
        return await acquisition(
            submit_waiver_claim, add=player_id, drop=drop_player_id, bid=bid
        )

    def claims_result(write: AcquisitionWrite) -> ClaimsResult:
        return ClaimsResult(
            outcome=write.outcome,
            transaction_id=write.transaction_id,
            reason=write.reason,
            detail=write.detail,
        )

    @server.tool()
    async def espn_cancel_waiver_claim(transaction_id: str) -> ClaimsResult:
        """Withdraw one of your pending waiver claims or FAAB bids.

        `transaction_id` is the claim's own id, as
        `espn_get_pending_transactions` reports it. Withdrawing is immediate
        and cannot be undone: the claim is gone from the run, and filing it
        again puts it back at the end of your claims.

        In a league without a budget, your claims behind it each move up one
        place in `claim_order`.

        Four outcomes come back and they ask different things of you:

        `accepted`: ESPN took the withdrawal and said so. `transaction_id` is
        the record it filed, where ESPN named one.
        `refused`: it did not land, and the claim stands. `reason` names the
        condition where this can name one, and `detail` is ESPN's own words
        for it.
        `unacknowledged`: it may have landed. Settle it by reading the pending
        transactions back, never by sending it again.
        `not_submitted`: it never reached ESPN. `reason` is the write mode
        where this installation permits no writes or plans them without
        sending, and `cooling_down` where the adapter is holding back from
        ESPN. There is nothing to preview here, so a dry run reports only that
        it sent nothing.
        """
        installation = read_installation()
        return claims_result(
            await submit_claim_cancel(
                espn,
                season=installation.season,
                league_id=installation.league_id,
                team_id=installation.team_id,
                member_id=read_credentials().swid,
                transaction_id=transaction_id,
                mode=configured_write_mode(),
            )
        )

    @server.tool()
    async def espn_reorder_waiver_claims(
        transaction_ids: Annotated[Sequence[str], Field(min_length=1)],
    ) -> ClaimsResult:
        """Set the order your pending waiver claims are tried in.

        `transaction_ids` is every one of your pending claims, by the id
        `espn_get_pending_transactions` reports, the one to try first first.
        The order is replaced whole, so a list leaving one of your claims out,
        naming one twice, or naming one that is no longer pending is refused
        rather than sent. Your claims are read fresh when this runs, so the
        check is against what is pending now.

        This is for a league without a budget, and is refused in one that bids:
        how ESPN orders claims beside their bids is not established.

        A dry run checks the list the same way and sends nothing. ESPN does
        not echo the ids back, so settle what it stored from `claim_order` in
        `espn_get_pending_transactions`.

        Four outcomes come back and they ask different things of you:

        `accepted`: ESPN took the order and said so.
        `refused`: it did not land, and your claims keep the order they had.
        `reason` names the condition where this can name one, and `detail` is
        ESPN's own words for it.
        `unacknowledged`: it may have landed. Settle it by reading the pending
        transactions back; sending the same order again is harmless.
        `not_submitted`: it never reached ESPN. `reason` is the write mode
        where this installation permits no writes or plans them without
        sending, and `cooling_down` where the adapter is holding back from
        ESPN.
        """
        installation = read_installation()
        return claims_result(
            await submit_claim_order(
                espn,
                season=installation.season,
                league_id=installation.league_id,
                team_id=installation.team_id,
                transaction_ids=transaction_ids,
                mode=configured_write_mode(),
            )
        )

    return server


def _status(checked: ConnectionCheck) -> ConnectionStatus:
    return ConnectionStatus(
        status=checked.health, detail=checked.detail, league=checked.identity
    )


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    build_server().run()


def set_credentials_main() -> None:
    """Install the pair read from standard input as `{"swid": ..., "espn_s2": ...}`
    and print the outcome as JSON."""
    configure(service=SERVICE, destination=log_file(SERVICE))
    submitted = json.load(sys.stdin)
    try:
        candidate = staged_credentials(
            swid=submitted["swid"], espn_s2=submitted["espn_s2"]
        )
    except ValueError as malformed:
        status = {"status": "malformed", "detail": str(malformed), "league": None}
    else:
        status = asdict(asyncio.run(set_credentials(candidate)))
    print(json.dumps(status))
