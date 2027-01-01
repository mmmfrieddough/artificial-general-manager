"""Experimental season scores from supplied NFL forecasts, batched over runs."""

import random
from collections.abc import Iterable, Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from copy import copy
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Self

import numpy as np
from numpy.typing import NDArray

from .nfl_draws import (
    Absences,
    Forecast,
    GameDraws,
    Lines,
    NFLBatch,
    Outcome,
    WhenPlaying,
    absence_patterns,
    draw_nfl,
    recorded_counts,
)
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

__all__ = (
    "Forecast",
    "GameSeason",
    "Lines",
    "Outcome",
    "ScoredBatch",
    "Scores",
    "Week",
    "compare_scores",
    "draw_scores",
    "game_odds",
    "points_so_far",
    "projections_without",
    "tie_share",
)

type Vector = NDArray[np.float64]


@dataclass(frozen=True)
class Week:
    week: int
    period: int
    rosters: Mapping[int, Sequence[Candidate]]
    """Eligible starters and substitutes, including anyone locked into a seat."""
    sits: Mapping[int, float] = field(default_factory=dict)
    """Also include unavailable players outside the fantasy lineups."""

    restored: tuple[WhenPlaying[Mapping[int, float]], ...] = ()
    """What a club's players are projected for where a player whose projection
    was withdrawn plays after all. Each of a club's entries covers the same
    players."""


@dataclass(frozen=True)
class GameSeason:
    season: Season
    weeks: Sequence[Week]
    seats: Mapping[int, int]
    rules: Mapping[int, ScoringRule]
    scored: Mapping[tuple[int, int], float] = field(default_factory=dict)
    """What a team scored in weeks of a matchup period already over, by period
    and team."""

    def __post_init__(self) -> None:
        if len({week.week for week in self.weeks}) != len(self.weeks):
            raise ValueError("duplicate scoring week")

    @property
    def availability(self) -> dict[int, dict[int, float]]:
        """Sit probabilities by week and player, omitting zeroes."""
        return {week.week: _chances(week) for week in self.weeks}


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


def projections_without(
    restored: Sequence[WhenPlaying[Mapping[int, float]]], absent: AbstractSet[int]
) -> dict[int, float]:
    """The projections that replace the usual ones while these players sit."""
    found: dict[int, float] = {}
    # Reversed, so that the first entry that applies to a club overwrites the rest.
    for one in reversed(restored):
        if not one.players & absent:
            found |= one.value
    return found


def _team_points(
    roster: Sequence[Candidate],
    seats: Mapping[int, int],
    out: Absences,
    points: Mapping[int, Vector],
    n: int,
    restored: Sequence[WhenPlaying[Mapping[int, float]]],
) -> Vector:
    ours = {p.player_id for p in roster}
    restored = [one for one in restored if ours & one.value.keys()]
    ranked = in_seating_order(roster, seats)
    total = np.zeros(n)
    for absent, indices in absence_patterns(
        ours.union(*(one.players for one in restored)), out, n
    ):
        if restored:
            other = projections_without(restored, absent)
            ranked = in_seating_order(
                [
                    replace(
                        p, starter=replace(p.starter, projection=other[p.player_id])
                    )
                    if p.player_id in other
                    else p
                    for p in roster
                ],
                seats,
            )
        available = [
            pair for pair in ranked if pair[0].locked or pair[0].player_id not in absent
        ]
        for starter in seat_best(available, seats):
            total[indices] += points[starter.player_id][indices]
    return total


def _score_game(
    game: GameDraws, rules: Mapping[int, ScoringRule], n: int
) -> Mapping[int, Vector]:
    points = {}
    for player in game.stats:
        total = np.zeros(n)
        for stat in sorted(rules):
            weight = score({stat: 1}, rules, position_ids=(game.positions[player],))
            if weight and (counts := game.count(player, stat)) is not None:
                total += counts * weight
        total.flags.writeable = False
        points[player] = total
    return MappingProxyType(points)


def points_so_far(
    recorded: Sequence[Mapping[int, Mapping[int, float]]],
    positions: Mapping[int, int],
    rules: Mapping[int, ScoringRule],
) -> dict[int, float]:
    """Each player's points for what a game has on record, as `ScoredBatch` scores
    it once nothing is left to draw."""
    stats = recorded_counts(recorded, positions, 1)
    game = GameDraws(positions, stats, {}, {}, None)
    return {p: round(float(v[0]), 10) for p, v in _score_game(game, rules, 1).items()}


class ScoredBatch:
    """Score all NFL players once for any number of plans with these rules."""

    points: Mapping[GameDraws, Mapping[int, Vector]]

    def __init__(
        self,
        nfl: NFLBatch,
        rules: Mapping[int, ScoringRule],
        *,
        previous: Iterable[Self] = (),
        scored: Mapping[GameDraws, Mapping[int, Vector]] | None = None,
    ) -> None:
        self.nfl = nfl
        self.rules = MappingProxyType(
            {
                stat: ScoringRule(rule.points, MappingProxyType(dict(rule.overrides)))
                for stat, rule in rules.items()
            }
        )
        # The same game object is the same draws, wherever they were scored.
        known = {
            game: scored
            for batch in previous
            if batch.rules == self.rules
            for game, scored in batch.points.items()
        }
        if scored:
            known.update(scored)
        points = {}
        for games in nfl.weeks.values():
            for game in games.values():
                points[game] = (
                    known[game]
                    if game in known
                    else _score_game(game, self.rules, len(nfl.runs))
                )
        self.points = MappingProxyType(points)

    def without_stats(self) -> Self:
        """The same scores without the stat lines behind them, which are most of what
        a batch holds. Other rules can no longer score it."""
        # Games compare by identity, so one with nothing to drop stays the same object.
        slim = {
            game: replace(game, stats=MappingProxyType({}), drives=None)
            if game.stats
            else game
            for game in self.points
        }
        batch = copy(self)
        batch.nfl = replace(
            self.nfl,
            weeks={
                week: {key: slim[game] for key, game in games.items()}
                for week, games in self.nfl.weeks.items()
            },
        )
        batch.points = MappingProxyType(
            {slim[game]: scored for game, scored in self.points.items()}
        )
        return batch

    def replay(self, plan: GameSeason) -> Scores:
        """Seat each team's players on the same runs that determined NFL usage."""
        if plan.season.chances:
            raise ValueError("set matchup chances cannot determine a shared box score")
        if plan.rules != self.rules:
            raise ValueError(
                "different scoring rules require scoring the NFL batch again"
            )
        n = len(self.nfl.runs)
        scores = Scores(
            plan.season,
            self.nfl.runs,
            self.nfl.seed,
            {
                key: np.full(n, points, dtype=float)
                for key, points in plan.scored.items()
            },
        )
        for week in plan.weeks:
            games = self.nfl.weeks[week.week].values()
            points = {p: v for game in games for p, v in self.points[game].items()}
            out = {p: v for game in games for p, v in game.absent.items()}
            chances = _chances(week)
            needed = {c.player_id for roster in week.rosters.values() for c in roster}
            if missing := needed.difference(points):
                raise ValueError(
                    f"missing NFL forecast in week {week.week} for {sorted(missing)}"
                )
            for game in games:
                for p in game.positions:
                    if (p in needed or p in week.sits) and chances.get(
                        p, 0
                    ) != game.chances.get(p, 0):
                        raise ValueError(
                            f"different NFL availability for {p} in week {week.week}"
                        )
            for team, roster in week.rosters.items():
                key = (week.period, team)
                if key not in scores.points:
                    scores.points[key] = np.zeros(n)
                scores.points[key] += _team_points(
                    roster, plan.seats, out, points, n, week.restored
                )
        # Cancelling fractional yards should not decide ties by roundoff.
        for values in scores.points.values():
            values.round(10, out=values)
        return scores


def draw_scores(
    plans: Sequence[GameSeason],
    games: Mapping[int, Sequence[Forecast]],
    *,
    runs: int,
    seed: int,
    start: int = 0,
) -> tuple[Scores, ...]:
    """Compare plans with the same weeks and availability on shared NFL draws."""
    if not plans:
        return ()
    sits = plans[0].availability
    if any(plan.availability != sits for plan in plans[1:]):
        raise ValueError("shared games require the same weeks and availability")
    nfl = draw_nfl(
        {w: games[w] for w in sits}, runs=runs, seed=seed, start=start, sits=sits
    )
    batches: list[ScoredBatch] = []
    results = []
    for plan in plans:
        batch = next((b for b in batches if b.rules == plan.rules), None)
        if batch is None:
            batch = ScoredBatch(nfl, plan.rules)
            batches.append(batch)
        results.append(batch.replay(plan))
    return tuple(results)


def tie_share(season: Season, period: int, one: int, other: int) -> float:
    """`one`'s share of the win where the two finish level: half of it in the
    regular season, and in the playoffs all of it for the higher seed."""
    if season.seeds is None or period not in season.playoff_periods:
        return 0.5
    return float(season.seeds.index(one) < season.seeds.index(other))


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
