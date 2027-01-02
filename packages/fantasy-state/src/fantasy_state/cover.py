"""When each player of a week locks, who could be added before then, and what it
would cost a team to hold him."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from math import inf

from espn_fantasy import INJURED_RESERVE_SLOT, League, Player, Roster, Team
from fantasy_engine import Starter
from fantasy_engine.managers import FINAL_REPORT, Clock, Drop, Places
from fantasy_engine.playing_chance import Health
from fantasy_engine.scoring import ScoringRule as Rule
from fantasy_engine.starter_line import (
    LineCandidate,
    ProjectedWeek,
    SeasonValue,
    season_value,
    starter_lines,
)
from fantasy_engine.uncertain_week import Candidate

from .engine_terms import (
    POSITIONS,
    league_points,
    miss_chances,
    player_game,
    position_limits,
)
from .pulled import pulled
from .season_model import SeasonReads

FIRST_GAME = "FIRSTGAME_SCORINGPERIOD"
"""ESPN's token for a league whose every player locks at the week's first game."""

STAYS_IN_RESERVE = frozenset({"INJURY_RESERVE", "OUT", "QUESTIONABLE", "DOUBTFUL"})
"""The designations an injured reserve slot may hold. Anyone else there blocks every
pickup."""


@dataclass(frozen=True)
class Pool:
    """What is read of every player, on a roster or not."""

    players: Mapping[int, Player]
    later: Mapping[tuple[int, int], Mapping[int, float]] = field(default_factory=dict)
    """The stat line ESPN projects each for, by player and week, in the weeks after
    this one."""

    health: Mapping[int, Health] = field(default_factory=dict)
    """How each player on no roster stands."""


def _rest_of_season(
    reads: SeasonReads, pool: Pool, rules: Mapping[int, Rule]
) -> dict[int, SeasonValue]:
    """What each player is expected to add over the lines starters begin at, in the
    weeks after this one."""
    league, nfl, current = reads.league, reads.nfl, reads.league.current_scoring_period
    weeks = range(current + 1, league.final_scoring_period + 1)
    points: dict[int, dict[int, float]] = {week: {} for week in weeks}
    for (player_id, week), line in pool.later.items():
        if week not in points or (player := pool.players.get(player_id)) is None:
            continue
        # ESPN projects a defense in its bye.
        if player_game(nfl, player, scoring_period=week, locked=False) is not None:
            points[week][player_id] = league_points(
                line, rules, player.default_position_id
            )
    lines = {
        week: starter_lines(
            [
                LineCandidate(position, frozenset(player.eligible_slots), projected)
                for player_id, projected in found.items()
                if projected > 0
                and (player := pool.players[player_id])
                and (position := POSITIONS.get(player.default_position_id))
            ],
            seats=league.roster.starting_slot_counts,
            teams=league.size,
        )
        for week, found in points.items()
    }
    values: dict[int, SeasonValue] = {}
    for player_id, player in pool.players.items():
        position = POSITIONS.get(player.default_position_id)
        if position is None:
            continue
        health = reads.health.get(player_id) or pool.health.get(player_id)
        restored = {
            week: before
            for week in weeks
            if (last := reads.if_plays.get((player_id, week))) is not None
            and pulled(
                points[week].get(player_id),
                before := league_points(last, rules, player.default_position_id),
            )
        }
        values[player_id] = season_value(
            position,
            [
                ProjectedWeek(week, found[player_id])
                for week, found in points.items()
                if found.get(player_id, 0.0) > 0 and week not in restored
            ],
            lines=lines,
            misses={}
            if health is None
            else miss_chances(
                nfl, player, health, weeks, current=current, now=reads.now
            ),
            if_plays=restored,
        )
    return values


def _worth(value: SeasonValue | None) -> float:
    return 0.0 if value is None else value.expected_points_above_line or 0.0


def _gap(value: SeasonValue | None) -> float:
    return -inf if value is None or value.line_gap is None else value.line_gap


def _places(
    league: League,
    team: Team,
    roster: Roster,
    values: Mapping[int, SeasonValue],
    best: float,
) -> Places:
    """`best` is what the best free agent is worth after this week."""
    rules, slots = league.acquisition, league.roster
    active = [e for e in roster.entries if e.lineup_slot_id != INJURED_RESERVE_SLOT]
    reserved = [e for e in roster.entries if e.lineup_slot_id == INJURED_RESERVE_SLOT]
    healed = [e for e in reserved if e.player.injury_status not in STAYS_IN_RESERVE]
    left = len(active)
    if rules.season_acquisition_limit is not None:
        left = min(left, rules.season_acquisition_limit - team.acquisitions)
    if rules.matchup_acquisition_limit is not None:
        period = (
            league.current_scoring_period
            if rules.matchup_limit_per_scoring_period
            else league.current_matchup_period
        )
        used = team.matchup_acquisitions.get(period, 0)
        left = min(left, rules.matchup_acquisition_limit - used)
    if team.transaction_locked or any(e.player.roster_locked for e in healed):
        left = 0
    # One who has to leave injured reserve counts at his position again.
    held = Counter(
        POSITIONS.get(e.player.default_position_id) for e in (*active, *healed)
    )
    return Places(
        open=slots.roster_capacity - len(active) - len(healed),
        reserve=slots.lineup_slot_counts.get(INJURED_RESERVE_SLOT, 0)
        - len(reserved)
        + len(healed),
        unreserved=frozenset(
            e.player.player_id
            for e in roster.entries
            if e in reserved or e.player.injury_status == "SUSPENSION"
        ),
        drops=tuple(
            # Rounded so that a week read again stays equal: ESPN touches some later
            # week at most polls.
            Drop(
                e.player.player_id,
                position,
                round(max(_worth(values.get(e.player.player_id)) - best, 0.0), 1),
            )
            for e in sorted(
                active, key=lambda e: round(_gap(values.get(e.player.player_id)), 1)
            )
            if not e.player.roster_locked
            and (e.player.droppable or not slots.uses_undroppable_list)
            and (position := POSITIONS.get(e.player.default_position_id))
        ),
        room={
            position: limit - held[position]
            for position, limit in position_limits(league).items()
        },
        left=max(left, 0),
    )


def _kickoff(reads: SeasonReads, player: Player, week: int) -> float | None:
    game = player_game(reads.nfl, player, scoring_period=week, locked=False)
    if game is None:
        return None
    return inf if game.kickoff is None else game.kickoff.timestamp()


def week_clock(
    reads: SeasonReads,
    week: int,
    rules: Mapping[int, Rule],
    lines: Mapping[tuple[int, int], Mapping[int, float]],
    pool: Pool | None,
) -> Clock:
    """`lines` are this week's stat lines. Without `pool` nobody can be added."""
    players = {
        e.player.player_id: e.player for roster in reads.rosters for e in roster.entries
    }
    everyone = {**pool.players, **players} if pool else players
    kickoffs = {
        player_id: at
        for player_id, player in everyone.items()
        if (at := _kickoff(reads, player, week)) is not None
    }
    league = reads.league
    first = [
        game.kickoff.timestamp()
        for game in reads.nfl.games.values()
        if game.scoring_period == week and game.kickoff
    ]
    clock = Clock(
        kickoffs=kickoffs,
        # The last moment that changed what is known or can be done, so that a week
        # read twice in between is the same week.
        now=max(
            (
                at
                for kickoff in (*kickoffs.values(), *first)
                for at in (kickoff, kickoff - FINAL_REPORT)
                if at <= reads.now.timestamp()
            ),
            default=-inf,
        ),
        deadline=min(first, default=inf)
        if league.roster.lineup_lock == FIRST_GAME
        else inf,
        healthy={
            player_id: league_points(line, rules, player.default_position_id)
            for player_id, player in players.items()
            if (line := reads.if_plays.get((player_id, week))) is not None
        },
    )
    if pool is None or week != league.current_scoring_period:
        return clock
    values = _rest_of_season(reads, pool, rules)
    unheld = [p for player_id, p in pool.players.items() if player_id not in players]
    best = max((_worth(values.get(p.player_id)) for p in unheld), default=0.0)
    teams = {team.team_id: team for team in reads.teams}
    return replace(
        clock,
        free=_free(unheld, week, kickoffs, clock.now, clock.deadline, rules, lines),
        clears={
            p.player_id: p.waiver_clears_at.timestamp()
            for p in unheld
            if p.waiver_clears_at is not None
        },
        places={
            roster.team_id: _places(league, teams[roster.team_id], roster, values, best)
            for roster in reads.rosters
        },
    )


def _free(
    players: Sequence[Player],
    week: int,
    kickoffs: Mapping[int, float],
    now: float,
    deadline: float,
    rules: Mapping[int, Rule],
    lines: Mapping[tuple[int, int], Mapping[int, float]],
) -> tuple[Candidate, ...]:
    return tuple(
        Candidate(
            player_id=player.player_id,
            slots=frozenset(player.eligible_slots),
            starter=Starter(position, league_points(line, rules, position_id)),
            sits=0.0,
        )
        for player in sorted(players, key=lambda p: p.player_id)
        if kickoffs.get(player.player_id, -inf) > now
        and deadline > now
        and not player.roster_locked
        and (line := lines.get((player.player_id, week))) is not None
        and (position_id := player.default_position_id)
        and (position := POSITIONS.get(position_id))
    )
