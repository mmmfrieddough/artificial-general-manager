"""Adapt a season read to the experimental NFL game simulation."""

from collections.abc import Mapping
from dataclasses import replace

from fantasy_engine.game_season import GameSeason, Week

from .engine_terms import PER_GAME_YARDS, league_points, scoring
from .pickups import Pool, week_clock
from .season_model import (
    Overrides,
    SeasonReads,
    _by_team_week,
    _candidates,
    _named,
    _participation,
    season_stages,
)


def game_plan(
    reads: SeasonReads,
    overrides: Overrides | None = None,
    *,
    lines: Mapping[tuple[int, int], Mapping[int, float]] | None = None,
    through: int | None = None,
    pool: Pool | None = None,
) -> GameSeason:
    """Use the ordinary schedule, moves, locks, and availability. The caller
    supplies the full NFL forecasts separately, including free agents.

    `lines` are the stat lines those forecasts are drawn from, by player and
    week, and lineups are then chosen on them. The projections here can differ:
    they keep a hurt player's line after ESPN has given his work to teammates.

    Lineups are set at each kickoff. With `pool`, teams can also add a free agent
    this week.

    The plan stops after matchup period `through` where one is given.
    """
    given = overrides or Overrides()
    if given.projections:
        raise ValueError("point overrides cannot specify an NFL stat projection")
    rules = {**scoring(reads.league.scoring_rules), **given.scoring}
    rostered = {e.player.player_id: e.player for r in reads.rosters for e in r.entries}
    if lines:
        given = replace(
            given,
            projections={
                (pid, week): league_points(
                    line, rules, rostered[pid].default_position_id
                )
                for (pid, week), line in lines.items()
                if pid in rostered
            },
        )
    stages = season_stages(reads, given)
    seats = reads.league.roster.starting_slot_counts
    held = _by_team_week(stages.players)
    # A fantasy drop leaves an NFL player's status unchanged.
    everyone = {p.player_id: p for p in (*reads.figures, *reads.unrostered)}
    everyone.update(rostered)
    weeks = []
    for period, periods in reads.schedule.scoring_periods.items():
        if period < reads.schedule.current_matchup_period:
            continue
        if through is not None and period > through:
            continue
        for week in periods:
            if week < reads.league.current_scoring_period:
                continue
            rosters = {}
            sits = {}
            for pid, member in everyone.items():
                game, reason, chance = _participation(reads, given, member, week)
                if game is not None:
                    sits[pid] = 1.0 if reason else chance or 0.0
            for team in stages.season.divisions:
                roster = held.get((team, week), [])
                named = _named(given, team, week, roster, seats)
                rosters[team] = [
                    replace(c, sits=sits[c.player_id])
                    for c in _candidates(reads, roster, named)
                ]
            clock = week_clock(reads, week, rules, lines or {}, pool)
            weeks.append(Week(week, period, rosters, sits, clock=clock))

    for stat in PER_GAME_YARDS:
        rules.pop(stat, None)
    period = reads.schedule.current_matchup_period
    over = [
        week
        for week in reads.schedule.scoring_periods[period]
        if week < reads.league.current_scoring_period
    ]
    scored = {}
    for matchup in reads.schedule.current():
        for side in (matchup.home, matchup.away):
            if side is None:
                continue
            for week in over:
                if week not in side.points_by_week:
                    raise ValueError(f"ESPN gave no points for week {week}")
            scored[period, side.team_id] = sum(side.points_by_week[w] for w in over)
    return GameSeason(stages.season, weeks, seats, rules, scored)
