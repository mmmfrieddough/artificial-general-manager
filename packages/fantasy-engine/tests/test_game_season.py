"""A single set of NFL draws must explain every lineup and the final bracket."""

from dataclasses import dataclass, field, replace
from typing import Self

import numpy as np
import pytest
from fantasy_engine import (
    Fixture,
    Position,
    Result,
    Season,
    Starter,
    TeamScore,
    Winner,
    season_odds,
)
from fantasy_engine.game_season import (
    GameSeason,
    Lines,
    Scores,
    Week,
    compare_scores,
    draw_scores,
    game_odds,
)
from fantasy_engine.scoring import ScoringRule
from fantasy_engine.season_odds import TIEBREAKERS
from fantasy_engine.uncertain_week import Candidate


@dataclass
class Box:
    lines: Lines


@dataclass
class Game:
    key: str
    recorded: Lines = ({11: {53: 2}}, {})
    absent: frozenset[int] = frozenset()
    draws: list[int] = field(default_factory=list)

    @property
    def positions(self) -> dict[int, int]:
        return {11: 3, 12: 3, 21: 4}

    def without(self, absent: frozenset[int]) -> Self:
        return replace(self, absent=absent)

    def draw(self, run: int, seed: int) -> Box:
        self.draws.append(run)
        catches = 1 + (run + seed) % 3
        if 11 in self.absent:
            return Box(({12: {53: 5}}, {21: {53: catches}}))
        return Box(({11: {53: catches}, 12: {53: 1}}, {21: {53: catches}}))


def plan(sits: float = 0, locked: bool = False) -> GameSeason:
    first = Candidate(11, frozenset({2}), Starter(Position.WR, 10), sits, locked)
    backup = Candidate(12, frozenset({2}), Starter(Position.WR, 5), 0)
    opponent = Candidate(21, frozenset({2}), Starter(Position.TE, 8), 0)
    season = Season(
        {1: 0, 2: 0},
        [],
        [Fixture(1, 1, 2)],
        [2],
        {(period, t): TeamScore(0, 0) for period in (1, 2) for t in (1, 2)},
        2,
        TIEBREAKERS[0],
        False,
    )
    weeks = [
        Week(w, 1 if w <= 2 else 2, {1: [first, backup], 2: [opponent]})
        for w in (1, 2, 3)
    ]
    return GameSeason(season, weeks, {2: 1}, {53: ScoringRule(1, {4: 2})})


def games() -> dict[int, list[Game]]:
    return {i: [Game(str(i))] for i in (1, 2, 3)}


def test_games_are_shared_across_teams_weeks_and_lineup_choices() -> None:
    original = plan()
    bench = replace(
        original,
        weeks=[
            replace(w, rosters={1: w.rosters[1][1:], 2: w.rosters[2]})
            for w in original.weeks
        ],
    )
    forecasts = games()
    a, b = draw_scores([original, bench], forecasts, runs=6, seed=0)
    assert all(g.draws == list(range(6)) for (g,) in forecasts.values())
    assert a.points[1, 1].tolist() == [6, 8, 10] * 2
    assert b.points[1, 1].tolist() == [2] * 6
    assert a.points[1, 2].tolist() == b.points[1, 2].tolist() == [4, 8, 12] * 2
    outcomes = game_odds(a, detail=True)
    assert outcomes.teams[0].wins == ((0, 1 / 3), (0.5, 1 / 3), (1, 1 / 3))
    assert outcomes.teams[0].points_for == 8
    compared = compare_scores(a, b, detail=True)
    assert compared.first[0].title == outcomes.teams[0].title
    assert compared.second[0].title == 0
    assert compared.errors[0].title > 0
    assert compare_scores(a, a, detail=True).errors[0].title == 0


def test_absences_change_both_workload_and_starters_and_survive_slicing() -> None:
    p = plan(0.5)
    (whole,) = draw_scores([p], games(), runs=60, seed=7)
    (part,) = draw_scores([p], games(), runs=41, seed=7, start=19)
    for key, array in whole.points.items():
        np.testing.assert_array_equal(array[19:], part.points[key])
    # The backup gets all five catches only on a run where the starter sits.
    assert set(whole.points[2, 1]) == {3, 4, 5}
    (out,) = draw_scores([plan(1)], games(), runs=3, seed=0)
    (locked,) = draw_scores([plan(1, True)], games(), runs=3, seed=0)
    assert out.points[2, 1].tolist() == [5] * 3
    assert locked.points[2, 1].tolist() == [2] * 3


def test_missing_or_duplicate_games_and_unpaired_runs_are_not_silent() -> None:
    p = plan()
    with pytest.raises(ValueError, match="missing NFL"):
        draw_scores([p], {**games(), 1: []}, runs=1, seed=5)
    with pytest.raises(ValueError, match="duplicate NFL"):
        draw_scores([p], {**games(), 1: [Game("1"), Game("1")]}, runs=1, seed=5)
    with pytest.raises(ValueError, match="availability"):
        draw_scores([p, plan(1)], games(), runs=1, seed=5)
    with pytest.raises(ValueError, match="set matchup"):
        draw_scores(
            [replace(p, season=replace(p.season, chances={(1, 1): 1}))],
            games(),
            runs=1,
            seed=5,
        )
    (a,) = draw_scores([p], games(), runs=3, seed=5)
    with pytest.raises(ValueError, match="same league"):
        compare_scores(a, replace(a, seed=6))


@pytest.mark.parametrize("criterion", TIEBREAKERS)
@pytest.mark.parametrize("reseed", [False, True])
def test_vector_standings_match_scalar_through_divisions_byes_and_ties(
    criterion: str, reseed: bool
) -> None:
    teams = range(1, 9)
    scores = {
        (p, t): TeamScore(float((p * t) % 3), 0) for t in teams for p in range(2, 7)
    }
    season = Season(
        {t: t % 2 for t in teams},
        [Result(1, 1, 2, 5, 5, Winner.AWAY)],
        [Fixture(2, t, t + 1) for t in teams if t % 2]
        + [Fixture(3, t, t + 4) for t in range(1, 5)],
        [4, 5, 6],
        scores,
        6,
        criterion,
        reseed,
    )
    draws = Scores(
        season, range(48), 32, {k: np.full(48, v.mean) for k, v in scores.items()}
    )
    assert game_odds(draws, detail=True) == season_odds(
        season, runs=48, seed=32, detail=True
    )


def test_settled_playoffs_are_preserved_even_without_scores() -> None:
    season = replace(
        plan().season,
        to_play=[],
        seeds=[1, 2],
        playoff_results=[Result(2, 1, 2, 0, 1, Winner.AWAY)],
    )
    result = game_odds(Scores(season, range(1), 0, {}))
    assert result.teams[1].title == 1


def test_equal_points_totals_use_the_next_tiebreaker() -> None:
    season = replace(
        plan().season,
        to_play=[Fixture(1, 1, 2), Fixture(2, 1, 2)],
        playoff_periods=(),
        playoff_teams=1,
    )
    points = {(1, 1): 100.01, (1, 2): 100.0, (2, 1): 100.01, (2, 2): 100.02}
    result = game_odds(
        Scores(season, range(100), 0, {k: np.full(100, v) for k, v in points.items()})
    )
    assert 0 < result.teams[0].title < 1
