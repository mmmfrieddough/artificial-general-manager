"""Draws kept from an earlier state must never show in a later one's answer, and
a change must not cost the games it did not touch."""

from collections import Counter
from dataclasses import dataclass, replace
from typing import Any, Self

import numpy as np
import pytest
from fantasy_engine import game_season
from fantasy_engine.game_season import ScoredBatch
from fantasy_engine.kept_week import KeptWeek
from fantasy_engine.nfl_draws import Lines
from fantasy_engine.nfl_model import Snapshot, State
from fantasy_engine.play_by_play import Forecast
from fantasy_engine.play_by_play.simulation import BLOCK
from fantasy_engine.scoring import ScoringRule
from test_nfl_model import matchup
from test_nfl_scoring import Box

FOREVER = float("inf")
RULES = {
    3: ScoringRule(0.04),
    24: ScoringRule(0.1),
    42: ScoringRule(0.1),
    53: ScoringRule(0.5),
}


@dataclass
class Game:
    key: str
    catches: int = 1
    out: bool = False

    @property
    def player(self) -> int:
        return int(self.key)

    @property
    def positions(self) -> dict[int, int]:
        return {self.player: 3}

    @property
    def recorded(self) -> Lines:
        return ({}, {})

    def without(self, absent: frozenset[int]) -> Self:
        return replace(self, out=self.player in absent)

    def draw(self, run: int, seed: int) -> Box:
        drawn.append((self.player, self.catches, run))
        caught = 0 if self.out else self.catches + run % 7
        return Box(({self.player: {53: caught}}, {}))


drawn: list[tuple[int, int, int]] = []


@pytest.fixture(autouse=True)
def nothing_drawn() -> None:
    drawn.clear()


def slate(*games: Game) -> dict[str, Game]:
    return {game.key: game for game in games}


def kept() -> KeptWeek[Game]:
    return KeptWeek(9, seed=4, prepare=lambda game: game)


def points(blocks: list[ScoredBatch]) -> dict[int, list[float]]:
    found: dict[int, list[float]] = {}
    for block in blocks:
        for game in block.nfl.weeks[9].values():
            for player, values in block.points[game].items():
                found.setdefault(player, []).extend(values.tolist())
    return found


def afresh(
    games: dict[str, Game], runs: int, sits: dict[int, float] | None = None
) -> dict[int, list[float]]:
    week = kept()
    week.update(games, sits=sits or {}, rules=RULES)
    week.draw(0, runs, deadline=FOREVER)
    return points(list(week.ready(0)))


def test_a_change_redraws_its_own_game_even_when_another_lands_halfway() -> None:
    week = kept()
    before = slate(Game("1"), Game("2"), Game("3"))
    week.update(before, sits={}, rules=RULES)
    week.draw(0, 3 * BLOCK, deadline=FOREVER)
    assert len(drawn) == 9 * BLOCK

    drawn.clear()
    week.update(before | slate(Game("2", 5)), sits={}, rules=RULES)
    assert not list(week.ready(0))
    week.draw(0, 3 * BLOCK, deadline=0)
    assert len(list(week.ready(0))) == 1

    after = before | slate(Game("2", 5), Game("3", 8))
    week.update(after, sits={}, rules=RULES)
    assert not list(week.ready(0))
    week.draw(0, 3 * BLOCK, deadline=FOREVER)
    assert Counter((player, catches) for player, catches, _ in drawn) == {
        (2, 5): 3 * BLOCK,
        (3, 8): 3 * BLOCK,
    }
    assert points(list(week.ready(0))) == afresh(after, 3 * BLOCK)


def test_a_changed_chance_of_sitting_redraws_only_his_game() -> None:
    week = kept()
    games = slate(Game("1"), Game("2"))
    week.update(games, sits={1: 0.5}, rules=RULES)
    week.draw(0, BLOCK, deadline=FOREVER)
    drawn.clear()
    week.update(games, sits={1: 0.5, 2: 0.0, 8: 0.3}, rules=RULES)
    assert len(list(week.ready(0))) == 1
    week.update(games, sits={1: 0.9}, rules=RULES)
    week.draw(0, BLOCK, deadline=FOREVER)
    assert {player for player, _, _ in drawn} == {1}
    assert points(list(week.ready(0))) == afresh(games, BLOCK, {1: 0.9})


def test_a_slice_draws_at_least_one_game_and_blocks_fill_in_order() -> None:
    week = kept()
    week.update(slate(Game("1"), Game("2")), sits={}, rules=RULES)
    finished = []
    for _ in range(4):
        week.draw(0, BLOCK + 1, deadline=0)
        finished.append(len(list(week.ready(0))))
    assert finished == [0, 1, 1, 2]
    drawn.clear()
    week.draw(0, BLOCK + 1, deadline=0)
    assert not drawn


def test_a_week_without_a_game_is_refused() -> None:
    with pytest.raises(ValueError, match="no games"):
        kept().update({}, sits={}, rules=RULES)


def test_a_restart_carries_on_from_the_runs_already_counted() -> None:
    games = slate(Game("1"), Game("2"))
    week = kept()
    week.update(games, sits={}, rules=RULES)
    week.draw(2 * BLOCK, 4 * BLOCK, deadline=FOREVER)
    assert min(run for _, _, run in drawn) == 2 * BLOCK
    whole = afresh(games, 4 * BLOCK)
    assert points(list(week.ready(2 * BLOCK))) == {
        player: values[2 * BLOCK :] for player, values in whole.items()
    }
    # The next state counts from the first run, which is still to be drawn.
    assert not list(week.ready(0))
    with pytest.raises(ValueError, match="inside a block"):
        list(week.ready(1))


def test_a_game_with_fewer_runs_repeats_its_own_beside_the_others(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    week = kept()
    before = slate(Game("1"), Game("2"))
    week.update(before, sits={}, rules=RULES)
    week.draw(0, 4 * BLOCK, deadline=FOREVER)
    after = before | slate(Game("2", 5))
    week.update(after, sits={}, rules=RULES)
    week.draw(0, 2 * BLOCK, deadline=FOREVER)
    held = week.held()
    assert held == {"1": 4 * BLOCK, "2": 2 * BLOCK}
    expected = {
        1: afresh(before, 4 * BLOCK)[1],
        2: 2 * afresh(after, 2 * BLOCK)[2],
    }

    # With several games live, scoring the repeats again would hold up the odds.
    def scored_again(*_: Any) -> None:
        raise AssertionError

    monkeypatch.setattr(game_season, "_score_game", scored_again)
    assert points([week.scored(index, held) for index in range(4)]) == expected
    [first, second] = week.scores("2")
    assert [*first[2], *second[2]] == expected[2][: 2 * BLOCK]


def test_the_longest_unchanged_game_is_extended_first() -> None:
    week = kept()
    games = slate(Game("1"), Game("2"), Game("3"))
    week.update(games, sits={}, rules=RULES)
    week.draw(0, BLOCK, deadline=FOREVER)
    for changed in (Game("1", 5), Game("2", 5)):
        games |= slate(changed)
        week.update(games, sits={}, rules=RULES)
        week.draw(0, BLOCK, deadline=FOREVER)
    drawn.clear()
    week.extend(3 * BLOCK, deadline=0)
    assert week.held() == {"1": BLOCK, "2": BLOCK, "3": 2 * BLOCK}
    week.extend(3 * BLOCK, deadline=FOREVER)
    assert list(dict.fromkeys(player for player, _, _ in drawn)) == [3, 1, 2]
    assert set(week.held().values()) == {3 * BLOCK}
    assert points(list(week.ready(0))) == afresh(games, 3 * BLOCK)


def test_new_rules_draw_again_and_a_dropped_game_leaves() -> None:
    week = kept()
    games = slate(Game("1"), Game("2"))
    week.update(games, sits={}, rules=RULES)
    week.draw(0, BLOCK, deadline=FOREVER)
    half = points(list(week.ready(0)))
    week.update(games, sits={}, rules={53: ScoringRule(1)})
    week.draw(0, BLOCK, deadline=FOREVER)
    full = points(list(week.ready(0)))
    assert full == {p: [2 * v for v in values] for p, values in half.items()}
    drawn.clear()
    week.update(slate(Game("1")), sits={}, rules={53: ScoringRule(1)})
    assert points(list(week.ready(0))) == {1: full[1]}
    assert not drawn


def test_play_by_play_games_match_a_fresh_week_after_a_play() -> None:
    def moved(snapshot: Snapshot) -> Snapshot:
        def other(player: int) -> int:
            return player + 100 if player > 0 else player - 100

        home, away = (
            {other(p): line for p, line in side.items()} for side in snapshot.sides
        )
        positions = {other(p): pos for p, pos in snapshot.positions.items()}
        return replace(snapshot, key="other", sides=(home, away), positions=positions)

    def prepare(snapshot: Snapshot) -> Forecast:
        return Forecast(snapshot, season=2026, week=9)

    def arrays(week: KeptWeek[Any]) -> list[Any]:
        return [
            array
            for block in week.ready(0)
            for key in ("game", "other")
            for array in block.points[block.nfl.weeks[9][key]].values()
        ]

    sits = {2: 0.4, 104: 0.5}
    week = KeptWeek(9, seed=4, prepare=prepare)
    before = {"game": matchup(), "other": moved(matchup())}
    week.update(before, sits=sits, rules=RULES)
    week.draw(0, 2 * BLOCK, deadline=FOREVER)
    (untouched, _) = [block.nfl.weeks[9]["other"] for block in week.ready(0)]

    after = {**before, "game": matchup(State(1795, -3, 70, 1, 10, 3, 3))}
    week.update({k: replace(v) for k, v in after.items()}, sits=sits, rules=RULES)
    week.draw(0, 2 * BLOCK, deadline=FOREVER)
    assert next(week.ready(0)).nfl.weeks[9]["other"] is untouched

    fresh = KeptWeek(9, seed=4, prepare=prepare)
    fresh.update(after, sits=sits, rules=RULES)
    fresh.draw(0, 2 * BLOCK, deadline=FOREVER)
    for ours, theirs in zip(arrays(week), arrays(fresh), strict=True):
        np.testing.assert_array_equal(ours, theirs)
