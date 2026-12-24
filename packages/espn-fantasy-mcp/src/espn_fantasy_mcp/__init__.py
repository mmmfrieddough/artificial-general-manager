"""Agent-facing stdio MCP adapter for ESPN Fantasy."""

import asyncio
import json
import logging
import sqlite3
import sys
import time
import unicodedata
from bisect import bisect_right
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from functools import cache
from importlib.metadata import version
from typing import Annotated, Literal

from espn_fantasy import (
    AUTO_DRAFT_NAMES,
    DROPPED,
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
    NflGame,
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
    read_season_projections,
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
from espn_fantasy.transport import EspnHttpClient, EspnTransportError, TransportPolicy
from espn_fantasy.writes import LINEUP_ITEM
from fantasy_data.playing import (
    carrying_results,
    health_by_player,
    lines_before_pulled,
    status_of,
)
from fantasy_engine import (
    UNPROJECTED,
    LineCandidate,
    Position,
    ProjectedWeek,
    SeasonValue,
    season_value,
    starter_lines,
)
from fantasy_engine.coming_projections import Coming
from fantasy_engine.projection_chain import Chain
from fantasy_engine.promoted_line import Played
from fantasy_engine.scoring import ScoringRule as Rule
from fantasy_mcp import NamedPlayer, Server
from fantasy_state import (
    DRAFT_DAY,
    LEAGUE,
    MATCHUPS,
    REST_OF_SEASON,
    SEASON,
    SIMULATION,
    TEMPLATE,
    Installation,
    NotConfigured,
    PlayerChange,
    ProjectionChange,
    PulledWeek,
    SimulationChange,
    SqliteHistory,
    UnknownSchema,
    WeeklyChange,
    bind_league,
    bound_league,
    history_path,
    install_credentials,
    is_bound,
    keep,
    league_points,
    miss_chances,
    open_activity_topics,
    open_espn_cache,
    open_history,
    open_read_cache,
    pulled,
    pulled_weeks,
    read_bound_league,
    read_bound_matchups,
    read_credentials,
    read_installation,
    scoring,
    state_path,
)
from fantasy_telemetry import configure, log_file
from mcp.server.mcpserver import MCPServer
from pydantic import AwareDatetime, Field, TypeAdapter

from .absence_effects import DEFAULT_STATS, AbsenceEffects, AbsenceRequest, Scenario
from .coming import (
    GAP,
    Freshness,
    FreshnessOf,
    Recent,
    coming_projections,
    freshness_of,
    game_summary,
    over_weeks,
    played_week,
    projection_status,
    taken_in,
)
from .estimates import (
    OFFENCE,
    POSITIONS,
    OutEstimate,
    backup_estimate,
    box_score,
    clubs_in,
    played_for,
    prior_absences,
    replacement,
    was_projected,
    withheld,
)
from .passer_history import passer_history
from .player_stats import Revision, StatSelection, Window, figures, selected
from .writes import (
    AcquisitionWrite,
    AcquisitionWriteReason,
    BoardWrite,
    LineupWrite,
    LineupWriteReason,
    TradeWrite,
    TradeWriteReason,
    WriteOutcome,
    configured_write_mode,
    submit_claim_cancel,
    submit_claim_order,
    submit_draft_board,
    submit_roster_move,
    submit_slot_moves,
    submit_trade_answer,
    submit_trade_proposal,
    submit_waiver_claim,
)

SERVICE = "espn-fantasy-mcp"

_logger = logging.getLogger(__name__)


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
    position_limits: Mapping[str, int | None]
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
        position_limits={
            name: roster.position_limits.get(position)
            for position, name in POSITION_NAMES.items()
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
OfferId = Annotated[
    str,
    Field(
        description="The offer's own id, as `espn_get_pending_transactions` reports it."
    ),
]
PlayerOnWaivers = Annotated[
    int,
    Field(
        description="A player whose `status` is `waivers`, as `espn_find_players` reports him."
    ),
]
RosteredPlayer = Annotated[
    int,
    Field(
        description=(
            "A player on your roster, checked against it as it stands when this"
            " runs; one it does not hold is refused."
        )
    ),
]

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
class IfPlays:
    points: float
    pulled_at: datetime


@dataclass(frozen=True)
class PlayerProjections(NamedPlayer):
    rest_of_season: SeasonValue
    rest_of_season_freshness: Freshness
    projections: Mapping[int, float | Literal["bye"] | None]
    freshness: Mapping[int, Freshness]
    estimated: Mapping[int, float]
    live_opponents: Mapping[int, str]
    estimated_per_game: float | None
    if_plays: Mapping[int, IfPlays]
    if_out: tuple[OutEstimate, ...]
    if_out_withheld: Mapping[int, str] | None
    absence_effects: Mapping[int, AbsenceEffects | str] | None


@dataclass(frozen=True)
class WeekStats:
    club: str
    game: PlayerWeek
    state: Literal["live", "final", "upcoming", "bye", "unknown"]
    ended_at: datetime | None
    projected: Mapping[str, float] | None
    predicted: Mapping[str, float] | None
    live_opponent: str | None
    actual: Mapping[str, float] | None
    club_actual: Mapping[str, float] | None
    freshness: Freshness


@dataclass(frozen=True)
class PlayerStats(NamedPlayer):
    weeks: Mapping[int, WeekStats]


@dataclass(frozen=True)
class StatReport:
    age_seconds: float
    prediction_as_of: datetime | None
    players: tuple[PlayerStats, ...]


@dataclass(frozen=True)
class PlayerHistory:
    player_id: int
    weeks: Mapping[int, Mapping[datetime, float | Revision | None]]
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


def _check_size(
    report: StatReport | ProjectionHistory | tuple[PlayerProjections, ...],
) -> None:
    # Leave room for differences in rendering below the 64,000-character cutoff.
    if len(TypeAdapter(type(report)).dump_json(report, indent=2)) > 63_000:
        raise ValueError(
            "Too many stats for one reply. Narrow the players, weeks, stats,"
            " or observation window."
        )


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


MAX_HISTORY_CHANGES = 1000
"""A history entry without stat lines takes about 50 characters of the
runtime's 64,000-character limit. Stat lines vary too much to budget by count."""


def _polled(at: float) -> datetime:
    # Whole seconds, since a poll dates a change no closer than the poll before.
    return datetime.fromtimestamp(int(at), UTC)


FULL_HISTORY = Window(None, None)


def _changed[T](
    entries: Iterable[tuple[float, T]], window: Window = FULL_HISTORY
) -> dict[datetime, T]:
    """Each value that differs from the one before it, since the record keeps a
    value again wherever anything beside it moved."""
    moved: dict[datetime, T] = {}
    last: T | Literal["unseen"] = "unseen"
    for at, value in entries:
        if value != last:
            moment = _polled(at)
            if window.until is not None and moment > window.until:
                break
            if window.since is not None and moment < window.since:
                # Keep the last value before the window for comparison.
                moved.clear()
            moved[moment] = last = value
    return moved


def _player_history(
    player_id: int,
    changes: Iterable[ProjectionChange],
    details: Iterable[PlayerChange],
    weeks: Sequence[int] | None,
    rules: Mapping[int, Rule],
    stats: StatSelection | None,
    window: Window,
) -> PlayerHistory:
    mine = [detail for detail in details if detail.player_id == player_id]
    # A history can hold a player's details from before it held his position.
    first_position = next(
        (detail.position_id for detail in mine if detail.position_id is not None), None
    )

    def position(attempt_id: int) -> int | None:
        # The position the record held for him when the projection was seen,
        # or else the first it held, for the league's rules that score a
        # position apart. The search needs `details` oldest first.
        then = bisect_right(mine, attempt_id, key=lambda detail: detail.attempt_id)
        position_id = mine[then - 1].position_id if then else None
        return first_position if position_id is None else position_id

    ids = selected(stats) if stats is not None else None
    weekly: dict[int, list[tuple[float, float | Revision | None]]] = {}
    totals: dict[str, list[tuple[float, float | None]]] = {}
    for change in changes:
        if change.player_id != player_id:
            continue
        week = change.week
        if week is not None and weeks is not None and week not in weeks:
            continue
        # Compare points at ESPN's display precision. A requested stat can
        # still change even when the displayed points stay the same.
        points = (
            None
            if change.stats is None
            else round(
                league_points(change.stats, rules, position(change.attempt_id)), 2
            )
        )
        if week is None:
            totals.setdefault(change.split, []).append((change.seen_at, points))
            continue
        value: float | Revision | None = points
        if stats is not None and points is not None and change.stats is not None:
            value = Revision(points, figures(change.stats, ids))
        weekly.setdefault(week, []).append((change.seen_at, value))
    shown = sorted(weekly if weeks is None else set(weeks))
    return PlayerHistory(
        player_id=player_id,
        weeks={week: _changed(weekly.get(week, ()), window) for week in shown},
        season=_changed(totals.get(SEASON, ()), window),
        rest_of_season=_changed(totals.get(REST_OF_SEASON, ()), window),
        statuses=_changed(
            ((detail.seen_at, detail.injury_status) for detail in mine), window
        ),
    )


def _team_simulation(
    team_id: int, changes: Iterable[SimulationChange]
) -> TeamSimulationHistory:
    draft_day: SimulationOdds | None = None
    runs: list[tuple[float, SimulationOdds]] = []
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
            runs.append((change.run_at, odds))
    return TeamSimulationHistory(
        team_id=team_id,
        draft_day=draft_day,
        title_chance=_changed((at, odds.title_chance) for at, odds in runs),
        bye_chance=_changed((at, odds.bye_chance) for at, odds in runs),
        playoff_chance=_changed((at, odds.playoff_chance) for at, odds in runs),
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
    weeks: Mapping[int, tuple[Position, Sequence[ProjectedWeek]]]
    """By player id, his position and the weeks his value is figured over."""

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

    fielded: Mapping[str, int]
    """Every slot the league fields, the bench and injured reserve among them,
    by the name a roster shows it under."""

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


def _position(position_id: int) -> str:
    return POSITION_NAMES.get(position_id, f"position {position_id}")


def _abbrev(names: _LeagueNames, team_id: int) -> str:
    pro_team = names.nfl.teams.get(team_id)
    return f"NFL team {team_id}" if pro_team is None else pro_team.abbrev


def _bye_week(player: Player, names: _LeagueNames) -> int | None:
    pro_team = names.nfl.teams.get(player.pro_team_id)
    return None if pro_team is None else pro_team.bye_week


def _club_game(team: int, names: _LeagueNames, scoring_period: int) -> PlayerWeek:
    week = names.nfl.team_week(team, scoring_period)
    game = week.game
    if game is None:
        kind: Literal["bye", "not_published"] = (
            "bye" if week.kind is TeamWeekKind.BYE else "not_published"
        )
        return PlayerWeek(kind=kind, opponent=None, is_home=None, kickoff=None)
    return PlayerWeek(
        kind="scheduled",
        opponent=_abbrev(names, game.opponent_of(team)),
        is_home=game.home_team_id == team,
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
            ("drop", not player.droppable),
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
        game=_club_game(player.pro_team_id, names, names.current_scoring_period),
        eligible=_eligible(player, names),
        locks=_locks(player),
        projected_points=None if entry.projection is None else entry.projection.points,
        freshness=freshness(player.pro_team_id),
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
        game=_club_game(player.pro_team_id, names, week),
        projected_points=_points(
            player.pregame_projection(season=season, scoring_period=week)
        ),
        freshness=freshness(player.pro_team_id),
        rest_of_season=value,
        rest_of_season_freshness=season_freshness(player.pro_team_id),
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
        freshness=freshness(player.pro_team_id),
        current_period_points=_points(
            player.weekly_result(season=season, scoring_period=current)
        ),
        season_points=_points(player.season_result(season=season)),
        rest_of_season=value,
        rest_of_season_freshness=season_freshness(player.pro_team_id),
        weeks=tuple(
            SeasonWeek(
                scoring_period=period,
                game=_club_game(player.pro_team_id, names, period),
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
class SlotMove:
    player_id: int
    slot: str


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
    drops: tuple[NamedPlayer, ...]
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
        freshness=freshness(entry.pro_team_id),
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


PUBLIC_POLICY = TransportPolicy(
    max_concurrency=6, sustained_requests_per_minute=300.0, burst_requests=60
)
"""ESPN's Site host serves its public pages, and the coming projections read a
season's game summaries from it at once the first time."""


PUBLIC_SOURCE = "espn-public"

PUBLIC_LIFETIME = 200 * 86400.0
"""Seconds a document read without a login is kept: a season, since most of
what is read that way is finished games and earlier seasons, which ESPN has
stopped revising and which take most of a minute to read again."""


def open_public_connection() -> EspnHttpClient:
    """A client for what ESPN serves without a login, sending no credentials,
    on a cache of its own in the installation's shared file."""
    return EspnHttpClient(
        credentials=None,
        policy=PUBLIC_POLICY,
        cache=open_read_cache(
            state_path(), source=PUBLIC_SOURCE, lifetime=PUBLIC_LIFETIME
        ),
    )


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


SEASON_MAX_AGE = 300.0
"""Seconds each week's whole pool, read for the rest of the season's figures,
is reused for. A later week's projections move when ESPN takes in a game, in
batches a few times a day."""


def build_server(
    connect: Callable[[], EspnHttpClient] = open_connection,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    connect_public: Callable[[], EspnHttpClient] = open_public_connection,
) -> MCPServer:
    server = Server(
        name="espn-fantasy",
        version=version("espn-fantasy-mcp"),
        anticipated=(ValueError, EspnTransportError, NotConfigured),
    )
    espn = connect()
    site = cache(connect_public)
    kept = Recent()
    chains: dict[int, Chain] = {}
    # The coming projections as of a read of the history, by season, figured
    # once for every caller until the next read.
    figuring: dict[int, tuple[float, asyncio.Task[Coming | None]]] = {}

    async def figure(season: int, nfl: NflSeasonSchedule, now: float) -> Coming | None:
        try:
            with closing(open_history(readonly=True)) as history:
                return await coming_projections(
                    site(),
                    history,
                    season=season,
                    nfl=nfl,
                    now=now,
                    kept=kept,
                    chain=chains.setdefault(season, Chain()),
                )
        except OSError, UnknownSchema, sqlite3.Error, EspnTransportError:
            return None
        except Exception:
            # The arithmetic runs on whatever ESPN served, and a failure in it
            # costs the freshness and the estimate, not the read beside them.
            _logger.warning("coming projections failed", exc_info=True)
            return None

    async def coming_for(
        installation: Installation,
        names: _LeagueNames,
        *,
        weeks: Iterable[int] | None = None,
    ) -> Coming | None:
        """What ESPN can be expected to publish once it has taken in every game
        over, and nothing where the history or ESPN cannot say. A caller that
        arrives while they are being figured waits for that, and one that stops
        waiting leaves it to finish for the next."""
        if weeks is not None:
            played = played_week(names.nfl, clock())
            if played is None or not any(week > played for week in weeks):
                return None
        try:
            with closing(open_history(readonly=True)) as history:
                read = history.read_between(source=TEMPLATE, season=installation.season)
        except OSError, UnknownSchema, sqlite3.Error:
            return None
        if read is None:
            return None
        held = figuring.get(installation.season)
        if held is not None:
            at, task = held
            if at == read[1] or not task.done():
                return await asyncio.shield(task)
            coming = task.result()
            if coming is not None and taken_in(coming, names.nfl, read[1]):
                return coming
        task = asyncio.create_task(figure(installation.season, names.nfl, read[1]))
        figuring[installation.season] = (read[1], task)
        return await asyncio.shield(task)

    async def freshness_for(
        installation: Installation, names: _LeagueNames, *, weeks: Iterable[int]
    ) -> Callable[[int], FreshnessOf]:
        coming = await coming_for(installation, names, weeks=weeks)
        return freshness_of(projection_status(coming, names.nfl, clock()))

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
        # Reversed so that the current week's read, the first, is the one kept.
        players = {
            player.player_id: player
            for read in reversed(reads)
            for player in read.players
        }
        for read in reads:
            period = read.scoring_period
            projected = projections.setdefault(period, {})
            candidates = []
            for player in read.players:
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
        current = names.current_scoring_period
        # The pool is read with one result each, which cannot say how long a
        # hurt player has been out.
        absent = await read_season_projections(
            espn,
            season=installation.season,
            weeks=[current],
            player_ids=[
                player_id
                for player_id, player in players.items()
                if status_of(player.injury_status) != "ACTIVE"
            ],
        )
        health = health_by_player(
            carrying_results(players.values(), absent),
            projected=projections.get(current, {}),
            schedule=names.nfl,
            season=installation.season,
            period=current,
            now=now,
        )
        league = await read_league(
            espn, season=installation.season, league_id=installation.league_id
        )
        before: dict[int, dict[int, float]] = {}
        for (player_id, period), line in lines_before_pulled(
            players.values(),
            health=health,
            season=installation.season,
            weeks=list(projections),
            rules=scoring(league.scoring_rules),
        ).items():
            if pulled(projections[period].get(player_id), line.points):
                before.setdefault(player_id, {})[period] = line.points

        def value(player_id: int) -> SeasonValue | None:
            his = health.get(player_id)
            if his is None:
                return None
            misses = miss_chances(
                names.nfl,
                players[player_id],
                his,
                list(projections),
                current=current,
                now=now,
            )
            restored = before.get(player_id, {})
            return season_value(
                his.position,
                [
                    week
                    for week in weeks.get(player_id, (his.position, []))[1]
                    if week.scoring_period not in restored
                ],
                lines=lines,
                misses=misses,
                if_plays={
                    week: points for week, points in restored.items() if week in misses
                },
            )

        pool = _SeasonPool(
            projections=projections,
            values={
                player_id: found
                for player_id in weeks.keys() | before.keys()
                if (found := value(player_id)) is not None
            },
            weeks=weeks,
        )
        held_pools[installation.league_id] = (names.current_scoring_period, now, pool)
        return pool

    async def backup_estimates(
        installation: Installation,
        names: _LeagueNames,
        periods: Sequence[int],
        *,
        starters: Mapping[int, Player] | None = None,
        replacements: Mapping[int, int] | None = None,
        in_doubt: bool = False,
        candidates: set[int] | None = None,
        stats: tuple[int, ...] | None | Literal[False] = False,
        include_absences: bool = False,
        absences: Mapping[int, AbsenceRequest] | None = None,
        pulls: Mapping[tuple[int, int], PulledWeek] | None = None,
        direct: bool = True,
    ) -> tuple[
        dict[int, list[OutEstimate]],
        dict[int, dict[int, str]],
        dict[int, dict[int, AbsenceEffects | str]],
    ]:
        """Rebuild each week independently. The same completed game can
        supply the observed work for several different future opponents."""
        season, current = installation.season, names.current_scoring_period
        nfl, now = names.nfl, clock()
        estimates: dict[int, list[OutEstimate]] = {}
        refused: dict[int, dict[int, str]] = {}
        pools: dict[int, dict[int, Player]] = {}

        async def pool(week: int) -> dict[int, Player]:
            if week not in pools:
                read = await read_players(
                    espn,
                    season=season,
                    league_id=installation.league_id,
                    scoring_period=week,
                    limit=None,
                    recent_results=FEWEST_RECENT_RESULTS,
                    results_of=nfl.game_ids(week) if week <= current else (),
                    max_age=0.0 if week == current else SEASON_MAX_AGE,
                )
                pools[week] = {p.player_id: p for p in read.players}
            return pools[week]

        league = await read_league(
            espn, season=season, league_id=installation.league_id
        )
        rules = scoring(league.scoring_rules)
        finished: dict[int, bool] = {}
        previous_clubs: dict[int, dict[int, list[Player]]] = {}

        async def reference(
            team: int, week: int
        ) -> tuple[NflGame | None, dict[int, Played]]:
            before = min(week, current)
            if week > current:
                # A live game already has a box score. Only the final
                # summary makes this week's workload usable.
                fixture = nfl.team_week(team, current).game
                if fixture and (fixture.kickoff is None or fixture.kickoff <= now):
                    gid = fixture.game_id
                    if gid not in finished:
                        summary = await game_summary(site(), gid, (), settled=False)
                        finished[gid] = bool(summary and summary.final)
                    if finished[gid]:
                        before = current + 1
            for then in range(before - 1, 0, -1):
                game = nfl.team_week(team, then).game
                if game is None:
                    continue
                if then not in previous_clubs:
                    previous = await pool(then)
                    previous_clubs[then] = clubs_in(
                        previous.values(), season=season, week=then
                    )
                played = box_score(
                    previous_clubs[then].get(team, []), season=season, game=game
                )
                if played:
                    return game, played
            return None, {}

        effects: dict[int, dict[int, AbsenceEffects | str]] = {}
        scenarios: dict[int, Scenario] = {}
        for week in periods:
            if not direct and (not absences or week not in absences):
                continue
            players = await pool(week)
            if week < current:
                players = {
                    pid: replace(p, pro_team_id=played_for(p, season=season, week=week))
                    for pid, p in players.items()
                }
            elif week == current and starters is not None:
                players = {**players, **starters}
            clubs: dict[int, list[Player]] = {}
            defences = {}
            for p in players.values():
                if p.default_position_id in OFFENCE:
                    clubs.setdefault(p.pro_team_id, []).append(p)
                elif p.default_position_id == 16:
                    defences[p.pro_team_id] = p
            wanted: Iterable[int] = starters if starters is not None else players
            request = absences.get(week) if absences else None
            if request:
                anchor = request.out_ids[0]
                team = players[anchor].pro_team_id if anchor in players else 0
                members = {p.player_id: p for p in clubs.get(team, [])}
                ids = set(request.out_ids)
                if request.beneficiary_id is not None:
                    ids.add(request.beneficiary_id)
                if not team or not ids <= members.keys():
                    effects.setdefault(anchor, {})[week] = (
                        f"Week {week} needs QBs, RBs, WRs, or TEs on one NFL club. Check player ids {sorted(ids)}."
                    )
                    if not direct:
                        continue
                else:
                    game, played = await reference(team, week)
                    scenario = Scenario(
                        season,
                        week,
                        request,
                        members,
                        game,
                        pools[game.scoring_period] if game else {},
                        played,
                        pulls or {},
                    )
                    scenarios[week] = scenario
                    if not direct:
                        single = scenario.single
                        wanted = (single,) if single is not None else ()
            for pid in wanted:
                starter = players.get(pid)
                if starter is None:
                    refused.setdefault(pid, {})[week] = (
                        f"ESPN has no player {pid} in week {week}"
                    )
                    continue
                if in_doubt and starter.injury_status not in IN_DOUBT:
                    continue
                team = starter.pro_team_id
                club = clubs.get(team, [])
                mates = [
                    p
                    for p in club
                    if p.default_position_id == starter.default_position_id
                    and p.player_id != pid
                ]
                if candidates is not None and not any(
                    p.player_id in candidates for p in mates
                ):
                    continue
                reason = withheld(starter, mates, season=season, week=week, nfl=nfl)
                if reason is not None:
                    if starters is not None:
                        refused.setdefault(pid, {})[week] = reason
                    continue
                requested = replacements.get(pid) if replacements else None
                if requested is None:
                    backup = replacement(starter, mates, season=season, week=week)
                else:
                    backup = next((p for p in mates if p.player_id == requested), None)
                if backup is None:
                    refused.setdefault(pid, {})[week] = (
                        f"player {requested} is not another player at his club and position"
                        if requested is not None
                        else f"ESPN projects no other {_position(starter.default_position_id)} on his club in week {week}"
                    )
                    continue
                game, played = await reference(team, week)
                if game is None:
                    refused.setdefault(pid, {})[week] = (
                        f"no completed game before week {week} to estimate from"
                    )
                    continue
                then = game.scoring_period
                history = None
                if starter.default_position_id == 1 and was_projected(
                    pid, pools, season=season, week=then
                ):
                    # A projected start between the reference game and
                    # the requested week may still be in the future.
                    history = await passer_history(
                        espn,
                        player_id=backup.player_id,
                        season=season,
                        week=then + 1,
                        through=then,
                        max_age=SEASON_MAX_AGE,
                    )
                found = backup_estimate(
                    starter,
                    mates,
                    club=club,
                    defences=defences,
                    season=season,
                    week=week,
                    nfl=nfl,
                    past=pools,
                    clubs=previous_clubs[then],
                    played=played,
                    rules=rules,
                    named=lambda player: _named_player(player, names),
                    game=game,
                    backup=backup,
                    requested=requested is not None,
                    history=history,
                    stats=DEFAULT_STATS if request and stats is False else stats,
                )
                if isinstance(found, str):
                    refused.setdefault(pid, {})[week] = found
                else:
                    estimates.setdefault(pid, []).extend(found)
        pairs = (
            [e for entries in estimates.values() for e in entries]
            if direct and include_absences
            else []
        )
        through = max(
            [e.reference_week for e in pairs]
            + [v.reference or 0 for v in scenarios.values()],
            default=0,
        )
        by_id = None
        if include_absences and through:
            history_ids = {
                p.player_id for e in pairs for p in (e.starter, e.replacement)
            }
            for v in scenarios.values():
                history_ids.update(v.club)
            history_read = await read_template_players(
                espn,
                season=season,
                scoring_period=1,
                also_projected=range(2, through + 1),
                recent_results=current,
                player_ids=sorted(history_ids),
                max_age=SEASON_MAX_AGE,
            )
            by_id = {p.player_id: p for p in history_read.players}
        if direct and by_id is not None:
            for pid, entries in estimates.items():
                estimates[pid] = [
                    replace(
                        e,
                        prior_absences=prior_absences(
                            by_id,
                            absent=[e.starter.player_id],
                            beneficiary=e.replacement.player_id,
                            through=e.reference_week,
                            season=season,
                            nfl=nfl,
                            rules=rules,
                            stats=(0, 23, 58) if stats is False else stats,
                        ),
                    )
                    for e in entries
                ]
        for week, scenario in scenarios.items():
            key = scenario.absent[0]
            single = scenario.single
            promotion = (
                next((e for e in estimates.get(single, []) if e.week == week), None)
                if single is not None
                else None
            )
            changes: tuple[WeeklyChange, ...] = ()
            if any(scenario.withdrawal(i) for i in scenario.absent):
                try:
                    with closing(open_history(readonly=True)) as recorder:
                        changes = recorder.weekly_changes(
                            season=season, player_ids=scenario.club, weeks=[week]
                        )
                except OSError, UnknownSchema, sqlite3.Error:
                    pass
            effects.setdefault(key, {})[week] = scenario.effects(
                nfl=nfl,
                rules=rules,
                named=lambda p: _named_player(p, names),
                stats=DEFAULT_STATS if stats is False else stats,
                history=by_id,
                changes=changes,
                promotion=promotion,
                reason=refused.get(single, {}).get(week)
                if single is not None
                else None,
            )
        return estimates if direct else {}, refused if direct else {}, effects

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

        Most defensive categories in `scoring` score only through
        `by_position`, with `points` at zero, so `points` alone gives a defence
        nothing on them. On an `is_reverse` category, settled by league
        ranking, `points` is not per unit.

        `lineup.slots` omits a slot the league does not field. Only `QB` and
        `OP` start a quarterback; `FLEX` takes none. A slot or category shown
        as `slot 22` or `stat 240` is undecoded and unknown.

        `acquisition.acquisition_type` alone says whether the league runs
        waivers: the budget and minimum bid stay filled even where
        `uses_acquisition_budget` is false. `waiver_hours` is a duration, and
        `espn_get_league_overview` reports the next waiver run. A claiming
        team drops to last either way; where `waiver_order_reset` is true, the
        order is also rebuilt from reverse playoff seeding each week.
        `matchup_limit_per_scoring_period` says whether an acquisition cap is
        spent per week or per matchup. `locks_teams_not_eligible_for_place`
        is the place behind the playoff transaction lock, null where none.

        A `trade.review_window_hours` of zero is a setting, not review switched
        off. A null limit is no limit.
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

        The order is `playoff_seed`. Where ESPN has not seeded the league it is
        zero on every team and the order is ESPN's own listing, not a ranking.
        A record of all zeroes is a season not yet started, not an empty read.

        `abbrev` is not unique; `team_id` is the identity. `owners` are names
        as typed, so one can be a placeholder. `record.games_back` is behind
        the league's best record. `waiver_rank` `1` is the front of the waiver
        order. `transactions_locked` is ESPN's own lock on the team's adds,
        drops and trades.

        `weekly_scores` holds each week ESPN has settled, in order: not the
        week in progress, and not a matchup period covering two weeks.

        `head_to_head` is the regular-season record against each opponent met.

        `playoff_outlook` is ESPN's own, null where ESPN sent none. `clinch` is
        `UNKNOWN` while nothing is settled, `ELIMINATED` once out of reach, and
        otherwise what is secured: `PLAYOFFS`, `DIVISION` or `TOP_SEED`, with a
        `_BYE` suffix where a first-round bye comes with it, or `BYE` alone.
        `playoff_chance` runs from 0 to 1, and `likely_record` is the final
        regular-season record ESPN's simulation lands on most often.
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
        matchup_period: Annotated[
            int | None,
            Field(
                ge=1,
                description=(
                    "The period the league is on unless named; pass an earlier"
                    " one for a past matchup. A matchup period is not a week: a"
                    " playoff round can count two, and the week the league is on"
                    " is `current_scoring_period` from"
                    " `espn_get_league_overview`."
                ),
            ),
        ] = None,
    ) -> MatchupReport:
        """Who played whom in one matchup period, and what each side scored.

        `points` is kept current while the period is played, and a period not
        yet started is a real zero. `projected_points` is the points scored
        plus ESPN's pregame projection for what is still to play;
        `pregame_projected_points` is ESPN's projection from before the
        period's first game, never revised. ESPN projects only the period in
        progress, so a null on another says nothing about the team.

        `win_probability` is ESPN's own chance, 0 to 1, for the period in
        progress only. ESPN builds it as though every starter on a side has his
        best week at once, so it sits too close to even:
        `fantasy_calculate_win_chance` is the calculated chance for the same
        matchup, and the two are different figures.

        `away` is null where a team is unpaired: a fantasy bye, nothing to do
        with an NFL bye. `winner` is ESPN's own token, `UNDECIDED` until the
        period is settled. ESPN never decides a bye. `playoff_bracket` is
        null where ESPN names none, as in the regular season.

        A period ESPN has published no matchups for is refused, which is what a
        playoff round looks like before its bracket is determined.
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
        week: Annotated[
            int | None,
            Field(
                ge=1,
                description=(
                    "An NFL week of this league's season, the one the league is"
                    " on unless named. A past week shows each lineup as it stood"
                    " then, and a week to come as it stands now. A matchup period"
                    " covering two weeks is read one week at a time."
                ),
            ),
        ] = None,
        team_id: Annotated[
            int | None,
            Field(
                description=(
                    "Picks the matchup this team plays, by the `team_id` on its"
                    " standings row; yours unless named."
                ),
            ),
        ] = None,
    ) -> BoxScoreReport:
        """One matchup's box score for one week: both lineups slot by slot,
        with each player's projection for the week beside what he scored.

        What reviews a lineup decision after the fact, and follows a matchup
        player by player while it is played. `espn_get_matchups` is every
        matchup's score at once, and `espn_get_roster` the lineup as it
        stands now.

        `away` is null on a fantasy bye. A side's `points` is what its starters
        scored, null before the week starts; its `projected_points` is ESPN's
        pregame projection for them, never revised during play.

        `lineup` runs the starters in slot order, then the bench and injured
        reserve. A starting slot nobody filled has a null `player_id` and
        scored nothing. A row's `projected_points` is null where ESPN projected
        nothing, which counts as zero. A bench player's `points` are what he
        would have added had he started. **A null `points` is unknown, never
        zero**: before his game, in his team's bye week, and in a week he did
        not play.

        `freshness` is this system's judgement, not ESPN's, of whether the
        projection has taken in every game played that it depends on, null on
        an empty seat; `unknown` means that cannot be told.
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
        bye rather than an NFL one. `involves_you` marks your team's fixtures.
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

        A waiver claim is visible only to the team that filed it, so another
        team's claim is absent rather than settled. Trades this account is
        party to do arrive. An empty result is the dependable sign that nothing
        this account can see is outstanding.

        `stage` names the view rather than the transaction and differs for one
        id in the history: match records by `transaction_id`.

        `team_id` is the team that filed it, so an offer made to you reads
        `is_yours` false. In `moves`, a null team is the free-agent pool.

        `bid_amount` is null where the league does not bid, which is not a bid
        of nothing; on a trade it means nothing.

        `claim_order` is where one of your claims stands among yours, `1`
        first, and a new claim goes in last. In a league that bids, read it
        beside `bid_amount`: how ESPN orders claims beside bids is not
        established.

        `processes_at` is when ESPN is due to act: a claim's waiver run, or the
        end of an accepted trade's review, when it executes unless vetoed.
        `expires_at` is when an unanswered offer lapses. Each is null where
        ESPN publishes none.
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
        kinds: Annotated[
            Sequence[ActivityKind] | None,
            Field(
                description=(
                    "Which moves to show: `add_drop` (a free-agent add, a drop,"
                    " or both at once), `waiver_claim`, `trade`, `settings` (a"
                    " change to the league's settings), `lineup` and `draft`."
                    " Left out, the first four."
                ),
            ),
        ] = None,
        team_id: Annotated[
            int | None,
            Field(
                description=(
                    "Keeps the moves this team filed or that took a player to or"
                    " from it, by the `team_id` on its standings row."
                ),
            ),
        ] = None,
        player_id: Annotated[
            int | None,
            Field(
                description=(
                    "Keeps the moves involving this player, which is how to ask"
                    " what happened to him."
                ),
            ),
        ] = None,
        transaction_id: Annotated[
            str | None,
            Field(
                description=(
                    "Finds the one row this id belongs to, whatever its kind: the"
                    " move's own id, or that of a record that settled it, such as"
                    " the run that granted a claim, which is the id an event"
                    " names."
                ),
            ),
        ] = None,
        since_week: Annotated[
            int | None,
            Field(
                ge=1,
                description=(
                    "Reads back to this week rather than stopping once `limit`"
                    " rows match; `limit` then keeps the newest."
                ),
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(
                ge=1,
                le=40,
                description=(
                    "Rows to return. Without `since_week` this reads back one"
                    " week at a time from the week the league is on, until this"
                    " many match or the season's first week is read. Every week"
                    " read is one request to ESPN, so a narrow filter over a long"
                    " season costs more than a broad one."
                ),
            ),
        ] = 15,
    ) -> tuple[ActivityRow, ...]:
        """What the league has done, one row per move, newest first.

        What still waits on an answer or a run is
        `espn_get_pending_transactions`, the dependable view of that. This is
        the reading account's history: another team's waiver claim appears
        only once it has run or been withdrawn. Trades between other teams and
        settings changes come from the league's activity feed.

        `outcome`: adds, drops, lineup changes and picks are `executed` when
        filed. A claim is `pending`, then `granted` or `failed` with ESPN's
        reason in `detail`, or `canceled` by its filer. A trade is `pending`
        while unanswered and `accepted` during review, then `executed`,
        `vetoed`, `declined`, `withdrawn` by its proposer, `lapsed`, or
        `canceled` by ESPN. A `settings` row's `detail` names each setting with
        its old and new value.

        `team_id` is the filer, so an offer made to you is another team's row.
        `bid_amount` means nothing on a trade. Rows are ordered by
        `settled_at`, else `filed_at`. On a row that did not go through,
        `moves` were asked for and never happened. A row whose own record was
        not read is built from what answered it, and its `filed_at` is then
        that answer's.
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
            fielded={
                slot_name(slots, slot): slot
                for slot, count in sorted(league.roster.lineup_slot_counts.items())
                if count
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

    recorded: SqliteHistory | None = None

    async def read_back[W: (LineupWrite, TradeWrite, AcquisitionWrite)](
        written: W,
    ) -> W:
        """Keep the league and its matchups as they stand once a write may have
        landed, so the next turn sees it rather than waiting on the recorder's
        next poll. A changed lineup moves ESPN's projection of its matchup."""
        if written.outcome not in ("accepted", "unacknowledged"):
            return written
        nonlocal recorded
        try:
            # In turn, since each failure counts towards the client's cooldown.
            for source, read in (
                (LEAGUE, read_bound_league),
                (MATCHUPS, read_bound_matchups),
            ):
                started_at = time.time()
                reading = await read(espn, read_installation())
                # Held for the server's life, so each write after the first
                # catches up on what the recorder kept rather than loading it
                # all again.
                recorded = recorded or open_history()
                keep(recorded, source=source, started_at=started_at, reading=reading)
        except Exception:
            # Whatever it is: the write has gone, and an error here would read
            # as one the agent answers by sending it again.
            _logger.warning("league not kept after a write", exc_info=True)
        return written

    @server.tool()
    async def espn_get_roster(
        team_id: Annotated[
            int | None,
            Field(
                description=(
                    "Any team, by the `team_id` on its standings row; yours unless"
                    " named."
                ),
            ),
        ] = None,
    ) -> TeamRoster:
        """One team's roster as it currently stands, bench and all.

        Starters come first, then the bench, then injured reserve. `eligible`
        is where this league could start him, which `position` does not
        settle. `slot 22` is a slot this does not name. A `drop` lock is
        ESPN's undroppable list.

        An absent `injury` is unknown rather than available, and is absent on
        every defence. A null `bye_week` is unknown rather than no bye; compare
        it with `scoring_period`, not a matchup period. `game` is what his team
        does in `scoring_period`: `scheduled`, `bye`, or `not_published`, which
        is unknown rather than a week off. A missing projection settles none of
        them, and a null `kickoff` is a game not yet timed, still a game.

        `projected_points` is ESPN's pregame projection for `scoring_period`,
        never revised during play, and null where ESPN published none, which
        counts as zero. A null `current_period_points` is unknown rather than
        zero. Another week's projection comes from `espn_get_projections`, and
        every other figure from `espn_get_player`.

        `freshness` is this system's judgement, not ESPN's, of whether the
        projection has taken in every game played that it depends on; `unknown`
        means that cannot be told.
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
        positions: Annotated[
            Sequence[str] | None,
            Field(
                min_length=1,
                description=(
                    "Lineup slots as `espn_get_league_settings` names them,"
                    " keeping the players this league could start there, which is"
                    " wider than a listed position: `FLEX` takes everyone the flex"
                    " admits. Each slot is a group of its own, in the order named,"
                    " and `limit` and `offset` apply to each, so a player eligible"
                    " at two appears in both. Left out, one group covers every"
                    " position. The slots named times `limit` cannot pass 60."
                ),
            ),
        ] = None,
        pool: Annotated[
            PlayerPool | None,
            Field(
                description=(
                    "`available` (free agents and players on waivers together),"
                    " `rostered` (held by a team), or `all`. Defaults to"
                    " `available`, except that a `name` or a `team_id` with no"
                    " `pool` looks at everyone."
                ),
            ),
        ] = None,
        team_id: Annotated[
            int | None,
            Field(
                description=(
                    "Keeps one fantasy team's players, by the `team_id` on its"
                    " standings row."
                ),
            ),
        ] = None,
        name: Annotated[
            str | None,
            Field(
                min_length=1,
                description=(
                    "Keeps players whose name contains every word given, ignoring"
                    " case, accents and punctuation: `pineiro` finds Eddy Piñeiro"
                    " and `aj brown` finds A.J. Brown."
                ),
            ),
        ] = None,
        sort: Annotated[
            PlayerSort,
            Field(
                description=(
                    "A position's starter line for a week is the projection of the"
                    " last player there who would start if every team filled its"
                    " starting slots from the whole pool. Orders each group"
                    " highest first: `above_line` by"
                    " `expected_points_above_line`, then `line_gap` among players"
                    " level on it; `line_gap` by that alone; `week` by"
                    " `projected_points`, a missing one counting as zero; `owned`"
                    " by `percent_owned`. A player with no figure for the sort"
                    " comes last and ties go by `player_id`, so the order holds"
                    " between calls: reach the rest of a group with `offset`"
                    " rather than a larger `limit`."
                ),
            ),
        ] = "above_line",
        behind_starter: Annotated[
            bool,
            Field(
                description="Only likely replacements if each club's top projection at the position sits in the requested week, even behind healthy starters. Gives if_starter_out as in espn_get_projections, including any alternative back."
            ),
        ] = False,
        behind_starter_in_doubt: Annotated[
            bool,
            Field(
                description="Like behind_starter, restricted to starters ESPN currently lists as questionable, doubtful, or out."
            ),
        ] = False,
        week: Annotated[
            int | None,
            Field(
                ge=1,
                description=(
                    "The week of this league's season each row's `game` and"
                    " `projected_points` describe, the one the league is on unless"
                    " named. It never changes who is in the pool."
                ),
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(ge=1, le=50, description="Players in each group."),
        ] = 10,
        offset: Annotated[
            int,
            Field(ge=0, description="Players to skip in each group."),
        ] = 0,
    ) -> PlayerList:
        """The league's players list, filtered and sorted.

        Who is the best available at a position, who is on waivers, and which
        id a name belongs to. `espn_get_player` is one player's card, and
        `espn_get_projections` other weeks.

        A `status` of `free agent` is added outright and `waivers` claimed, at
        the run `waiver_clears_at` names.

        `rest_of_season` reads each week to the league's last against his
        position's starter line. `games` leaves out a bye, a game already
        kicked off, and a week projected under a tenth of his typical one.
        `line_gap` is his average gap to the line per game.
        `points_above_line` sums what each week projects above the line, a week
        below adding nothing. `expected_points_above_line` counts each for the
        chance he plays, a hurt player's pulled weeks included.

        An absent `injury` and a `game` of `not_published` are unknown.
        `percent_owned` is the market's view, not a forecast, and
        `age_seconds` above zero a figure ESPN has not confirmed now.

        `freshness` is this system's judgement, not ESPN's, of whether
        `projected_points` has taken in every game played that it depends on;
        `unknown` means that cannot be told.
        `rest_of_season_freshness` is the same for the weeks after it.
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
        # Unbounded, because ESPN sorts a bounded read by ownership alone and
        # publishes no count of what a filter matched.
        read = await read_players(
            espn,
            season=season,
            league_id=installation.league_id,
            scoring_period=wanted,
            results_of=names.nfl.game_ids(wanted)
            if wanted < names.current_scoring_period
            else (),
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
        if behind_starter_in_doubt or behind_starter:
            estimates, _, _ = await backup_estimates(
                installation,
                names,
                [wanted],
                in_doubt=behind_starter_in_doubt,
                candidates={p.player_id for p in found},
            )
            promotions = {
                estimate.replacement.player_id: estimate
                for found in estimates.values()
                for estimate in found
            }
            found = [
                replace(
                    player, pro_team_id=played_for(player, season=season, week=wanted)
                )
                if wanted < names.current_scoring_period
                else player
                for player in found
                if player.player_id in promotions
            ]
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
                            season_freshness=over_weeks(
                                fresh, ahead.projections.keys()
                            ),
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
    async def espn_get_player(
        player_id: Annotated[
            int,
            Field(
                description=(
                    "From `espn_find_players`, a roster, or any other result"
                    " naming him; a defence's is negative. An id ESPN does not"
                    " know is refused."
                ),
            ),
        ],
    ) -> PlayerCard:
        """One player's card: what ESPN publishes about him this season, under
        this league's scoring.

        For when one player's detail matters. `status`, `waiver_clears_at`,
        `percent_owned`, `injury`, `rest_of_season`, `age_seconds`,
        `rest_of_season_freshness` and `freshness` read as `espn_find_players`
        describes them.

        `eligible` is where this league could start him, which `position` does
        not settle. `locks` names what has already closed for him, and a `drop`
        lock is ESPN's short undroppable list. A null `bye_week` is unknown
        rather than no bye.

        `projected_points` is ESPN's pregame projection for
        `current_scoring_period` alone, never revised during play, and null
        where ESPN publishes none, which counts as zero; the league's other
        weeks are in `espn_get_projections`. `current_period_points` is null
        before his game, and `season_points` includes a game already played
        this week.

        `weeks` runs over the league's season, each with his NFL team's `game`
        and the `points` he scored. **A null `points` is unknown, never zero**:
        a week not yet played, a bye, or a week ESPN holds no figure for. ESPN
        sends zero where it holds no data, and this reports that as null, so a
        zero here is a real one.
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
            season_freshness=over_weeks(fresh, ahead.projections.keys()),
            value=ahead.value(player.player_id),
        )

    @server.tool()
    async def espn_get_player_stats(
        player_ids: Annotated[Sequence[int], Field(min_length=1)],
        weeks: Annotated[
            Sequence[Annotated[int, Field(ge=1, le=LAST_PROJECTED_WEEK)]],
            Field(min_length=1),
        ],
        stats: Annotated[
            StatSelection,
            Field(
                description=(
                    '"all" includes scoring categories and bonuses. Or list names such as'
                    " carries, targets, receptions, rushing yards, receiving yards, passing"
                    " touchdowns, rushing touchdowns, and receiving touchdowns. Count"
                    " catches once with receptions even if stat 41 also appears."
                )
            ),
        ] = "all",
        include_team: bool = False,
    ) -> StatReport:
        """Weekly player stats this season. `actual` gives the result so far.
        `predicted` estimates ESPN's line after postgame updates still due at
        the `prediction_as_of` poll. `projected`, ESPN's latest published line,
        may already include those updates. A null line is unavailable. A
        missing category on a published line is zero.

        When ESPN has caught up, use `projected`. We give no prediction
        while the player's club plays or when the update cannot be placed.
        A `live_opponent` names a future opponent whose game is excluded
        until it finishes. Mention that omission. For league points and
        `freshness` see `espn_get_projections`. For published revisions use
        `espn_get_projection_history` with stats.

        `ended_at` gives the final whistle when known. `club` is the team he
        played for when ESPN supplies it, otherwise his current team.
        `include_team` adds the club's actual carries and targets across QBs,
        RBs, WRs, and TEs for workload shares.
        """
        installation = read_installation()
        season = installation.season
        categories = selected(stats)
        ids = list(dict.fromkeys(player_ids))
        periods = sorted(set(weeks))
        names = await league_names(installation, holders=False)
        current = names.current_scoring_period
        read, coming = await asyncio.gather(
            read_template_players(
                espn,
                season=season,
                scoring_period=periods[0],
                also_projected=periods[1:],
                player_ids=None if include_team else ids,
                recent_results=FEWEST_RECENT_RESULTS if include_team else current,
                # Revalidate the live line alongside the game's final whistle.
                max_age=0.0,
                results_of=[
                    game
                    for week in periods
                    if week <= current
                    for game in names.nfl.game_ids(week)
                ]
                if include_team
                else (),
            ),
            coming_for(installation, names, weeks=periods),
        )
        players = {player.player_id: player for player in read.players}
        unknown = [str(pid) for pid in ids if pid not in players]
        if unknown:
            raise ValueError(f"ESPN knows no player {', '.join(unknown)}")

        now = clock()
        status = projection_status(coming, names.nfl, now)
        games = {}
        for pid in ids:
            for week in periods:
                team = played_for(players[pid], season=season, week=week)
                game = names.nfl.team_week(team, week).game
                if game and (game.kickoff is None or game.kickoff <= now):
                    games[game.game_id] = week
        summaries = dict(
            zip(
                games,
                await asyncio.gather(
                    *(
                        game_summary(site(), gid, (), settled=week < current)
                        for gid, week in games.items()
                    )
                ),
                strict=True,
            )
        )
        clubs = (
            {w: clubs_in(read.players, season=season, week=w) for w in periods}
            if include_team
            else {}
        )

        def line(stats: StatLine | None) -> Mapping[str, float] | None:
            return (
                figures(stats.components, categories)
                if stats and stats.components
                else None
            )

        def row(player: Player, week: int) -> WeekStats:
            team = played_for(player, season=season, week=week)
            game = names.nfl.team_week(team, week).game
            fixture = _club_game(team, names, week)
            summary = summaries.get(game.game_id) if game else None
            actual = player.weekly_result(season=season, scoring_period=week)
            projected = player.pregame_projection(season=season, scoring_period=week)
            update = status(week, team)
            published = None if fixture.kind == "bye" else line(projected)
            predicted = None
            opponent = None
            if published is not None:
                if update.source == "predicted" and coming is not None:
                    stats = coming.lines.get((player.player_id, week))
                    if stats:
                        predicted = figures(stats, categories)
                if update.live_opponent is not None and (
                    update.source == "espn" or predicted is not None
                ):
                    opponent = _abbrev(names, update.live_opponent)
            totals = None
            if include_team and game:
                lines = box_score(clubs[week].get(team, ()), season=season, game=game)
                if lines:
                    totals = {
                        "carries": sum(item.carries for item in lines.values()),
                        "targets": sum(item.targets for item in lines.values()),
                    }
            return WeekStats(
                club=_abbrev(names, team),
                game=fixture,
                state=(
                    "bye"
                    if fixture.kind == "bye"
                    else "final"
                    if summary and summary.final
                    else "live"
                    if summary and summary.in_play
                    else "upcoming"
                    if fixture.kickoff and fixture.kickoff > now
                    else "unknown"
                ),
                ended_at=_polled(summary.ended_at)
                if summary and summary.ended_at
                else None,
                projected=published,
                predicted=predicted,
                live_opponent=opponent,
                actual=line(actual),
                club_actual=totals,
                freshness=update.freshness,
            )

        result = StatReport(
            age_seconds=read.age_seconds,
            prediction_as_of=_polled(coming.as_of)
            if coming is not None and coming.as_of is not None
            else None,
            players=tuple(
                PlayerStats(
                    **vars(_named_player(players[pid], names)),
                    weeks={week: row(players[pid], week) for week in periods},
                )
                for pid in ids
            ),
        )
        _check_size(result)
        return result

    @server.tool()
    async def espn_get_projections(
        player_ids: Annotated[Sequence[int], Field(min_length=1, max_length=50)],
        weeks: Annotated[
            Sequence[Annotated[int, Field(ge=1)]],
            Field(
                min_length=1,
                description=(
                    "Weeks of this league's season; they come back in week order."
                    " The weeks after the current one come with the"
                    " rest-of-season figures at no further cost, so name every one"
                    " the question needs. Each week before the current one costs a"
                    " read of ESPN, however many players it covers."
                ),
            ),
        ],
        estimate_if_out: Annotated[
            bool,
            Field(
                description=(
                    "For each requested week, if_out estimates what ESPN would project for the replacement if the club's top-projected QB, RB, WR, or TE sat. "
                    "Each week stands alone, even after kickoff. Uses ESPN's published lines for that week and the last completed game before it (reference_week), skipping unplayed weeks. "
                    "Past weeks use stored pregame lines with today's player metadata. "
                    "Rebuilt uses historical promotion rates, already promoted carries forward an absence in the reference game. "
                    "The next projection is the default. On a thin RB share, doubt may name a second option by last game. "
                    "Low to high covered 80% in PPR when the named player was promoted for the next game. Rougher for other scoring, nominated players, and further weeks. "
                    "if_out_withheld gives reasons by week, including where ESPN already prices the absence."
                )
            ),
        ] = False,
        replacement_ids: Annotated[
            dict[int, int] | None,
            Field(
                description="Map starter ID to assumed replacement ID at the same NFL club and position, even if unprojected. Implies estimate_if_out. Others use the default."
            ),
        ] = None,
        promotion_stats: Annotated[
            StatSelection | None,
            Field(
                description=(
                    'Imply estimate_if_out unless used with absences. Ask for "all" or categories like carries, targets, receptions, rushing yards, and rushing touchdowns. '
                    "line gives the rebuilt stats and points before applying the ordinary projection as a floor. Shares are fractions of team targets and carries, including QB carries, unavailable for QBs. "
                    "A QB already promoted has a points adjustment only. change is the increase over ordinary, counting an unprojected player as zero."
                )
            ),
        ] = None,
        include_absences: Annotated[
            bool,
            Field(
                description=(
                    "Imply estimate_if_out unless used with absences. Add prior_absences through each reference game this season. The replacement played and was projected while the starter had neither stats nor a positive projection on the same club. "
                    "Shows his ESPN projection in league points, projected stats, and actual stats. Defaults to attempts, carries, and targets or uses promotion_stats. Comparisons only, no adjustment to the estimate."
                )
            ),
        ] = False,
        absences: Annotated[
            dict[int, AbsenceRequest] | None,
            Field(
                description=(
                    'Map week to one NFL offense scenario, e.g. {"16":{"out_ids":[123,456],"beneficiary_id":789}}. '
                    "Any QB, RB, WR, or TE can sit, including healthy players and backups. Include each week in weeks. "
                    "The first absent player's row gets absence_effects. Omit beneficiary_id for the offense, or focus on one teammate even if unprojected. "
                    "This does not nominate him as the replacement. Use replacement_ids to assume that role. "
                    "Shows ordinary and conditional league points and stats, signed change, PPR ranks, and the last game's work. "
                    "Use promotion_stats to select stats, include_absences for previous games all named players sat. "
                    "Conditional estimates are individual. Do not sum them. New players can enter and team totals can move. "
                    "Unresolved means unknown. Already priced keeps ESPN's line. observed_change compares the last line recorded "
                    "more than 15 minutes before the latest recorded withdrawal with the published line, including unrelated updates."
                )
            ),
        ] = None,
    ) -> tuple[PlayerProjections, ...]:
        """Weekly projections in league scoring. Unknown players and weeks
        outside the season are refused.

        `projections` gives ESPN's pregame points by week, `bye` for a bye,
        or null (counts as zero) if unprojected. `if_plays` gives the figure
        before ESPN withdrew or cut it to a token and when that happened.

        `freshness` judges each week: `fresh` if ESPN has incorporated all
        relevant games, `stale` while an update is due, `unknown` if unclear.
        `estimated` gives ESPN's figure after games finished by the latest
        poll: published if updated, otherwise our prediction when available.

        While his team plays, later weeks get no estimate. Once it finishes,
        `live_opponents` names opponents still playing by week, including
        weeks in the average. Mention which games are excluded.

        `estimated_per_game` applies the rest-of-season average to estimates. See
        `espn_find_players` for `rest_of_season` and `rest_of_season_freshness`.
        `if_out` estimates direct replacements. For the wider offense and
        joint scenarios use `absences`.
        """
        installation = read_installation()
        season = installation.season
        names = await league_names(installation, holders=False)
        _refuse_outside_season(names, weeks)
        ids = list(dict.fromkeys(player_ids))
        periods = sorted(set(weeks))
        if absences:
            if not absences.keys() <= set(periods):
                raise ValueError("Include each absence scenario's week in weeks.")
            ids = list(
                dict.fromkeys(
                    [*ids, *(pid for v in absences.values() for pid in v.out_ids)]
                )
            )
        # The pool holds the current week too, but that week is read afresh for
        # these players whatever the pool's age: a lineup is set on it, and its
        # read is what shows whether ESPN knows them.
        current = names.current_scoring_period
        pooled = {period for period in periods if period > current}
        (ahead, coming), reads = await asyncio.gather(
            asyncio.gather(
                season_pool(installation, names), coming_for(installation, names)
            ),
            asyncio.gather(
                *(
                    read_players(
                        espn,
                        season=season,
                        league_id=installation.league_id,
                        scoring_period=period,
                        results_of=names.nfl.game_ids(period)
                        if period < current
                        else (),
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
            team = player.pro_team_id
            if period < current and (past := by_week[period].get(player.player_id)):
                team = played_for(past, season=season, week=period)
            if _club_game(team, names, period).kind == "bye":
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

        now = clock()
        status = projection_status(coming, names.nfl, now)
        fresh = freshness_of(status)
        league = await read_league(
            espn, season=season, league_id=installation.league_id
        )
        rules = scoring(league.scoring_rules)
        positions = {
            player_id: known[player_id].default_position_id for player_id in ids
        }
        predicted = (
            {}
            if coming is None
            else {
                key: league_points(stats, rules, positions[key[0]])
                for key, stats in coming.lines.items()
                if key[0] in positions
            }
        )
        found: dict[tuple[int, int], PulledWeek] = {}
        try:
            with closing(open_history(readonly=True)) as history:
                found = pulled_weeks(
                    history,
                    season=season,
                    positions=positions,
                    weeks=[
                        period
                        for period in periods
                        if period >= current or (absences and period in absences)
                    ],
                    rules=rules,
                )
        except OSError, UnknownSchema, sqlite3.Error:
            pass

        def if_plays(player: Player) -> dict[int, IfPlays]:
            shown: dict[int, IfPlays] = {}
            for period in periods:
                week = found.get((player.player_id, period))
                figure = projected(player, period)
                if week is not None and figure != "bye" and pulled(figure, week.points):
                    shown[period] = IfPlays(
                        points=week.points, pulled_at=_polled(week.pulled_at)
                    )
            return shown

        def expected(player: Player, week: int, figure: float) -> float | None:
            source = status(week, player.pro_team_id).source
            if source == "espn":
                return figure
            if source == "predicted":
                return predicted.get((player.player_id, week))
            return None

        out_estimates: dict[int, list[OutEstimate]] = {}
        out_withheld: dict[int, dict[int, str]] = {}
        if replacement_ids and not replacement_ids.keys() <= set(ids):
            raise ValueError("each starter in replacement_ids must be in player_ids")
        effects: dict[int, dict[int, AbsenceEffects | str]] = {}
        direct = (
            estimate_if_out
            or bool(replacement_ids)
            or (not absences and (promotion_stats is not None or include_absences))
        )
        if direct or absences:
            out_estimates, out_withheld, effects = await backup_estimates(
                installation,
                names,
                periods,
                starters={pid: known[pid] for pid in ids},
                replacements=replacement_ids,
                stats=selected(promotion_stats)
                if promotion_stats is not None
                else False,
                include_absences=include_absences,
                absences=absences,
                pulls=found,
                direct=direct,
            )

        def estimated(player: Player) -> dict[int, float]:
            found: dict[int, float] = {}
            for period in periods:
                figure = projected(player, period)
                if isinstance(figure, float):
                    guess = expected(player, period, figure)
                    if guess is not None:
                        found[period] = guess
            return found

        def estimated_per_game(player: Player) -> float | None:
            held = ahead.weeks.get(player.player_id)
            if held is None:
                return None
            position, weeks_ahead = held
            planned = []
            for week in weeks_ahead:
                guess = expected(player, week.scoring_period, week.points)
                if guess is None:
                    return None
                planned.append(
                    ProjectedWeek(scoring_period=week.scoring_period, points=guess)
                )
            return season_value(position, planned, lines={}, misses={}).per_game

        def row(player: Player) -> PlayerProjections:
            estimates = estimated(player)
            average = estimated_per_game(player)
            covered = set(estimates)
            if average is not None:
                covered.update(
                    w.scoring_period for w in ahead.weeks[player.player_id][1]
                )
            return PlayerProjections(
                **vars(_named_player(player, names)),
                rest_of_season=ahead.value(player.player_id),
                rest_of_season_freshness=over_weeks(fresh, ahead.projections.keys())(
                    player.pro_team_id
                ),
                projections={period: projected(player, period) for period in periods},
                freshness={
                    period: fresh(period)(player.pro_team_id) for period in periods
                },
                estimated=estimates,
                live_opponents={
                    week: _abbrev(names, opponent)
                    for week in covered
                    if (opponent := status(week, player.pro_team_id).live_opponent)
                    is not None
                },
                estimated_per_game=average,
                if_plays=if_plays(player),
                if_out=tuple(out_estimates.get(player.player_id, ())),
                if_out_withheld=out_withheld.get(player.player_id),
                absence_effects=effects.get(player.player_id),
            )

        result = tuple(row(known[player_id]) for player_id in ids)
        if promotion_stats is not None or include_absences or absences:
            _check_size(result)
        return result

    @server.tool()
    async def espn_get_projection_history(
        player_ids: Annotated[Sequence[int], Field(min_length=1, max_length=10)],
        weeks: Annotated[
            Sequence[Annotated[int, Field(ge=1, le=LAST_PROJECTED_WEEK)]] | None,
            Field(
                min_length=1,
                description=(
                    "Narrows the weekly histories to the weeks named, each present"
                    " even where nothing was recorded; left out, every week"
                    " recorded comes back. The season, rest-of-season and status"
                    " histories come back whatever it names. Each week's history"
                    " moves about two days in five, so a busy player's histories"
                    " run to several hundred changes by December and a call"
                    " leaving this out fits only one or two such players: name the"
                    " weeks the question is about. A call returning more than"
                    " 1,000 point changes or too many stats to fit is refused."
                ),
            ),
        ] = None,
        stats: Annotated[
            StatSelection | None,
            Field(
                description=(
                    "By default each weekly value is league points. For the stats behind"
                    " them, pass all or a list of names as in espn_get_player_stats"
                    " (carries, targets, receptions, rushing yards, etc.). Each weekly"
                    " value then holds points and stats, including changes that left"
                    " points unchanged. Omitted categories on a published line are zero."
                    " Narrow the observation window for detailed results."
                )
            ),
        ] = None,
        since: AwareDatetime | None = None,
        until: AwareDatetime | None = None,
    ) -> ProjectionHistory:
        """How and when ESPN changed players' projections, underlying stats,
        and injury designations this season, as recorded here.

        `since` and `until` are inclusive observation times (ISO with zone),
        independent of the projected weeks. Each series includes the last
        value before `since` for comparison. Times are the first five-minute
        poll to see each change, oldest first. `gaps` are stretches without
        a poll. A change first seen at a gap's end could have happened
        anywhere in it. The first entry may have stood before it was seen.

        `weeks` maps weeks to projection histories. Null means no projection
        (counts as zero) or no injury designation in `statuses`. `season`
        totals the weeks still to come. `rest_of_season` is ESPN's own figure,
        often unchanged for weeks, unlike the one `espn_get_projections` computes.

        Unknown or unrecorded players come back empty. `recorded_since` and
        `last_polled` bound this season's successful polls, both null before
        the first. Entries can predate `recorded_since`.
        """
        if since is not None and until is not None and since > until:
            raise ValueError("since must be at or before until")
        window = Window(since, until)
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
            _player_history(player_id, changes, details, weeks, rules, stats, window)
            for player_id in ids
        )
        if stats is None:
            unnarrowed = sum(
                len(player.season) + len(player.rest_of_season) + len(player.statuses)
                for player in players
            )
            held = unnarrowed + sum(
                sum(map(len, player.weeks.values())) for player in players
            )
            if held > MAX_HISTORY_CHANGES:
                fewer_weeks = (weeks is None or len(set(weeks)) > 1) and (
                    unnarrowed <= MAX_HISTORY_CHANGES
                )
                raise ValueError(
                    f"these players' history holds {held} changes, more than the "
                    f"{MAX_HISTORY_CHANGES} one call returns; name fewer players"
                    + (
                        ", or only the weeks the question is about"
                        if fewer_weeks
                        else ""
                    )
                )
        # A gap can hide the entire requested window, even if the next
        # observation of a change falls outside it.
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
        result = ProjectionHistory(
            recorded_since=None if polled is None else _polled(polled[0]),
            last_polled=None if polled is None else _polled(polled[1]),
            gaps=tuple(
                RecordingGap(_polled(start), _polled(end))
                for start, end in gaps
                if _polled(end) in entered
                or (
                    (since is not None or until is not None)
                    and (since is None or _polled(end) > since)
                    and (until is None or _polled(start) < until)
                )
            ),
            players=players,
        )

        if stats is not None or since is not None or until is not None:
            _check_size(result)
        return result

    @server.tool()
    async def espn_get_simulation_history(
        team_ids: Annotated[
            Sequence[int] | None,
            Field(
                min_length=1,
                max_length=4,
                description="The teams to read, by `team_id`; yours where omitted.",
            ),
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

        Each history maps when ESPN made a run to the figure from then on, from
        0 to 1 to the whole percent, kept only where it moved. `draft_day` is
        ESPN's run at the draft. The recorder reads every three hours while the
        installation runs, so a run ESPN replaced in between is missing.
        `recorded_since` is its first read this season and `last_read` its
        latest, both null before one. A team it never saw comes back empty. A
        call returning more than 1,000 changes is refused, saying how many it
        holds.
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
        `board` on `accepted` is what ESPN stored. On `refused`, `reason` is
        the only thing that names the condition: one status covers both a
        draft still to come and a draft already over. Read the board back
        after `unacknowledged`.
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
    async def espn_move_players(
        moves: Annotated[
            Sequence[SlotMove],
            Field(
                description=(
                    "Each player to move, once, and the slot he goes to, named as"
                    " `espn_get_roster` names slots, `Bench` and `IR` among them."
                ),
            ),
        ],
    ) -> LineupResult:
        """Move players on your roster between slots: the starting seats, the
        bench, and injured reserve.

        Each player named goes to his slot from wherever he stands now, and
        everyone else stays where he is.

        The moves go as one transaction, which ESPN judges whole, each move
        against the roster the others leave. So a change refused in halves
        goes in one call: an eligible player into a full IR slot beside its
        occupant coming out, or a starter into IR beside whoever takes his
        seat. ESPN refuses what it does not allow, such as a player not
        eligible for IR or one already locked, and `detail` carries its words.

        The `moves` that come back are what the change does, each player named
        beside his `player_id`, and a dry run reports them having sent nothing.
        After `unacknowledged`, read the roster back. `not_submitted` with
        `reason` `already_set` means everyone named already stands where asked.
        """
        installation = read_installation()
        credentials = read_credentials()
        names = await league_names(installation, holders=False)
        unknown = sorted({move.slot for move in moves} - names.fielded.keys())
        if unknown:
            raise ValueError(
                f"this league fields no {', '.join(unknown)}; "
                f"its slots are {', '.join(names.fielded)}"
            )
        destinations: dict[int, int] = {}
        for move in moves:
            if move.player_id in destinations:
                raise ValueError(f"player {move.player_id} is moved twice")
            destinations[move.player_id] = names.fielded[move.slot]
        write = await read_back(
            await submit_slot_moves(
                espn,
                season=installation.season,
                league_id=installation.league_id,
                team_id=installation.team_id,
                scoring_period=names.current_scoring_period,
                member_id=credentials.swid,
                destinations=destinations,
                mode=configured_write_mode(),
            )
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
                if item.action != DROPPED
            ),
            drops=tuple(
                _named(players, item.player_id)
                for item in write.offer
                if item.action == DROPPED
            ),
            transaction_id=write.transaction_id,
            reason=write.reason,
            detail=write.detail,
        )

    async def trade_answer(
        action: TradeAnswer, transaction_id: str, drops: Sequence[int] = ()
    ) -> TradeResult:
        installation = read_installation()
        return await trade_result(
            installation,
            await read_back(
                await submit_trade_answer(
                    espn,
                    action=action,
                    season=installation.season,
                    league_id=installation.league_id,
                    team_id=installation.team_id,
                    member_id=read_credentials().swid,
                    transaction_id=transaction_id,
                    mode=configured_write_mode(),
                    drops=drops,
                )
            ),
        )

    @server.tool()
    async def espn_propose_trade(
        to_team_id: Annotated[
            int,
            Field(
                description="The counterparty, by the `team_id` on its standings row."
            ),
        ],
        you_send: Annotated[
            Sequence[int],
            Field(
                description=(
                    "Ids of the players you give up. Either side may be empty,"
                    " which is a gift; both empty is refused."
                ),
            ),
        ] = (),
        you_receive: Annotated[
            Sequence[int], Field(description="Ids of the players you get.")
        ] = (),
        you_drop: Annotated[
            Sequence[int],
            Field(
                description=(
                    "Ids of your own players let go as part of the trade. A drop"
                    " leaves your roster only when the trade executes, at the end"
                    " of its review or when the league manager pushes it through;"
                    " a trade withdrawn, declined, vetoed, or expired leaves him"
                    " with you. ESPN counts it toward the position limits of the"
                    " roster the trade would leave you, so a drop at a position the"
                    " trade would put over its limit lets the offer through. Until"
                    " the offer is accepted he is still yours to move, and"
                    " dropping him on his own withdraws the offer."
                ),
            ),
        ] = (),
        expires_at: Annotated[
            AwareDatetime | None,
            Field(
                description=(
                    "When the offer lapses if nobody has answered it, ISO with"
                    " zone; 48 hours after it is made where none is given. ESPN's"
                    " own trade screen offers one to seven days, but ESPN takes any"
                    " later time and cuts one past the trade deadline to the"
                    " deadline. One already past is refused."
                ),
            ),
        ] = None,
    ) -> TradeResult:
        """Offer a trade to another team.

        Every player is checked against the roster holding him when this runs,
        and one neither side holds is refused, so a stale reading cannot offer
        a player somebody already traded away.

        ESPN's refusal is the only legality check on this path: a locked
        player, a passed deadline, a position limit, and a package this league
        does not permit are all ESPN's to refuse.

        The offer stands until the other team answers it or ESPN expires it, at
        `expires_at` or the trade deadline, whichever comes first; a deadline
        moved later does not extend it. Once filed it is in
        `espn_get_pending_transactions`, with the `expires_at` ESPN stamped.

        `offer` is what the trade moves and `drops` who it lets go, each player
        named beside his `player_id`. A dry run reports both having sent
        nothing; on `refused` they are the package ESPN turned down. Where
        `accepted` carries no `transaction_id`, read the offer's id from the
        pending transactions. After `unacknowledged`, read the pending
        transactions back: a second send is a second offer.
        """
        installation = read_installation()
        return await trade_result(
            installation,
            await read_back(
                await submit_trade_proposal(
                    espn,
                    season=installation.season,
                    league_id=installation.league_id,
                    team_id=installation.team_id,
                    counterparty_team_id=to_team_id,
                    member_id=read_credentials().swid,
                    sends=you_send,
                    receives=you_receive,
                    drops=you_drop,
                    expires_at=expires_at,
                    mode=configured_write_mode(),
                )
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
        is what says the withdrawal landed; read them back after
        `unacknowledged`. An offer already answered or expired is refused. A
        dry run has nothing to preview and reports only that it sent nothing.
        """
        return await trade_answer("cancel", transaction_id)

    @server.tool()
    async def espn_accept_trade(
        transaction_id: OfferId,
        you_drop: Annotated[
            Sequence[int],
            Field(
                description=(
                    "Ids of your own players let go as part of the trade. A drop"
                    " leaves your roster only when the trade executes, and a veto"
                    " leaves him with you. ESPN counts it toward the position"
                    " limits of the roster the trade would leave you, so an"
                    " acceptance that would put a position over its limit goes"
                    " through with a drop there. From acceptance he is trade"
                    " locked, free to move within your lineup but not to be"
                    " dropped apart from the trade. A drop the other team put on"
                    " its offer is not shown to you."
                ),
            ),
        ] = (),
    ) -> TradeResult:
        """Accept an offer another team made to this one.

        **Accepting is not executing.** The trade then waits out this league's
        review window, which `espn_get_league_settings` reports, and the
        rosters do not move until it ends. In season, a window that would end
        after any of the trade's players kicks off runs instead to the end of
        the scoring period, so those players play the week for the teams they
        are on. `processes_at` in `espn_get_pending_transactions` is when it is
        due, and a league that reviews for no hours executes at once. During
        review every team can see the trade, and where the league requires
        veto votes it can still be stopped.

        An offer already withdrawn or expired is refused. After
        `unacknowledged`, read the pending transactions back: an acceptance
        that landed leaves the trade there for the whole review, at a stage of
        its own rather than as an offer awaiting an answer. `drops` is who the
        acceptance lets go, and a dry run reports them having sent nothing.
        """
        return await trade_answer("accept", transaction_id, you_drop)

    @server.tool()
    async def espn_reject_trade(
        transaction_id: OfferId,
    ) -> TradeResult:
        """Decline an offer another team made to this one.

        The decline carries no message to the counterparty. It is final for
        that offer, and there is no counter here: a different package is a
        fresh `espn_propose_trade`.

        Declining files a record pointing back at the offer rather than
        removing it, so the offer leaving `espn_get_pending_transactions` is
        what says the decline landed; read them back after `unacknowledged`.
        An offer already withdrawn or expired is refused. A dry run has nothing
        to preview and reports only that it sent nothing.
        """
        return await trade_answer("reject", transaction_id)

    async def acquisition(
        submit: Callable[..., Awaitable[AcquisitionWrite]], **move: int | None
    ) -> AcquisitionResult:
        installation = read_installation()
        write = await read_back(
            await submit(
                espn,
                season=installation.season,
                league_id=installation.league_id,
                team_id=installation.team_id,
                member_id=read_credentials().swid,
                mode=configured_write_mode(),
                **move,
            )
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
    async def espn_add_free_agent(
        player_id: Annotated[
            int,
            Field(
                description=(
                    "A player whose `status` is `free agent`, as"
                    " `espn_find_players` reports him; one on waivers is claimed"
                    " instead."
                ),
            ),
        ],
    ) -> AcquisitionResult:
        """Add a free agent to your roster outright, into a place already free.

        He lands on your bench. This drops nobody, so it needs a free place on
        the roster: `fantasy_validate_transaction` says whether there is one,
        and `espn_add_drop` makes room and fills it as one transaction.

        It executes at once rather than waiting on a waiver run. Nothing here
        checks the add is legal or wise: ESPN's refusal is the only legality
        check on this path.

        `added` is the player the add names, and a dry run reports him having
        sent nothing. After `unacknowledged`, read the player back with
        `espn_get_player`: his `status` moves at once, while a roster read has
        gone on listing a dropped player after the drop landed.
        """
        return await acquisition(submit_roster_move, add=player_id, drop=None)

    @server.tool()
    async def espn_drop_player(
        player_id: RosteredPlayer,
    ) -> AcquisitionResult:
        """Release a player from your roster, adding nobody in his place.

        A dropped player goes to waivers for this league's waiver period, and
        any team can claim him there; getting him back is then a claim like
        anyone else's. A player picked up less than 24 hours earlier, as a free
        agent or by a waiver claim, and any player in a league with no waivers,
        goes straight to free agency instead, where any team, yours included,
        can add him at once.

        `dropped` is the player the drop names, and a dry run reports him
        having sent nothing. After `unacknowledged`, read the player back with
        `espn_get_player`: his `status` moves at once, while a roster read has
        gone on listing a dropped player after the drop landed.
        """
        return await acquisition(submit_roster_move, add=None, drop=player_id)

    @server.tool()
    async def espn_add_drop(
        add_player_id: Annotated[
            int,
            Field(
                description=(
                    "A free agent, as `espn_find_players` reports him; he lands on"
                    " your bench. A player on waivers is claimed instead, with"
                    " `espn_submit_waiver_claim` or `espn_submit_faab_claim`."
                ),
            ),
        ],
        drop_player_id: RosteredPlayer,
    ) -> AcquisitionResult:
        """Add a free agent and release a player from your roster as one move.

        Both happen or neither does, so the roster is never left a player short
        in between. It executes at once, and the dropped player goes to waivers
        for this league's waiver period, or straight to free agency where he
        was picked up less than 24 hours earlier or the league has no waivers.

        Nothing here checks the pair is legal or wise. Bring one
        `fantasy_simulate_roster_change` has priced, and read what comes back
        rather than assuming: ESPN's refusal is the only legality check on this
        path.

        `added` and `dropped` are the players the move names, and a dry run
        reports them having sent nothing. After `unacknowledged`, read the
        added player back with `espn_get_player`: his `status` moves at once,
        while a roster read has gone on listing a dropped player after the drop
        landed.
        """
        return await acquisition(
            submit_roster_move, add=add_player_id, drop=drop_player_id
        )

    @server.tool()
    async def espn_submit_waiver_claim(
        player_id: PlayerOnWaivers,
        drop_player_id: Annotated[
            int | None,
            Field(
                description=(
                    "Who goes if the claim succeeds, checked against your roster"
                    " as it stands when this runs. Leave it out only where the"
                    " roster will have a place free when the claim processes."
                ),
            ),
        ] = None,
    ) -> AcquisitionResult:
        """Claim a player on waivers, in a league that claims without bidding.

        A league that bids for players takes its claims through
        `espn_submit_faab_claim`, and one sent here is refused.

        The claim waits for the waiver run that `waiver_clears_at` names, and
        nothing moves until then. Whether it succeeds is the run's to decide,
        by waiver priority against every other team's claims on him.
        `espn_cancel_waiver_claim` withdraws it while it is pending, and
        `espn_reorder_waiver_claims` sets where it stands among your claims.

        `added` and `dropped` are the players the claim names, and a dry run
        reports them having sent nothing. Once filed, the claim is in
        `espn_get_pending_transactions` until the run settles it: read that
        back after `unacknowledged`.
        """
        return await acquisition(
            submit_waiver_claim, add=player_id, drop=drop_player_id, bid=None
        )

    @server.tool()
    async def espn_submit_faab_claim(
        player_id: PlayerOnWaivers,
        bid: Annotated[
            int,
            Field(
                ge=0,
                description=(
                    "What you offer from your budget. `espn_get_league_settings`"
                    " carries the budget and the minimum bid, and ESPN refuses a"
                    " bid outside them."
                ),
            ),
        ],
        drop_player_id: Annotated[
            int | None,
            Field(
                description=(
                    "Who goes if the bid wins, checked against your roster as it"
                    " stands when this runs. Leave it out only where the roster"
                    " will have a place free when the claim processes."
                ),
            ),
        ] = None,
    ) -> AcquisitionResult:
        """Bid on a player on waivers, in a league that acquires on a budget.

        A league with no budget takes its claims through
        `espn_submit_waiver_claim`, and one sent here is refused.

        Nothing is reserved when the bid is filed, so bids still pending count
        against the budget only in your own arithmetic.

        The claim waits for the waiver run that `waiver_clears_at` names, and
        nothing moves until then. `espn_cancel_waiver_claim` withdraws it
        while it is pending.

        `added` and `dropped` are the players the bid names, and a dry run
        reports them having sent nothing. Once filed, the bid is in
        `espn_get_pending_transactions` until the run settles it: read that
        back after `unacknowledged`.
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

        Read the pending transactions back after `unacknowledged`. A dry run
        has nothing to preview and reports only that it sent nothing.
        """
        installation = read_installation()
        return claims_result(
            await read_back(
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
        )

    @server.tool()
    async def espn_reorder_waiver_claims(
        transaction_ids: Annotated[
            Sequence[str],
            Field(
                min_length=1,
                description=(
                    "Every one of your pending claims, by the id"
                    " `espn_get_pending_transactions` reports, the one to try"
                    " first first. The order is replaced whole, so a list leaving"
                    " one of your claims out, naming one twice, or naming one no"
                    " longer pending is refused rather than sent. Your claims are"
                    " read fresh when this runs."
                ),
            ),
        ],
    ) -> ClaimsResult:
        """Set the order your pending waiver claims are tried in.

        This is for a league without a budget, and is refused in one that bids:
        how ESPN orders claims beside their bids is not established.

        A dry run checks the list the same way and sends nothing. ESPN does not
        echo the ids back, so settle what it stored from `claim_order` in
        `espn_get_pending_transactions`. After `unacknowledged`, read that
        back; sending the same order again is harmless.
        """
        installation = read_installation()
        return claims_result(
            await read_back(
                await submit_claim_order(
                    espn,
                    season=installation.season,
                    league_id=installation.league_id,
                    team_id=installation.team_id,
                    transaction_ids=transaction_ids,
                    mode=configured_write_mode(),
                )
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
