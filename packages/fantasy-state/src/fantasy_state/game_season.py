"""Adapt a season read to the experimental NFL game simulation."""

from collections.abc import Mapping, Sequence
from dataclasses import replace

from fantasy_engine.game_season import GameSeason, Week
from fantasy_engine.nfl_draws import Branch

from .engine_terms import PER_GAME_YARDS, league_points, scoring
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
    branches: Sequence[Branch[Mapping[int, Mapping[int, float]]]] = (),
    through: int | None = None,
) -> GameSeason:
    """Use the ordinary schedule, moves, locks, and availability. The caller
    supplies the full NFL forecasts separately, including free agents.

    `lines` are the stat lines those forecasts are drawn from, by player and
    week, and lineups are then chosen on them. The projections here can differ:
    they keep a hurt player's line after ESPN has given his work to teammates.
    `branches` are the lines this week's games are drawn from where such a player
    plays, by player.

    The plan stops after matchup period `through` where one is given.
    """
    given = overrides or Overrides()
    if given.projections:
        raise ValueError("point overrides cannot specify an NFL stat projection")
    rules = {**scoring(reads.league.scoring_rules), **given.scoring}
    rostered = {e.player.player_id: e.player for r in reads.rosters for e in r.entries}

    def points(pid: int, line: Mapping[int, float]) -> float:
        return league_points(line, rules, rostered[pid].default_position_id)

    if lines:
        given = replace(
            given,
            projections={
                (pid, week): points(pid, line)
                for (pid, week), line in lines.items()
                if pid in rostered
            },
        )
    others = tuple(
        Branch(
            one.playing,
            one.sitting,
            {
                pid: points(pid, line)
                for pid, line in one.value.items()
                if pid in rostered
            },
        )
        for one in branches
    )
    stages = season_stages(reads, given)
    seats = reads.league.roster.starting_slot_counts
    held = _by_team_week(stages.players)
    planned = {
        (t.week, t.team_id): {p.player.player_id for p in t.starters}
        for t in stages.lineups
    }
    # A fantasy drop leaves an NFL player's status unchanged.
    pool = {p.player_id: p for p in (*reads.figures, *reads.unrostered)}
    pool.update(rostered)
    current = reads.league.current_scoring_period
    weeks = []
    for period, periods in reads.schedule.scoring_periods.items():
        if period < reads.schedule.current_matchup_period:
            continue
        if through is not None and period > through:
            continue
        for week in periods:
            if week < current:
                continue
            rosters = {}
            sits = {}
            for pid, member in pool.items():
                game, reason, chance = _participation(reads, given, member, week)
                if game is not None:
                    sits[pid] = 1.0 if reason else chance or 0.0
            for team in stages.season.divisions:
                roster = held.get((team, week), [])
                named = _named(given, team, week, roster, seats)
                # With no uncertainty, keep the optimizer's choices, including
                # any seat better left empty or decided on a projection tie.
                uncertain = any(p.sit_chance for p in roster)
                rosters[team] = [
                    replace(c, sits=sits[c.player_id])
                    for c in _candidates(reads, roster, named)
                    if uncertain or c.player_id in planned[week, team]
                ]
            weeks.append(
                Week(week, period, rosters, sits, others if week == current else ())
            )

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
