"""Every category a league scores is either counted once over the whole game or
named as one the game model leaves out."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from typing import Self

import pytest
from fantasy_engine import play_by_play
from fantasy_engine.game_season import ScoredBatch
from fantasy_engine.nfl_draws import Lines, draw_nfl
from fantasy_engine.nfl_model import (
    DEFENSE,
    KICKER,
    PASSER,
    RECEIVER,
    RUNNER,
    SUPPLIED,
    field_goal,
    load,
    touchdown,
)
from fantasy_engine.nfl_scoring import uncovered
from fantasy_engine.play_by_play.simulation import BLOCK
from fantasy_engine.projection_model import DST, QB, WR, K
from fantasy_engine.scoring import ScoringRule
from test_nfl_model import matchup

KICKS = {77: ScoringRule(4), 80: ScoringRule(3), 85: ScoringRule(-1)}
TEMPLATE = {**KICKS, 198: ScoringRule(5), 201: ScoringRule(6)}
LEGACY = {**KICKS, 74: ScoringRule(5)}


@dataclass
class Box:
    lines: Lines


@dataclass
class Game:
    """One player, whose remaining line is the run's own."""

    position: int
    rest: list[dict[int, int]]
    recorded: Lines = ({}, {})
    key: str = "game"

    @property
    def positions(self) -> dict[int, int]:
        return {1: self.position}

    def without(self, absent: frozenset[int]) -> Self:
        return self

    def draw(self, run: int, seed: int) -> Box:
        return Box(({1: self.rest[run]}, {}))


def points(game: Game, *leagues: dict[int, ScoringRule]) -> list[list[float]]:
    nfl = draw_nfl({1: [game]}, runs=len(game.rest), seed=0)
    drawn = nfl.weeks[1]["game"]
    return [ScoredBatch(nfl, r).points[drawn][1].tolist() for r in leagues]


def test_field_goals_score_by_distance_under_each_leagues_rules() -> None:
    spots = (39, 40, 49, 50, 59, 60)
    kicks = [dict(field_goal(yards, made)[2]) for made in (1, 0) for yards in spots]
    override = {**TEMPLATE, 198: ScoringRule(0, {K: 7}), 201: ScoringRule(6, {QB: 9})}
    by_yard = {214: ScoringRule(0.1), 218: ScoringRule(1), 203: ScoringRule(-2)}
    template, legacy, named, yards = points(
        Game(K, kicks), TEMPLATE, LEGACY, override, by_yard
    )
    missed = [-1] * 6
    assert template == [3, 4, 4, 5, 5, 6, *missed]
    assert legacy == [3, 4, 4, 5, 5, 5, *missed]
    assert named == [3, 4, 4, 7, 7, 6, *missed]
    assert yards == pytest.approx([6.9, 8, 8.9, 10, 10.9, 12, 0, 0, 0, 0, 0, -2])


def test_a_touchdown_counts_in_every_distance_category_it_reaches() -> None:
    assert dict(touchdown(PASSER, 9)) == {175: 1}
    assert dict(touchdown(RUNNER, 39)) == {182: 1}
    assert dict(touchdown(RECEIVER, 40)) == {45: 1}
    assert dict(touchdown(RECEIVER, 50)) == {45: 1, 46: 1}


def test_a_tier_is_picked_once_from_recorded_and_remaining_together() -> None:
    # ESPN's recorded line already holds the tier its yards reached so far.
    recorded = {3: 290, 8: 11, 0: 30, 1: 20, 2: 10, 15: 1}
    game = Game(
        QB,
        [{3: 9}, {3: 10, 15: 1}, {3: 110, 0: 5, 1: 1}, {3: -291}],
        ({1: recorded}, {}),
    )
    tiers, steps, bonus, incomplete = points(
        game,
        {17: ScoringRule(3), 18: ScoringRule(5)},
        {8: ScoringRule(1)},
        {15: ScoringRule(2)},
        {2: ScoringRule(-1), 13: ScoringRule(-10)},
    )
    assert tiers == [0, 3, 5, 0]
    assert steps == [11, 12, 16, 0]
    assert bonus == [2, 4, 2, 2]
    assert incomplete == [-30, -30, -34, -30]
    assert recorded == {3: 290, 8: 11, 0: 30, 1: 20, 2: 10, 15: 1}

    whole = Game(QB, [{3: 400, 0: 35, 1: 21, 15: 1}])
    rules = {k: ScoringRule(k) for k in (0, 1, 2, 3, 8, 13, 15, 17, 18)}
    assert points(whole, rules)[0][0] == points(game, rules)[0][2]


def test_a_defenses_bands_follow_its_totals_and_none_come_from_missing_ones() -> None:
    rules = {
        stat: ScoringRule(0, {DST: worth})
        for stat, worth in ((89, 5), (91, 3), (92, 1), (128, 4), (129, 2))
    }
    recorded = {120: 13, 91: 1, 127: 90, 128: 1}
    rest = [{}, {120: 4, 127: 10}]
    assert points(Game(DST, rest, ({1: recorded}, {})), rules) == [[7, 3]]
    assert points(Game(DST, [{99: 1}]), rules) == [[0]]


def test_rules_the_model_never_credits_are_named_whatever_the_draws_show() -> None:
    rules = {
        **TEMPLATE,
        53: ScoringRule(1, {QB: 0.5, 2: 0.5, WR: 1, 4: 1.5}),
        99: ScoringRule(0, {DST: 1}),
        18: ScoringRule(3),
        88: ScoringRule(-1),
        97: ScoringRule(0),
        101: ScoringRule(6, {DST: 6}),
        90: ScoringRule(0, {DST: 4}),
        95: ScoringRule(2, {DST: 0}),
        96: ScoringRule(0, {DST: 2, 12: 3}),
        211: ScoringRule(0.5),
    }
    assert uncovered(rules, SUPPLIED) == {
        101: {None, DST},
        90: {DST},
        95: {None},
        96: {12},
        211: {None},
    }
    # A missed extra point is followed and did not happen. A kickoff return is not.
    assert points(Game(K, [{88: 0}]), rules) == [[0]]


def test_the_shipped_model_credits_exactly_what_it_claims_to() -> None:
    seen: defaultdict[int, Counter[int]] = defaultdict(Counter)
    for path in load().bins[None]:
        for play in path.sample.plays:
            for role, _, stats in play.credits:
                seen[role].update(stat for stat, _ in stats)
    offense = seen[PASSER] | seen[RECEIVER] | seen[RUNNER]
    assert offense.keys() == SUPPLIED[QB] == SUPPLIED[WR]
    assert seen[KICKER].keys() == SUPPLIED[K]
    assert seen[DEFENSE].keys() == SUPPLIED[DST]


def test_play_by_play_credits_what_it_claims_to_and_covers_the_bands() -> None:
    snap = matchup()
    returner = {**snap.sides[0][2], 101: 1.0, 102: 1.0}
    snap = replace(snap, sides=({**snap.sides[0], 2: returner}, snap.sides[1]))
    forecast = play_by_play.Forecast(snap, season=2026, week=10)
    seen: defaultdict[int, set[int]] = defaultdict(set)
    draws = draw_nfl({10: [forecast]}, runs=8 * BLOCK, seed=11).weeks[10]["game"]
    for player, line in draws.stats.items():
        seen[draws.positions[player]] |= {k for k, v in line.items() if v.any()}
    claimed = play_by_play.SUPPLIED
    assert seen[QB] | seen[2] | seen[WR] | seen[4] == claimed[QB]
    assert seen[K] == claimed[K]
    assert seen[DST] == claimed[DST] - {209}

    bands = {stat: ScoringRule(0, {DST: 1}) for stat in (89, 92, 121, 125, 128, 136)}
    longer = {15: ScoringRule(2), 114: ScoringRule(0.1)}
    # What ESPN's templates pay beyond the plays every game model credits.
    special = {stat: ScoringRule(0, {DST: 2}) for stat in (97, 206, 209)}
    special |= {stat: ScoringRule(6) for stat in (63, 93, 101, 102)}
    assert uncovered(special, claimed) == {}
    assert uncovered(bands, claimed) == {}
    assert uncovered(bands, SUPPLIED).keys() == bands.keys()
    assert uncovered(longer, claimed).keys() == longer.keys()
    allowed = draws.stats[-16001][120]
    shutout = draws.count(-16001, 89)
    assert shutout is not None
    assert shutout.tolist() == (allowed == 0).tolist()
