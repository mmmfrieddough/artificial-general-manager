"""Every team's chance of the playoffs, a first-round bye, and the title, from
playing the rest of the season out many times.

Each team's score for a matchup period is normal around what it is projected
for. Every random number is fixed by what it is for, one simulated season,
period and team, so two seasons that differ in one input still share their luck
everywhere else.
"""

import math
import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from math import fsum

from .byes import bye_count
from .position import Position
from .surprise import typical_miss

SEASON_ODDS_FORMULA_VERSION = "season-odds/1"

HEAD_TO_HEAD = "H2H_RECORD"
POINTS_FOR = "TOTAL_POINTS_SCORED"
DIVISION_RECORD = "INTRA_DIVISION_RECORD"
POINTS_AGAINST = "TOTAL_POINTS_AGAINST"

TIEBREAKERS = (HEAD_TO_HEAD, POINTS_FOR, DIVISION_RECORD, POINTS_AGAINST)
"""ESPN's tokens for the seeding tiebreakers a league can pick first, in the
order ESPN continues with after it; a coin flip settles what they leave."""


@dataclass(frozen=True, slots=True)
class TeamScore:
    """What one team is expected to score over one matchup period."""

    mean: float
    spread: float
    """One standard deviation around `mean`."""


def lineup_score(starters: Iterable[tuple[Position, float]]) -> TeamScore:
    """A lineup's score from each starter's position and projection, the
    starters' misses taken as independent.

    A starter projected for nothing adds no spread: ESPN projects nothing for a
    player with no game or one it does not expect to play.
    """
    projections = [(position, points) for position, points in starters]
    return TeamScore(
        mean=fsum(points for _, points in projections),
        spread=math.sqrt(
            fsum(
                typical_miss(position, points) ** 2
                for position, points in projections
                if points > 0
            )
        ),
    )


class Winner(Enum):
    HOME = "home"
    AWAY = "away"
    TIE = "tie"


@dataclass(frozen=True, slots=True)
class Result:
    """A matchup already decided."""

    period: int
    home: int
    away: int
    home_points: float
    away_points: float
    winner: Winner
    """Taken from the league rather than the points, since a league's tie rule
    can hand a level score to one side."""


@dataclass(frozen=True, slots=True)
class Fixture:
    """A regular-season matchup still to be decided."""

    period: int
    home: int
    away: int


@dataclass(frozen=True)
class Season:
    """Where the league stands and everything the rest of it is played from."""

    divisions: Mapping[int, int]
    """Each team's division, by team id. A league with a single division is
    not divided."""

    played: Sequence[Result]
    """Regular-season matchups already decided."""

    to_play: Sequence[Fixture]
    playoff_periods: Sequence[int]
    """One matchup period per round of the championship bracket, in order."""

    scores: Mapping[tuple[int, int], TeamScore]
    """By matchup period and team id. A matchup that has to be played out and
    finds no score for one side is refused."""

    playoff_teams: int
    tiebreaker: str
    """The league's first seeding tiebreaker, one of `TIEBREAKERS`."""

    reseed: bool
    """Whether each playoff round pairs the highest seed left with the lowest
    rather than following the bracket."""

    seeds: Sequence[int] | None = None
    """Team ids from the first seed down, once the regular season is over and
    the league has seeded it. Nothing while seeding is still to be played for."""

    playoff_results: Sequence[Result] = ()


@dataclass(frozen=True, slots=True)
class TeamOdds:
    team_id: int
    playoffs: float
    bye: float
    title: float


@dataclass(frozen=True, slots=True)
class SeasonOdds:
    runs: int
    seed: int
    teams: tuple[TeamOdds, ...]
    """In team id order."""


@dataclass
class _Table:
    """The regular season's tallies, indexed by team position."""

    wins: list[float]
    games: list[int]
    points_for: list[float]
    points_against: list[float]
    division_wins: list[float]
    division_games: list[int]
    head_to_head: list[list[float]]
    meetings: list[list[int]]

    def copy(self) -> "_Table":
        return _Table(
            wins=self.wins.copy(),
            games=self.games.copy(),
            points_for=self.points_for.copy(),
            points_against=self.points_against.copy(),
            division_wins=self.division_wins.copy(),
            division_games=self.division_games.copy(),
            head_to_head=[row.copy() for row in self.head_to_head],
            meetings=[row.copy() for row in self.meetings],
        )

    def record(
        self,
        home: int,
        away: int,
        home_points: float,
        away_points: float,
        home_share: float,
        same_division: bool,
    ) -> None:
        """One decided matchup, `home_share` being the home side's win: 1, 0, or
        a half for a tie."""
        away_share = 1.0 - home_share
        self.wins[home] += home_share
        self.wins[away] += away_share
        self.games[home] += 1
        self.games[away] += 1
        self.points_for[home] += home_points
        self.points_for[away] += away_points
        self.points_against[home] += away_points
        self.points_against[away] += home_points
        self.head_to_head[home][away] += home_share
        self.head_to_head[away][home] += away_share
        self.meetings[home][away] += 1
        self.meetings[away][home] += 1
        if same_division:
            self.division_wins[home] += home_share
            self.division_wins[away] += away_share
            self.division_games[home] += 1
            self.division_games[away] += 1


_SHARE = {Winner.HOME: 1.0, Winner.AWAY: 0.0, Winner.TIE: 0.5}


def _percentage(wins: float, games: int) -> float:
    return wins / games if games else 0.0


class _Seeding:
    """Seeds from a finished regular season, the way ESPN orders them: division
    winners first, then winning percentage, a tie going through the league's
    own tiebreaker and then ESPN's sequence, restarted after each seed."""

    def __init__(
        self,
        table: _Table,
        divisions: Sequence[int],
        tiebreaker: str,
        coins: Sequence[float],
    ) -> None:
        self._table = table
        self._divisions = divisions
        self._sequence = (tiebreaker, *TIEBREAKERS)
        self._coins = coins

    def order(self) -> list[int]:
        teams = range(len(self._divisions))
        groups: dict[int, list[int]] = {}
        for team in teams:
            groups.setdefault(self._divisions[team], []).append(team)
        if len(groups) < 2:
            return self._ordered(list(teams))
        winners = [self._pick(members) for members in groups.values()]
        rest = [team for team in teams if team not in winners]
        return self._ordered(winners) + self._ordered(rest)

    def _ordered(self, group: list[int]) -> list[int]:
        left = list(group)
        order: list[int] = []
        while left:
            chosen = self._pick(left)
            order.append(chosen)
            left.remove(chosen)
        return order

    def _pick(self, group: Sequence[int]) -> int:
        table = self._table
        level = self._best(
            group, [_percentage(table.wins[team], table.games[team]) for team in group]
        )
        for criterion in self._sequence:
            if len(level) == 1:
                break
            values = self._values(criterion, level)
            if values is not None:
                level = self._best(level, values)
        return min(level, key=lambda team: self._coins[team])

    @staticmethod
    def _best(group: Sequence[int], values: Sequence[float]) -> list[int]:
        top = max(values)
        return [team for team, value in zip(group, values, strict=True) if value == top]

    def _values(self, criterion: str, level: Sequence[int]) -> list[float] | None:
        table = self._table
        if criterion == POINTS_FOR:
            return [table.points_for[team] for team in level]
        if criterion == POINTS_AGAINST:
            # More points allowed stands for a harder schedule, and wins.
            return [table.points_against[team] for team in level]
        if criterion == DIVISION_RECORD:
            return [
                _percentage(table.division_wins[team], table.division_games[team])
                for team in level
            ]
        return self._head_to_head(level)

    def _head_to_head(self, level: Sequence[int]) -> list[float] | None:
        """Nothing unless every tied team has met every other the same number
        of times, which is when ESPN lets head-to-head decide."""
        table = self._table
        counts = {
            table.meetings[one][other]
            for one in level
            for other in level
            if one != other
        }
        if len(counts) != 1 or counts == {0}:
            return None
        return [
            fsum(table.head_to_head[team][other] for other in level if other != team)
            for team in level
        ]


def _bracket_order(size: int) -> list[int]:
    """Seed numbers in bracket position, so neighbours meet first and the top
    two seeds can only meet in the final."""
    order = [1]
    while len(order) < size:
        span = 2 * len(order) + 1
        order = [seed for top in order for seed in (top, span - top)]
    return order


class _Simulation:
    def __init__(self, season: Season, *, seed: int) -> None:
        self._season = season
        self._seed = seed
        self._teams = sorted(season.divisions)
        self._index = {team: position for position, team in enumerate(self._teams)}
        team_count = len(self._teams)
        if not 1 <= season.playoff_teams <= team_count:
            raise ValueError(
                f"a playoff field of {season.playoff_teams} from {team_count} teams"
            )
        if season.tiebreaker not in TIEBREAKERS:
            raise ValueError(f"'{season.tiebreaker}' is not a seeding tiebreaker")
        self._byes = bye_count(season.playoff_teams)
        size = season.playoff_teams + self._byes
        rounds = size.bit_length() - 1
        if len(season.playoff_periods) != rounds:
            raise ValueError(
                f"a bracket of {season.playoff_teams} teams plays {rounds} rounds,"
                f" and the league has {len(season.playoff_periods)} playoff periods"
            )
        self._order = _bracket_order(size)
        self._periods = sorted(
            {fixture.period for fixture in season.to_play} | set(season.playoff_periods)
        )
        if season.seeds is not None and sorted(season.seeds) != self._teams:
            raise ValueError("the seeds name a different set of teams")
        self._divisions = [season.divisions[team] for team in self._teams]
        self._base = self._decided()
        self._decided_playoffs = {
            (result.period, frozenset((result.home, result.away))): result
            for result in season.playoff_results
        }

    def _decided(self) -> _Table:
        count = len(self._teams)
        table = _Table(
            wins=[0.0] * count,
            games=[0] * count,
            points_for=[0.0] * count,
            points_against=[0.0] * count,
            division_wins=[0.0] * count,
            division_games=[0] * count,
            head_to_head=[[0.0] * count for _ in range(count)],
            meetings=[[0] * count for _ in range(count)],
        )
        for result in self._season.played:
            home, away = self._index[result.home], self._index[result.away]
            table.record(
                home,
                away,
                result.home_points,
                result.away_points,
                _SHARE[result.winner],
                self._divisions[home] == self._divisions[away],
            )
        return table

    def _draws(self, run: int) -> tuple[dict[tuple[int, int], float], list[float]]:
        """Every number one simulated season uses, drawn in the same order
        whatever the inputs say, so each stays tied to its period and team."""
        generator = random.Random(f"{self._seed}/{run}")
        luck = {
            (period, team): generator.gauss()
            for period in self._periods
            for team in self._teams
        }
        coins = [generator.random() for _ in self._teams]
        return luck, coins

    def _score(
        self, luck: Mapping[tuple[int, int], float], period: int, team: int
    ) -> float:
        score = self._season.scores.get((period, team))
        if score is None:
            raise ValueError(f"no score for team {team} in period {period}")
        return score.mean + score.spread * luck[(period, team)]

    def run(self, run: int) -> tuple[list[int], int]:
        """The seeds, as team ids from the first down, and the champion."""
        luck, coins = self._draws(run)
        seeds = self._season.seeds
        if seeds is None:
            table = self._base.copy()
            for fixture in self._season.to_play:
                home, away = self._index[fixture.home], self._index[fixture.away]
                home_points = self._score(luck, fixture.period, fixture.home)
                away_points = self._score(luck, fixture.period, fixture.away)
                share = (
                    1.0
                    if home_points > away_points
                    else 0.0
                    if home_points < away_points
                    else 0.5
                )
                table.record(
                    home,
                    away,
                    home_points,
                    away_points,
                    share,
                    self._divisions[home] == self._divisions[away],
                )
            order = _Seeding(table, self._divisions, self._season.tiebreaker, coins)
            seeds = [self._teams[team] for team in order.order()]
        return list(seeds), self._playoffs(seeds, luck)

    def _playoffs(
        self, seeds: Sequence[int], luck: Mapping[tuple[int, int], float]
    ) -> int:
        field = self._season.playoff_teams
        rank = {team: position for position, team in enumerate(seeds[:field])}
        alive: list[int | None] = [
            seeds[number - 1] if number <= field else None for number in self._order
        ]
        pairs: list[tuple[int | None, int | None]]
        for round_index, period in enumerate(self._season.playoff_periods):
            if round_index and self._season.reseed:
                ordered = sorted(
                    (team for team in alive if team is not None), key=rank.__getitem__
                )
                pairs = [
                    (ordered[i], ordered[-1 - i]) for i in range(len(ordered) // 2)
                ]
            else:
                pairs = list(zip(alive[::2], alive[1::2], strict=True))
            alive = [
                self._advance(period, one, other, rank, luck) for one, other in pairs
            ]
        (champion,) = alive
        if champion is None:
            raise ValueError("the bracket produced no champion")
        return champion

    def _advance(
        self,
        period: int,
        one: int | None,
        other: int | None,
        rank: Mapping[int, int],
        luck: Mapping[tuple[int, int], float],
    ) -> int | None:
        if one is None or other is None:
            return other if one is None else one
        higher = one if rank[one] < rank[other] else other
        decided = self._decided_playoffs.get((period, frozenset((one, other))))
        if decided is not None:
            if decided.winner is Winner.TIE:
                return higher
            return decided.home if decided.winner is Winner.HOME else decided.away
        one_points = self._score(luck, period, one)
        other_points = self._score(luck, period, other)
        if one_points == other_points:
            # A level playoff matchup goes to the higher seed.
            return higher
        return one if one_points > other_points else other


def season_odds(season: Season, *, runs: int, seed: int) -> SeasonOdds:
    """Play the rest of the season out `runs` times from `seed`.

    The same season, run count and seed always give the same odds. A season the
    rules here cannot play out, such as a bracket the league's playoff periods
    do not fit, is refused rather than answered.
    """
    if runs < 1:
        raise ValueError("at least one run")
    simulation = _Simulation(season, seed=seed)
    teams = sorted(season.divisions)
    playoffs = dict.fromkeys(teams, 0)
    byes = dict.fromkeys(teams, 0)
    titles = dict.fromkeys(teams, 0)
    bye_places = bye_count(season.playoff_teams)
    for run in range(runs):
        seeds, champion = simulation.run(run)
        for team in seeds[: season.playoff_teams]:
            playoffs[team] += 1
        for team in seeds[:bye_places]:
            byes[team] += 1
        titles[champion] += 1
    return SeasonOdds(
        runs=runs,
        seed=seed,
        teams=tuple(
            TeamOdds(
                team_id=team,
                playoffs=playoffs[team] / runs,
                bye=byes[team] / runs,
                title=titles[team] / runs,
            )
            for team in teams
        ),
    )
