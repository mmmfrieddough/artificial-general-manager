"""Every team's chance of the playoffs, a first-round bye, and the title, from
playing the rest of the season out many times.

Each team's score for a matchup period is normal around what it is projected
for.
"""

import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from itertools import groupby
from math import fsum, sqrt
from statistics import NormalDist

from .byes import bye_count
from .win_chance import Starter, lineup_spread, projected_points

SEASON_ODDS_FORMULA_VERSION = "season-odds/1"

HEAD_TO_HEAD = "H2H_RECORD"
POINTS_FOR = "TOTAL_POINTS_SCORED"
DIVISION_RECORD = "INTRA_DIVISION_RECORD"
POINTS_AGAINST = "TOTAL_POINTS_AGAINST"

_NORMAL = NormalDist()

TIEBREAKERS = (HEAD_TO_HEAD, POINTS_FOR, DIVISION_RECORD, POINTS_AGAINST)
"""ESPN's tokens for the seeding tiebreakers a league can pick first, in the
order ESPN continues with after it; a coin flip settles what they leave."""


@dataclass(frozen=True, slots=True)
class TeamScore:
    """What one team is expected to score over one matchup period."""

    mean: float
    spread: float
    """One standard deviation around `mean`."""


def lineup_score(weeks: Iterable[Iterable[Starter]]) -> TeamScore:
    """A team's score over a matchup period, from its starters in each week of
    it. Weeks miss independently of one another.

    A starter projected for nothing adds no spread: ESPN projects nothing for a
    player with no game or one it does not expect to play.
    """
    means: list[float] = []
    variances: list[float] = []
    for week in weeks:
        starters = list(week)
        means.append(projected_points(starters))
        spread = lineup_spread(
            starter for starter in starters if starter.projection > 0
        )
        variances.append(spread * spread)
    return TeamScore(mean=fsum(means), spread=sqrt(fsum(variances)))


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
    """The regular season's tallies, indexed by team position. Games and
    meetings count the whole regular season, played or not, so they are the
    same in every run and shared between copies."""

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
            games=self.games,
            points_for=self.points_for.copy(),
            points_against=self.points_against.copy(),
            division_wins=self.division_wins.copy(),
            division_games=self.division_games,
            head_to_head=[row.copy() for row in self.head_to_head],
            meetings=self.meetings,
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
        self.points_for[home] += home_points
        self.points_for[away] += away_points
        self.points_against[home] += away_points
        self.points_against[away] += home_points
        self.head_to_head[home][away] += home_share
        self.head_to_head[away][home] += away_share
        if same_division:
            self.division_wins[home] += home_share
            self.division_wins[away] += away_share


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
        self._percentages = [
            _percentage(wins, games)
            for wins, games in zip(table.wins, table.games, strict=True)
        ]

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
        """Restarting the tiebreakers after each seed only matters among teams
        level on percentage, so the rest is one sort."""
        percentages = self._percentages
        order: list[int] = []
        for _, level in groupby(
            sorted(group, key=lambda team: -percentages[team]),
            key=percentages.__getitem__,
        ):
            left = list(level)
            while len(left) > 1:
                chosen = self._pick(left)
                order.append(chosen)
                left.remove(chosen)
            order.extend(left)
        return order

    def _pick(self, group: Sequence[int]) -> int:
        level = self._best(group, [self._percentages[team] for team in group])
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
        self.teams = sorted(season.divisions)
        self._index = {team: position for position, team in enumerate(self.teams)}
        team_count = len(self.teams)
        if not 1 <= season.playoff_teams <= team_count:
            raise ValueError(
                f"a playoff field of {season.playoff_teams} from {team_count} teams"
            )
        if season.tiebreaker not in TIEBREAKERS:
            raise ValueError(f"'{season.tiebreaker}' is not a seeding tiebreaker")
        self.byes = bye_count(season.playoff_teams)
        size = season.playoff_teams + self.byes
        rounds = size.bit_length() - 1
        if len(season.playoff_periods) != rounds:
            raise ValueError(
                f"a bracket of {season.playoff_teams} teams plays {rounds} rounds,"
                f" and the league has {len(season.playoff_periods)} playoff periods"
            )
        self._order = _bracket_order(size)
        periods = sorted(
            {fixture.period for fixture in season.to_play} | set(season.playoff_periods)
        )
        self._period_index = {period: index for index, period in enumerate(periods)}
        self._draw_count = len(periods) * team_count
        if season.seeds is not None and sorted(season.seeds) != self.teams:
            raise ValueError("the seeds name a different set of teams")
        self._divisions = [season.divisions[team] for team in self.teams]
        self._base = self._decided()
        self._fixtures = [
            (
                home,
                away,
                self._draw(fixture.period, fixture.home),
                self._draw(fixture.period, fixture.away),
                self._team_score(fixture.period, fixture.home),
                self._team_score(fixture.period, fixture.away),
                self._divisions[home] == self._divisions[away],
            )
            for fixture in season.to_play
            for home, away in [(self._index[fixture.home], self._index[fixture.away])]
        ]
        self._decided_playoffs = {
            (result.period, frozenset((result.home, result.away))): result
            for result in season.playoff_results
        }

    def _decided(self) -> _Table:
        count = len(self.teams)
        games = [0] * count
        division_games = [0] * count
        meetings = [[0] * count for _ in range(count)]
        schedule: list[Result | Fixture] = [
            *self._season.played,
            *self._season.to_play,
        ]
        for meeting in schedule:
            home, away = self._index[meeting.home], self._index[meeting.away]
            games[home] += 1
            games[away] += 1
            meetings[home][away] += 1
            meetings[away][home] += 1
            if self._divisions[home] == self._divisions[away]:
                division_games[home] += 1
                division_games[away] += 1
        table = _Table(
            wins=[0.0] * count,
            games=games,
            points_for=[0.0] * count,
            points_against=[0.0] * count,
            division_wins=[0.0] * count,
            division_games=division_games,
            head_to_head=[[0.0] * count for _ in range(count)],
            meetings=meetings,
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

    def _draw(self, period: int, team: int) -> int:
        """Where one team's luck in one period sits among a run's draws."""
        return self._period_index[period] * len(self.teams) + self._index[team]

    def _draws(self, run: int) -> tuple[list[float], list[float]]:
        """Every number one simulated season uses, in an order set by the
        periods and teams alone, so changing one team's score leaves every
        other draw where it was."""
        generator = random.Random(f"{self._seed}/{run}")
        uniform, normal = generator.random, _NORMAL.inv_cdf
        luck = [normal(uniform()) for _ in range(self._draw_count)]
        coins = [generator.random() for _ in self.teams]
        return luck, coins

    def _team_score(self, period: int, team: int) -> TeamScore:
        score = self._season.scores.get((period, team))
        if score is None:
            raise ValueError(f"no score for team {team} in period {period}")
        return score

    def _score(self, luck: Sequence[float], period: int, team: int) -> float:
        score = self._team_score(period, team)
        return score.mean + score.spread * luck[self._draw(period, team)]

    def run(self, run: int) -> tuple[list[int], int]:
        """The seeds, as team ids from the first down, and the champion."""
        luck, coins = self._draws(run)
        seeds = self._season.seeds
        if seeds is None:
            table = self._base.copy()
            for (
                home,
                away,
                home_draw,
                away_draw,
                home_score,
                away_score,
                same,
            ) in self._fixtures:
                home_points = home_score.mean + home_score.spread * luck[home_draw]
                away_points = away_score.mean + away_score.spread * luck[away_draw]
                share = (
                    1.0
                    if home_points > away_points
                    else 0.0
                    if home_points < away_points
                    else 0.5
                )
                table.record(home, away, home_points, away_points, share, same)
            order = _Seeding(table, self._divisions, self._season.tiebreaker, coins)
            seeds = [self.teams[team] for team in order.order()]
        return list(seeds), self._playoffs(seeds, luck)

    def _playoffs(self, seeds: Sequence[int], luck: Sequence[float]) -> int:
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
        # Every empty bracket slot is drawn against a seed, so a round never
        # pairs two of them.
        assert champion is not None
        return champion

    def _advance(
        self,
        period: int,
        one: int | None,
        other: int | None,
        rank: Mapping[int, int],
        luck: Sequence[float],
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
    teams = simulation.teams
    playoffs = dict.fromkeys(teams, 0)
    byes = dict.fromkeys(teams, 0)
    titles = dict.fromkeys(teams, 0)
    for run in range(runs):
        seeds, champion = simulation.run(run)
        for team in seeds[: season.playoff_teams]:
            playoffs[team] += 1
        for team in seeds[: simulation.byes]:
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
