"""Every team's chance of the playoffs, a first-round bye, and the title, from
playing the rest of the season out many times.

Each team's score for a matchup period is normal around what it is projected
for.
"""

import random
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum
from itertools import groupby
from math import fsum, nextafter, sqrt
from statistics import NormalDist
from time import monotonic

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
    it. Weeks miss independently of one another."""
    means: list[float] = []
    variances: list[float] = []
    for week in weeks:
        starters = list(week)
        means.append(projected_points(starters))
        spread = lineup_spread(starters)
        variances.append(spread * spread)
    return TeamScore(mean=fsum(means), spread=sqrt(fsum(variances)))


def _combined_spread(one: TeamScore, other: TeamScore) -> float:
    """The spread of the margin between two independent scores."""
    return sqrt(one.spread * one.spread + other.spread * other.spread)


def matchup_chance(one: TeamScore, other: TeamScore) -> float:
    """The chance `one` finishes ahead of `other` over a matchup period, as
    `season_odds` plays it out. A level score with no spread on either side is
    even."""
    spread = _combined_spread(one, other)
    margin = one.mean - other.mean
    if spread == 0.0:
        return 1.0 if margin > 0.0 else 0.0 if margin < 0.0 else 0.5
    return _NORMAL.cdf(margin / spread)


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

    chances: Mapping[tuple[int, int], float] = field(default_factory=dict)
    """A team's chance of winning its matchup in a period, by period and team
    id, set rather than played out: 1 or 0 is a result. A playoff chance holds
    in whichever matchup the team plays that period, and one no run reaches is
    refused, since it would change nothing and say nothing."""

    def __post_init__(self) -> None:
        playing = [
            (fixture.period, team)
            for fixture in self.to_play
            for team in (fixture.home, fixture.away)
        ]
        for period, team in playing:
            if (period, team) not in self.scores:
                raise ValueError(f"no score for team {team} in period {period}")
        for period, team in self.chances:
            if team not in self.divisions:
                raise ValueError(f"team {team} is not in this league")
            if period not in self.playoff_periods and (period, team) not in playing:
                raise ValueError(
                    f"team {team} has no matchup still to be played in matchup"
                    f" period {period}"
                )
        for fixture in self.to_play:
            set_chance(self, fixture.period, fixture.home, fixture.away)


def set_chance(season: Season, period: int, one: int, other: int) -> float | None:
    """`one`'s set chance of beating `other` in `period`, from whichever side
    the season sets one for, and nothing where neither has one."""
    mine = season.chances.get((period, one))
    theirs = season.chances.get((period, other))
    if mine is not None and theirs is not None and abs(mine + theirs - 1.0) > 1e-9:
        raise ValueError(
            f"teams {one} and {other} meet in period {period} with set chances"
            f" of {mine} and {theirs}, which do not add up to 1"
        )
    if mine is not None:
        return mine
    return None if theirs is None else 1.0 - theirs


@dataclass(frozen=True, slots=True)
class PlayoffOpponent:
    team_id: int
    met: float
    """The chance of meeting this opponent in the round."""

    beaten: float
    """The chance of meeting this opponent in the round and winning."""


@dataclass(frozen=True, slots=True)
class TeamOdds:
    """Everything after `title` is counted only when asked for."""

    team_id: int
    playoffs: float
    bye: float
    title: float
    wins: tuple[tuple[float, float], ...] = ()
    """Each regular-season win total the team can finish on, with its chance. A
    tie counts half a win."""

    points_for: float = 0.0
    """Expected regular-season points, decided matchups included."""

    finish: tuple[float, ...] = ()
    """The chance of each place the seeding can give, first place first."""

    advanced: tuple[float, ...] = ()
    """The chance of coming through each playoff round, by a bye or a win. The
    last is the title."""

    opponents: tuple[tuple[PlayoffOpponent, ...], ...] = ()
    """For each playoff round, every opponent the team can meet in it."""


@dataclass(frozen=True, slots=True)
class SeasonOdds:
    runs: int
    """The seasons played out, fewer than asked for where the deadline came
    first."""

    seed: int
    teams: tuple[TeamOdds, ...]
    """In team id order."""


@dataclass(frozen=True, slots=True)
class SeasonComparison:
    """Two seasons played out on the same runs, each run's luck the same in
    both."""

    runs: int
    seed: int
    first: tuple[TeamOdds, ...]
    second: tuple[TeamOdds, ...]
    errors: tuple[TeamOdds, ...]
    """The sampling error of each change from `second` to `first`, laid out as
    they are. A win total or an opponent only one of them reaches is in all
    three, with no chance in the other."""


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


def _margin_luck(
    one: TeamScore, other: TeamScore, one_luck: float, other_luck: float
) -> float:
    """Where the margin between two sides falls among the margins their luck
    could give, from 0 to 1, so a set chance is met by this run's own draws."""
    spread = _combined_spread(one, other)
    if spread == 0.0:
        return _NORMAL.cdf((one_luck - other_luck) / sqrt(2.0))
    return _NORMAL.cdf((one.spread * one_luck - other.spread * other_luck) / spread)


def _wins(chance: float, margin_luck: float) -> bool:
    """A chance of 1 always wins and 0 never does, even where `margin_luck` is
    exactly 0 or 1."""
    return chance > 0.0 and margin_luck >= 1.0 - chance


def _inside(share: float) -> float:
    """`share` kept strictly between 0 and 1, where a quantile exists."""
    return min(max(share, nextafter(0.0, 1.0)), nextafter(1.0, 0.0))


def _set_result(
    home: TeamScore,
    away: TeamScore,
    home_luck: float,
    away_luck: float,
    home_chance: float,
) -> tuple[float, float, float]:
    """Both sides' points and the home side's share of the win, the home side
    winning at `home_chance`.

    The margin is placed on the side of zero the result calls for, as deep into
    it as its luck sits within the set chance. What the margin leaves undecided
    in the two scores is kept as drawn, since for independent normal scores it
    does not depend on the margin.
    """
    luck = _margin_luck(home, away, home_luck, away_luck)
    home_wins = _wins(home_chance, luck)
    home_variance = home.spread * home.spread
    away_variance = away.spread * away.spread
    variance = home_variance + away_variance
    home_points = home.mean + home.spread * home_luck
    away_points = away.mean + away.spread * away_luck
    if variance == 0.0:
        return home_points, away_points, 1.0 if home_wins else 0.0
    spread = sqrt(variance)
    centre = home.mean - away.mean
    if home_wins:
        # Counted from the top, so a long-odds win keeps the precision the
        # tail it lands in needs.
        depth = (luck - (1.0 - home_chance)) / home_chance
        top = (1.0 - depth) * _NORMAL.cdf(centre / spread)
        margin = centre - spread * _NORMAL.inv_cdf(_inside(top))
    else:
        bottom = luck / (1.0 - home_chance) * _NORMAL.cdf(-centre / spread)
        margin = centre + spread * _NORMAL.inv_cdf(_inside(bottom))
    kept = away_variance * home_points + home_variance * away_points
    home_points = (kept + home_variance * margin) / variance
    return home_points, home_points - margin, 1.0 if home_wins else 0.0


def _bracket_order(size: int) -> list[int]:
    """Seed numbers in bracket position, so neighbours meet first and the top
    two seeds can only meet in the final."""
    order = [1]
    while len(order) < size:
        span = 2 * len(order) + 1
        order = [seed for top in order for seed in (top, span - top)]
    return order


@dataclass(frozen=True, slots=True)
class _Run:
    """One simulated season. Wins and points are by team position."""

    seeds: list[int]
    wins: Sequence[float]
    points_for: Sequence[float]
    rounds: list[list[tuple[int | None, int | None, int | None]]]
    champion: int


class _Simulation:
    def __init__(self, season: Season, *, seed: int) -> None:
        self._season = season
        self._seed = seed
        self.teams = sorted(season.divisions)
        self.index = {team: position for position, team in enumerate(self.teams)}
        team_count = len(self.teams)
        if not 1 <= season.playoff_teams <= team_count:
            raise ValueError(
                f"a playoff field of {season.playoff_teams} from {team_count} teams"
            )
        if season.tiebreaker not in TIEBREAKERS:
            raise ValueError(f"'{season.tiebreaker}' is not a seeding tiebreaker")
        self.playoff_teams = season.playoff_teams
        self.byes = bye_count(season.playoff_teams)
        size = season.playoff_teams + self.byes
        self.rounds = size.bit_length() - 1
        if len(season.playoff_periods) != self.rounds:
            raise ValueError(
                f"a bracket of {season.playoff_teams} teams plays {self.rounds}"
                f" rounds, and the league has {len(season.playoff_periods)} playoff"
                " periods"
            )
        self._order = _bracket_order(size)
        periods = sorted(
            {fixture.period for fixture in season.to_play} | set(season.playoff_periods)
        )
        self._period_index = {period: index for index, period in enumerate(periods)}
        self._draw_count = len(periods) * team_count
        self.layout = (tuple(self.teams), tuple(periods))
        """What a run's draws are laid out by, which two seasons share where
        each run's luck is the same in both."""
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
                set_chance(season, fixture.period, fixture.home, fixture.away),
            )
            for fixture in season.to_play
            for home, away in [(self.index[fixture.home], self.index[fixture.away])]
        ]
        self.consulted: set[tuple[int, int]] = set()
        """The set playoff chances some run has played a matchup with."""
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
            home, away = self.index[meeting.home], self.index[meeting.away]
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
            home, away = self.index[result.home], self.index[result.away]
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
        return self._period_index[period] * len(self.teams) + self.index[team]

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

    def run(self, run: int) -> _Run:
        luck, coins = self._draws(run)
        seeds = self._season.seeds
        table = self._base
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
                chance,
            ) in self._fixtures:
                if chance is not None:
                    home_points, away_points, share = _set_result(
                        home_score, away_score, luck[home_draw], luck[away_draw], chance
                    )
                else:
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
        champion, rounds = self._playoffs(seeds, luck)
        return _Run(list(seeds), table.wins, table.points_for, rounds, champion)

    def _playoffs(
        self, seeds: Sequence[int], luck: Sequence[float]
    ) -> tuple[int, list[list[tuple[int | None, int | None, int | None]]]]:
        """The champion, and each round's pairings with who came through each."""
        field = self._season.playoff_teams
        rank = {team: position for position, team in enumerate(seeds[:field])}
        alive: list[int | None] = [
            seeds[number - 1] if number <= field else None for number in self._order
        ]
        pairs: list[tuple[int | None, int | None]]
        rounds = []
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
            played = [
                (one, other, self._advance(period, one, other, rank, luck))
                for one, other in pairs
            ]
            rounds.append(played)
            alive = [winner for _, _, winner in played]
        (champion,) = alive
        # Every empty bracket slot is drawn against a seed, so a round never
        # pairs two of them.
        assert champion is not None
        return champion, rounds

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
        chances = self._season.chances
        chance = set_chance(self._season, period, one, other) if chances else None
        if chance is not None:
            self.consulted |= {(period, one), (period, other)} & chances.keys()
            margin_luck = _margin_luck(
                self._team_score(period, one),
                self._team_score(period, other),
                luck[self._draw(period, one)],
                luck[self._draw(period, other)],
            )
            return one if _wins(chance, margin_luck) else other
        one_points = self._score(luck, period, one)
        other_points = self._score(luck, period, other)
        if one_points == other_points:
            return higher
        return one if one_points > other_points else other


class _Tally:
    """What the runs played so far count, by team position."""

    def __init__(self, simulation: _Simulation, *, detail: bool) -> None:
        self._simulation = simulation
        self._detail = detail
        count = len(simulation.teams)
        rounds = range(simulation.rounds)
        self.runs = 0
        self.places = [[0] * count for _ in range(count)]
        self.titles = [0] * count
        self.wins: list[Counter[float]] = [Counter() for _ in range(count)]
        self.points = [0.0] * count
        self.advanced = [[0] * len(rounds) for _ in range(count)]
        self.met: list[list[Counter[int]]] = [
            [Counter() for _ in rounds] for _ in range(count)
        ]
        self.beaten: list[list[Counter[int]]] = [
            [Counter() for _ in rounds] for _ in range(count)
        ]

    def add(self, outcome: _Run) -> None:
        index = self._simulation.index
        self.runs += 1
        for place, team in enumerate(outcome.seeds):
            self.places[index[team]][place] += 1
        self.titles[index[outcome.champion]] += 1
        if not self._detail:
            return
        for position, total in enumerate(outcome.wins):
            self.wins[position][total] += 1
            self.points[position] += outcome.points_for[position]
        for round_index, played in enumerate(outcome.rounds):
            for one, other, winner in played:
                if winner is not None:
                    self.advanced[index[winner]][round_index] += 1
                if one is None or other is None:
                    continue
                for team, opponent in ((one, other), (other, one)):
                    self.met[index[team]][round_index][opponent] += 1
                    if winner == team:
                        self.beaten[index[team]][round_index][opponent] += 1

    def playoffs(self, position: int) -> int:
        return sum(self.places[position][: self._simulation.playoff_teams])

    def byes(self, position: int) -> int:
        return sum(self.places[position][: self._simulation.byes])

    def odds(self, alongside: "_Tally | None" = None) -> tuple[TeamOdds, ...]:
        """Each team's share of the runs, with every win total and opponent
        `alongside` reaches too."""
        runs = self.runs
        both = alongside or self
        return tuple(
            replace(
                summary,
                wins=tuple(
                    (total, self.wins[position][total] / runs)
                    for total in sorted(self.wins[position] | both.wins[position])
                ),
                points_for=self.points[position] / runs,
                finish=tuple(count / runs for count in self.places[position]),
                advanced=tuple(count / runs for count in self.advanced[position]),
                opponents=tuple(
                    tuple(
                        PlayoffOpponent(
                            team_id=opponent,
                            met=met[opponent] / runs,
                            beaten=self.beaten[position][round_index][opponent] / runs,
                        )
                        for opponent in sorted(met | both.met[position][round_index])
                    )
                    for round_index, met in enumerate(self.met[position])
                ),
            )
            if self._detail
            else summary
            for position, team in enumerate(self._simulation.teams)
            for summary in [
                TeamOdds(
                    team_id=team,
                    playoffs=self.playoffs(position) / runs,
                    bye=self.byes(position) / runs,
                    title=self.titles[position] / runs,
                )
            ]
        )


class _Gaps:
    """For each count two tallies keep, the sum over the runs of the squared
    difference between the two seasons' values in the same run, which the
    error of the change between them comes from."""

    def __init__(self, simulation: _Simulation, *, detail: bool) -> None:
        self._simulation = simulation
        self._detail = detail
        count = len(simulation.teams)
        rounds = range(simulation.rounds)
        self.places = [[0] * count for _ in range(count)]
        self.playoffs = [0] * count
        self.byes = [0] * count
        self.titles = [0] * count
        self.wins: list[Counter[float]] = [Counter() for _ in range(count)]
        self.points = [0.0] * count
        self.advanced = [[0] * len(rounds) for _ in range(count)]
        self.met: list[list[Counter[int]]] = [
            [Counter() for _ in rounds] for _ in range(count)
        ]
        self.beaten: list[list[Counter[int]]] = [
            [Counter() for _ in rounds] for _ in range(count)
        ]

    def add(self, one: _Run, other: _Run) -> None:
        simulation = self._simulation
        places = [
            {team: place for place, team in enumerate(outcome.seeds)}
            for outcome in (one, other)
        ]
        for team, position in simulation.index.items():
            first, second = places[0][team], places[1][team]
            if first != second:
                self.places[position][first] += 1
                self.places[position][second] += 1
            field = simulation.playoff_teams
            self.playoffs[position] += (first < field) != (second < field)
            self.byes[position] += (first < simulation.byes) != (
                second < simulation.byes
            )
            self.titles[position] += (one.champion == team) != (other.champion == team)
        if not self._detail:
            return
        for position in range(len(simulation.teams)):
            first_wins, second_wins = one.wins[position], other.wins[position]
            if first_wins != second_wins:
                self.wins[position][first_wins] += 1
                self.wins[position][second_wins] += 1
            gap = one.points_for[position] - other.points_for[position]
            self.points[position] += gap * gap
        for round_index, (first_round, second_round) in enumerate(
            zip(one.rounds, other.rounds, strict=True)
        ):
            first_paths, second_paths = _Round.of(first_round), _Round.of(second_round)
            for team, position in simulation.index.items():
                self.advanced[position][round_index] += (
                    team in first_paths.advanced
                ) != (team in second_paths.advanced)
                for counts, first_met, second_met in (
                    (self.met, first_paths.met, second_paths.met),
                    (self.beaten, first_paths.beaten, second_paths.beaten),
                ):
                    opponents = (first_met.get(team), second_met.get(team))
                    if opponents[0] != opponents[1]:
                        for opponent in opponents:
                            if opponent is not None:
                                counts[position][round_index][opponent] += 1

    def errors(self, one: _Tally, other: _Tally) -> tuple[TeamOdds, ...]:
        """The error of each change from `one` to `other`'s figure, laid out
        as their odds are."""
        runs = one.runs

        def error(first: float, second: float, squares: float) -> float:
            change = (first - second) / runs
            return sqrt(max(squares / runs - change * change, 0.0) / runs)

        return tuple(
            replace(
                summary,
                wins=tuple(
                    (
                        total,
                        error(
                            one.wins[position][total],
                            other.wins[position][total],
                            self.wins[position][total],
                        ),
                    )
                    for total in sorted(one.wins[position] | other.wins[position])
                ),
                points_for=error(
                    one.points[position],
                    other.points[position],
                    self.points[position],
                ),
                finish=tuple(
                    error(first, second, squares)
                    for first, second, squares in zip(
                        one.places[position],
                        other.places[position],
                        self.places[position],
                        strict=True,
                    )
                ),
                advanced=tuple(
                    error(first, second, squares)
                    for first, second, squares in zip(
                        one.advanced[position],
                        other.advanced[position],
                        self.advanced[position],
                        strict=True,
                    )
                ),
                opponents=tuple(
                    tuple(
                        PlayoffOpponent(
                            team_id=opponent,
                            met=error(
                                one.met[position][round_index][opponent],
                                other.met[position][round_index][opponent],
                                self.met[position][round_index][opponent],
                            ),
                            beaten=error(
                                one.beaten[position][round_index][opponent],
                                other.beaten[position][round_index][opponent],
                                self.beaten[position][round_index][opponent],
                            ),
                        )
                        for opponent in sorted(
                            one.met[position][round_index]
                            | other.met[position][round_index]
                        )
                    )
                    for round_index in range(self._simulation.rounds)
                ),
            )
            if self._detail
            else summary
            for position, team in enumerate(self._simulation.teams)
            for summary in [
                TeamOdds(
                    team_id=team,
                    playoffs=error(
                        one.playoffs(position),
                        other.playoffs(position),
                        self.playoffs[position],
                    ),
                    bye=error(
                        one.byes(position), other.byes(position), self.byes[position]
                    ),
                    title=error(
                        one.titles[position],
                        other.titles[position],
                        self.titles[position],
                    ),
                )
            ]
        )


@dataclass(frozen=True, slots=True)
class _Round:
    """Who came through one playoff round of a run, whom each team met in it,
    and whom each team met and beat."""

    advanced: set[int]
    met: dict[int, int]
    beaten: dict[int, int]

    @classmethod
    def of(
        cls, played: Sequence[tuple[int | None, int | None, int | None]]
    ) -> "_Round":
        met: dict[int, int] = {}
        beaten: dict[int, int] = {}
        for one, other, winner in played:
            if one is None or other is None:
                continue
            for team, opponent in ((one, other), (other, one)):
                met[team] = opponent
                if winner == team:
                    beaten[team] = opponent
        return cls(
            advanced={winner for _, _, winner in played if winner is not None},
            met=met,
            beaten=beaten,
        )


def _refuse_unreached(season: Season, simulation: _Simulation, runs: int) -> None:
    """A set playoff chance no run played a matchup with would change nothing,
    so it is refused rather than answered."""
    unreached = sorted(
        key
        for key in season.chances
        if key[0] in season.playoff_periods and key not in simulation.consulted
    )
    if unreached:
        period, team = unreached[0]
        raise ValueError(
            f"team {team} plays no matchup in matchup period {period} in any of"
            f" the {runs} seasons played out"
        )


def season_odds(
    season: Season,
    *,
    runs: int,
    seed: int,
    detail: bool = False,
    deadline: float | None = None,
) -> SeasonOdds:
    """Play the rest of the season out `runs` times from `seed`.

    The same season, run count and seed always give the same odds, and a run
    plays the same season whatever the count, so more runs only add to the
    ones before. `detail` also counts each team's win totals, expected points,
    places and playoff path. No run starts after `deadline`, a reading of
    `time.monotonic()`, though the first always does. A season the rules here
    cannot play out, such as a bracket the league's playoff periods do not
    fit, is refused rather than answered.
    """
    if runs < 1:
        raise ValueError("at least one run")
    simulation = _Simulation(season, seed=seed)
    tally = _Tally(simulation, detail=detail)
    for run in range(runs):
        if run and deadline is not None and monotonic() >= deadline:
            break
        tally.add(simulation.run(run))
    _refuse_unreached(season, simulation, tally.runs)
    return SeasonOdds(runs=tally.runs, seed=seed, teams=tally.odds())


def compare_seasons(
    first: Season,
    second: Season,
    *,
    runs: int,
    seed: int,
    detail: bool = False,
    deadline: float | None = None,
) -> SeasonComparison:
    """Play two versions of one league's season out on the same runs, as
    `season_odds` plays one, so the change between them is mostly the change
    itself rather than luck, and give each change's error. Seasons that are
    not the same league's are refused."""
    if runs < 1:
        raise ValueError("at least one run")
    simulations = (_Simulation(first, seed=seed), _Simulation(second, seed=seed))
    if simulations[0].layout != simulations[1].layout:
        raise ValueError("the two seasons are not played by the same teams and periods")
    tallies = tuple(_Tally(simulation, detail=detail) for simulation in simulations)
    gaps = _Gaps(simulations[0], detail=detail)
    for run in range(runs):
        if run and deadline is not None and monotonic() >= deadline:
            break
        outcomes = [simulation.run(run) for simulation in simulations]
        for tally, outcome in zip(tallies, outcomes, strict=True):
            tally.add(outcome)
        gaps.add(*outcomes)
    played = tallies[0].runs
    for season, simulation in zip((first, second), simulations, strict=True):
        _refuse_unreached(season, simulation, played)
    return SeasonComparison(
        runs=played,
        seed=seed,
        first=tallies[0].odds(tallies[1]),
        second=tallies[1].odds(tallies[0]),
        errors=gaps.errors(*tallies),
    )
