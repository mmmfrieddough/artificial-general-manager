"""An effect that takes in anything but its own play still looks like one."""

from dataclasses import replace
from statistics import NormalDist
from typing import Any

import numpy as np
import pytest
from fantasy_data.live_starts import LiveStart
from fantasy_engine.nfl_model import Opportunity, Snapshot, State
from fantasy_reference.play_effects import Counted, Game, PlayEffects, swings

HOME = 1
RNG = np.random.default_rng(0)
OTHERS = RNG.normal(-3, 12, 10_000)


def start(plays: int, *, points: int = 0, hurt: int | None = None) -> LiveStart:
    """A game some plays in, whose score or stats came to `points`. One hurt missed
    its last down."""
    down = Opportunity(1, runner=12, missing=frozenset({hurt} if hurt else ()))
    snapshot = Snapshot(
        key="101",
        sides=({12: {}}, {}),
        positions={12: 2},
        state=State(1800 - plays, points, 50, 1, 10, 3, 3),
        offense=0,
        score=(points, 0),
        recorded=({}, {}),
        injuries={} if hurt is None else {hurt: 0},
        opportunities=((down,), ()),
    )
    return LiveStart(
        snapshot,
        clock=f"Q3 {plays}",
        last_play=f"play {plays}",
        plays=(*range(plays),),
        played=(plays, points),
    )


def game(
    stood: LiveStart, mean: float, *, given: object = "poll", runs: int = 2_000
) -> Game:
    """Its runs are spread as evenly as they can be, in no order."""
    spread = NormalDist(mean, 6)
    margins = np.array([spread.inv_cdf((n + 0.5) / runs) for n in range(runs)])
    RNG.shuffle(margins)
    return Game(stood, given, {HOME: margins}, runs)


def counted(*games: Game, rest: np.ndarray = OTHERS) -> Counted:
    return Counted(dict(enumerate(games)), {HOME: rest}, len(rest), {HOME: 0.5})


def chance(one: Counted) -> float:
    draws = [
        np.random.default_rng(9).choice(g.margins[HOME], 10**6)
        for g in one.games.values()
    ]
    rest = np.random.default_rng(8).choice(one.rest[HOME], 10**6)
    return float(np.mean(sum(draws, rest) > 0))


def spread(one: Counted, home: int) -> float:
    return swings(one, home)[0]


def shown(effects: PlayEffects, one: Counted, game_id: int = 0) -> Any:
    effects.show(one)
    return effects.of(game_id)


def test_an_effect_is_the_change_its_own_game_made() -> None:
    effects = PlayEffects()
    still, scored = game(start(3), 0), game(start(4, points=7), 6)
    quiet, against = game(start(8), 0), game(start(9), -4)
    before = counted(still, quiet)
    assert shown(effects, before)["effects"] == {}
    # Both games had a play, and the rest of the week was read again.
    shown(effects, counted(scored, against, rest=OTHERS + 5))
    own = effects.of(0)["effects"][HOME], effects.of(1)["effects"][HOME]
    alone = counted(scored, quiet), counted(still, against)
    for effect, after in zip(own, alone, strict=True):
        assert effect == pytest.approx(chance(after) - chance(before), abs=0.01)
    assert own[0] > 0 > own[1]


def test_every_play_is_found_and_only_a_clear_one_told() -> None:
    effects = PlayEffects()
    shown(effects, counted(game(start(3), 0)))
    big = shown(effects, counted(game(start(4), 6)))
    assert big["found"] == {HOME: [big["effects"][HOME], True]}
    ordinary = shown(effects, counted(game(start(5), 6.1)))
    (effect, told) = ordinary["found"][HOME]
    assert (ordinary["effects"], told) == ({}, False)
    assert 0 < abs(effect) < 0.02


def test_a_play_says_whose_points_it_changed() -> None:
    effects = PlayEffects()

    def stood(plays: int, runner: float, other: float, *, given: str = "poll") -> Game:
        points = {12: (runner, 0.01), 13: (other, 0.01)}
        return replace(game(start(plays), 0, given=given), points=points)

    shown(effects, counted(stood(3, 10, 8)))
    assert shown(effects, counted(stood(4, 13, 8.3)))["changes"] == {12: 3.0}
    # As close as the runs can tell, so the number holds still.
    assert shown(effects, counted(stood(4, 13.2, 8.3)))["changes"] == {12: 3.0}
    # New projections are no part of the play, and the next one starts from them.
    after = counted(stood(4, 20, 8, given="next poll"))
    assert shown(effects, after)["changes"] == {12: 3.0}
    fumbled = counted(stood(5, 18, 8, given="next poll"))
    assert shown(effects, fumbled)["changes"] == {12: -2.0}


def test_a_play_is_counted_from_before_its_first_piece() -> None:
    effects = PlayEffects()
    before = counted(game(start(3), 0))
    shown(effects, before)
    first = shown(effects, counted(game(start(4), 2)))["effects"][HOME]
    whole = counted(game(start(4, points=7), 6))
    assert shown(effects, whole)["effects"][HOME] > first + 0.05
    assert effects.of(0)["effects"][HOME] == pytest.approx(
        chance(whole) - chance(before), abs=0.01
    )


def test_an_effect_too_small_to_matter_has_no_number() -> None:
    effects = PlayEffects()
    still = counted(game(start(3), 0, runs=100_000))
    shown(effects, still)
    small = shown(effects, counted(game(start(4), 0.12, runs=100_000)))
    assert effects._plays[0].found[HOME][0] == pytest.approx(0.0036, abs=0.0005)
    assert small["effects"] == {}


def test_a_number_holds_still_until_it_is_wrong() -> None:
    effects = PlayEffects()
    shown(effects, counted(game(start(3), 0)))
    first = shown(effects, counted(game(start(4), 2, runs=1_000)))["effects"]
    near = game(start(4, points=1), 2.2, runs=2_000)
    assert shown(effects, counted(near))["effects"] == first
    far = shown(effects, counted(game(start(4, points=2), 4, runs=2_000)))["effects"]
    assert far[HOME] > first[HOME] + 0.04


def test_a_number_outlasts_too_few_runs_to_tell_unless_they_speak_against_it() -> None:
    effects = PlayEffects()
    shown(effects, counted(game(start(3), 0)))
    own = shown(effects, counted(game(start(4), 0.9, runs=10_000)))["effects"]
    assert own[HOME] == pytest.approx(0.027, abs=0.005)
    few = game(start(4, points=1), 0.8, runs=200)
    assert shown(effects, counted(few))["effects"] == own
    # As many runs as gave it say it is none.
    none = game(start(4, points=1), 0, runs=10_000)
    assert shown(effects, counted(none))["effects"] == {}

    shown(effects, counted(game(start(5), 0.9 + 6, runs=10_000)))
    overturned = game(start(5, points=1), 0, runs=200)
    assert shown(effects, counted(overturned))["effects"] == {}


def test_plays_first_shown_together_share_an_effect() -> None:
    effects = PlayEffects()
    shown(effects, counted(game(start(3), 0)))
    found = shown(effects, counted(game(start(5), 6)))
    assert (found["plays"], list(found["effects"])) == (2, [HOME])


@pytest.mark.parametrize("changed", ["report", "projections"])
def test_nothing_else_that_changes_a_game_counts_in_a_play(changed: str) -> None:
    effects = PlayEffects()
    shown(effects, counted(game(start(3), 0)))
    own = shown(effects, counted(game(start(4), 6)))["effects"]
    hurt = 12 if changed == "report" else None
    given = "poll" if changed == "report" else "next poll"
    lost = game(start(4, hurt=hurt), -6, given=given)
    # The clock ran on before the game was read again.
    lost = replace(lost, start=replace(lost.start, running=True))
    assert shown(effects, counted(lost))["effects"] == own
    # A stat line the play was still owed adds to it from there.
    late = game(start(4, points=1, hurt=hurt), -3, given=given)
    assert shown(effects, counted(late))["effects"][HOME] > own[HOME] + 0.05


def test_a_play_that_comes_with_new_projections_has_no_number() -> None:
    effects = PlayEffects()
    shown(effects, counted(game(start(3), 0)))
    assert shown(effects, counted(game(start(4), 6, given="next")))["effects"] == {}
    late = game(start(4, points=7), 9, given="next")
    assert shown(effects, counted(late))["effects"] == {}
    assert shown(effects, counted(game(start(5), 0, given="next")))["effects"]


def test_an_injury_report_that_comes_with_a_play_counts_in_it() -> None:
    effects = PlayEffects()
    shown(effects, counted(game(start(3), 0)))
    lost = game(start(4, hurt=12), -6)
    assert shown(effects, counted(lost))["effects"][HOME] < -0.1


def test_a_play_taken_back_has_no_number() -> None:
    effects = PlayEffects()
    shown(effects, counted(game(start(3), 0)))
    assert shown(effects, counted(game(start(4), 6)))["effects"]
    found = shown(effects, counted(game(start(3), 0)))
    assert (found["effects"], found["found"]) == ({}, {})


def test_the_error_is_how_far_separate_runs_land_apart() -> None:
    draws = np.random.default_rng(2)

    def sample() -> Counted:
        live = Game(start(3), "", {HOME: draws.normal(2, 9, 500)}, 500)
        over = Game(start(9), "", {HOME: np.full(500, 4.0)}, 500)
        return counted(live, over, rest=draws.normal(-3, 12, 4_000))

    one = [sample() for _ in range(300)]
    # Every run of the live game beside every run of the rest, as the odds are.
    won = [
        np.mean(
            np.searchsorted(np.sort(c.games[0].margins[HOME]), -c.rest[HOME] - 4) / 500
        )
        for c in one
    ]
    stated = [spread(c, HOME) for c in one]
    assert np.mean(stated) == pytest.approx(1.96 * np.std(won), rel=0.15)
    assert spread(counted(one[0].games[1], rest=np.zeros(1)), HOME) == 0


def test_a_chance_that_is_only_nearly_certain_still_has_an_spread() -> None:
    margins = np.full(10_000, -9.0)
    margins[-5:] = 9
    last = Game(start(3), "", {HOME: margins}, len(margins))
    assert spread(counted(last, rest=np.zeros(1)), HOME) > 0


def test_a_game_that_is_over_no_longer_moves_the_matchup() -> None:
    over = Game(start(9), "", {HOME: np.full(500, 4.0)}, 500)
    _, moves = swings(counted(game(start(3), 0), over, game(start(3), 0.5)), HOME)
    assert moves.keys() == {0, 2}
    # Each is off by about 4% on this few runs.
    assert moves[0] == pytest.approx(moves[2], rel=0.2)
