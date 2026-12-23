"""Experimental season scores from supplied NFL forecasts, batched over runs."""

import random
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Protocol, Self

import numpy as np
from numpy.typing import NDArray

from .scoring import ScoringRule, score
from .season_odds import (
    Season,
    SeasonComparison,
    SeasonOdds,
    _Gaps,
    _Run,
    _Seeding,
    _Simulation,
    _Tally,
)
from .uncertain_week import Candidate, in_seating_order, seat_best

type Vector = NDArray[np.float64]
type Lines = Sequence[Mapping[int, Mapping[int, int]]]


class Outcome(Protocol):
    """Stats for the rest of the game, excluding those already recorded."""

    @property
    def lines(self) -> Lines: ...


class Forecast(Protocol):
    key: str

    @property
    def positions(self) -> Mapping[int, int]: ...
    @property
    def recorded(self) -> Lines: ...

    def without(self, absent: frozenset[int]) -> Self: ...
    def draw(self, run: int, seed: int) -> Outcome: ...


@dataclass(frozen=True)
class Week:
    week: int
    period: int
    rosters: Mapping[int, Sequence[Candidate]]
    """Eligible starters and substitutes, including anyone locked into a seat."""
    sits: Mapping[int, float] = field(default_factory=dict)
    """Also include unavailable players outside the fantasy lineups."""


@dataclass(frozen=True)
class GameSeason:
    season: Season
    weeks: Sequence[Week]
    seats: Mapping[int, int]
    rules: Mapping[int, ScoringRule]


@dataclass(frozen=True)
class Scores:
    season: Season
    runs: range
    seed: int
    points: dict[tuple[int, int], Vector]
    """One array of scores per matchup period and fantasy team."""


def _chances(week: Week) -> dict[int, float]:
    chances = dict(week.sits)
    for roster in week.rosters.values():
        for player in roster:
            if chances.setdefault(player.player_id, player.sits) != player.sits:
                raise ValueError(f"conflicting availability for {player.player_id}")
    return {pid: p for pid, p in chances.items() if p}


def _absences(
    week: int, chances: Mapping[int, float], runs: range, seed: int
) -> dict[int, NDArray[np.bool_]]:
    out = {}
    for pid, chance in chances.items():
        if not 0 <= chance <= 1:
            raise ValueError(f"invalid sit chance for {pid}")
        if chance == 1:
            out[pid] = np.ones(len(runs), dtype=bool)
        else:
            # Slices align because each float64 draw takes one PCG64 step.
            key = f"{seed}/{week}/{pid}".encode()
            bitgen = np.random.PCG64(int.from_bytes(key, "big")).advance(runs.start)
            out[pid] = np.random.Generator(bitgen).random(len(runs)) < chance
    return out


type Absences = Mapping[int, NDArray[np.bool_]]


def _patterns(
    players: Collection[int], out: Absences, n: int
) -> Iterator[tuple[frozenset[int], NDArray[np.intp]]]:
    """Run indices for each distinct set of absences on this roster."""
    ids = sorted(out.keys() & set(players))
    if not ids:
        yield frozenset(), np.arange(n)
        return
    patterns, inverse = np.unique(
        np.column_stack([out[p] for p in ids]), axis=0, return_inverse=True
    )
    for i, row in enumerate(patterns):
        yield (
            frozenset(p for p, sits in zip(ids, row) if sits),
            np.flatnonzero(inverse == i),
        )


def _draw(
    game: Forecast, out: Absences, runs: range, seed: int, needed: set[int]
) -> dict[int, dict[int, Vector]]:
    # An unrostered player's absence can change a starter's workload.
    stats: dict[int, dict[int, Vector]] = {p: {} for p in needed}
    for side in game.recorded:
        for p in needed.intersection(side):
            for stat, count in side[p].items():
                stats[p][stat] = np.full(len(runs), count, dtype=float)
    for absent, indices in _patterns(game.positions.keys(), out, len(runs)):
        forecast = game.without(absent) if absent else game
        for index in indices:
            result = forecast.draw(runs[index], seed)
            for side in result.lines:
                for player in needed.intersection(side):
                    line = stats[player]
                    for stat, count in side[player].items():
                        if stat not in line:
                            line[stat] = np.zeros(len(runs))
                        line[stat][index] += count
    return stats


def _team_points(
    roster: Sequence[Candidate],
    seats: Mapping[int, int],
    out: Absences,
    points: Mapping[int, Vector],
    n: int,
) -> Vector:
    ranked = in_seating_order(roster, seats)
    total = np.zeros(n)
    for absent, indices in _patterns([p.player_id for p in roster], out, n):
        available = [
            pair for pair in ranked if pair[0].locked or pair[0].player_id not in absent
        ]
        for starter in seat_best(available, seats):
            total[indices] += points[starter.player_id][indices]
    return total


def draw_scores(
    plans: Sequence[GameSeason],
    games: Mapping[int, Sequence[Forecast]],
    *,
    runs: int,
    seed: int,
    start: int = 0,
) -> tuple[Scores, ...]:
    """Play each game once per run. Compare any lineups, rosters, or scoring
    rules on the same stat lines. For a different NFL forecast or availability
    use another call with the same seed and run numbers."""
    if start < 0 or runs < 1:
        raise ValueError("need a nonnegative start and at least one run")
    if any(plan.season.chances for plan in plans):
        raise ValueError("set matchup chances cannot determine a shared box score")
    numbers = range(start, start + runs)
    scores = tuple(Scores(plan.season, numbers, seed, {}) for plan in plans)
    keys: set[str] = set()
    for weeks in zip(
        *(sorted(plan.weeks, key=lambda w: w.week) for plan in plans), strict=True
    ):
        week = weeks[0].week
        chances = _chances(weeks[0])
        if any(w.week != week or _chances(w) != chances for w in weeks[1:]):
            raise ValueError("shared games require the same weeks and availability")
        out = _absences(week, chances, numbers, seed)
        needed = {
            c.player_id for w in weeks for roster in w.rosters.values() for c in roster
        }
        points: list[dict[int, Vector]] = [{} for plan in plans]
        for game in games[week]:
            if game.key in keys:
                raise ValueError(f"duplicate NFL game {game.key}")
            keys.add(game.key)
            players = needed.intersection(game.positions)
            if players.intersection(points[0]):
                raise ValueError(f"player has multiple games in week {week}")
            if not players:
                continue
            lines = _draw(game, out, numbers, seed, players)
            for plan, values in zip(plans, points, strict=True):
                for p, stats in lines.items():
                    total = np.zeros(runs)
                    for stat, counts in sorted(stats.items()):
                        total += counts * score(
                            {stat: 1}, plan.rules, position_ids=(game.positions[p],)
                        )
                    values[p] = total
        missing = needed.difference(points[0])
        if missing:
            raise ValueError(
                f"missing NFL forecast in week {week} for {sorted(missing)}"
            )
        for plan, w, values, batch in zip(plans, weeks, points, scores, strict=True):
            for team, roster in w.rosters.items():
                key = (w.period, team)
                if key not in batch.points:
                    batch.points[key] = np.zeros(runs)
                batch.points[key] += _team_points(roster, plan.seats, out, values, runs)
    # Cancelling fractional yards should not decide ties by roundoff.
    for batch in scores:
        for v in batch.points.values():
            v.round(10, out=v)
    return scores


def _play(scores: Scores, simulation: _Simulation) -> Iterator[_Run]:
    """Record all regular season games in columns, then use the league's
    existing tiebreakers and bracket for each distinct run."""
    season = scores.season
    n = len(scores.runs)
    base = simulation._base

    def columns(values: list[float]) -> Vector:
        return np.repeat(np.asarray(values)[:, None], n, axis=1)

    wins = columns(base.wins)
    division = columns(base.division_wins)
    points = columns(base.points_for)
    against = columns(base.points_against)
    head = np.repeat(np.asarray(base.head_to_head)[:, :, None], n, axis=2)
    for fixture in season.to_play:
        home, away = fixture.home, fixture.away
        a, b = simulation.index[home], simulation.index[away]
        x, y = (scores.points[fixture.period, team] for team in (home, away))
        share = (x > y) + 0.5 * (x == y)
        wins[a] += share
        wins[b] += 1 - share
        points[a] += x
        points[b] += y
        against[a] += y
        against[b] += x
        head[a, b] += share
        head[b, a] += 1 - share
        if season.divisions[home] == season.divisions[away]:
            division[a] += share
            division[b] += 1 - share

    points.round(10, out=points)
    against.round(10, out=against)
    playoffs = {
        k: v for k, v in scores.points.items() if k[0] in season.playoff_periods
    }
    for i, run in enumerate(scores.runs):
        seeds = season.seeds
        table = base
        if seeds is None:
            table = replace(
                base,
                wins=wins[:, i].tolist(),
                division_wins=division[:, i].tolist(),
                points_for=points[:, i].tolist(),
                points_against=against[:, i].tolist(),
                head_to_head=head[:, :, i].tolist(),
            )
            # Match the original simulation's first draws, independent of
            # the number of periods, games, and players remaining.
            rng = random.Random(f"{scores.seed}/{run}")
            coins = [rng.random() for _ in simulation.teams]
            order = _Seeding(table, simulation._divisions, season.tiebreaker, coins)
            seeds = [simulation.teams[t] for t in order.order()]
        champion, rounds = simulation._playoffs(
            seeds, (), {k: float(values[i]) for k, values in playoffs.items()}
        )
        yield _Run(list(seeds), table.wins, table.points_for, rounds, champion)


def game_odds(scores: Scores, *, detail: bool = False) -> SeasonOdds:
    simulation = _Simulation(scores.season, seed=scores.seed)
    tally = _Tally(simulation, detail=detail)
    for outcome in _play(scores, simulation):
        tally.add(outcome)
    return SeasonOdds(runs=tally.runs, seed=scores.seed, teams=tally.odds())


def compare_scores(
    first: Scores, second: Scores, *, detail: bool = False
) -> SeasonComparison:
    """Estimate the standard error of each change from paired runs."""
    a, b = (_Simulation(s.season, seed=s.seed) for s in (first, second))
    if a.layout != b.layout or first.seed != second.seed or first.runs != second.runs:
        raise ValueError("comparisons require the same league, seed, and runs")
    one, two = (_Tally(s, detail=detail) for s in (a, b))
    gaps = _Gaps(a, detail=detail)
    for x, y in zip(_play(first, a), _play(second, b), strict=True):
        one.add(x)
        two.add(y)
        gaps.add(x, y)
    return SeasonComparison(
        runs=one.runs,
        seed=first.seed,
        first=one.odds(two),
        second=two.odds(),
        errors=gaps.errors(one, two),
    )
