"""The touchdown inputs carried from the last read of four later weeks: held
where typed, stepped by ESPN's rules where computed, and what a review types
afresh read from the lines; and links kept between calls only once they can
no longer change."""

from dataclasses import dataclass

import pytest
from fantasy_engine.projection_chain import Chain, Linked, anchor_at, anchored
from fantasy_engine.projection_model import Inputs, Season, State, invert
from fantasy_engine.projection_steps import BEFORE, SETTLED, Pass
from fantasy_engine.projection_update import Game
from projection_league import (
    OVER,
    QB,
    by_the_rules,
    counted_games,
    league,
    player,
    published,
)


@dataclass
class Carried:
    """A season whose computed clubs follow ESPN's rules through the played
    week, a pass after each week's games from the second on, and a review
    after the played week's that types club 1's level afresh and writes
    defence 5."""

    season: Season
    reviewed: Inputs
    over: dict[int, float]
    passes: list[Pass]
    stages: list[tuple[float, State]]
    asked: list[float]

    def state_at(self, at: float, weeks: range) -> State:
        self.asked.append(at)
        lines = next(lines for start, lines in reversed(self.stages) if start <= at)
        return {key: line for key, line in lines.items() if key[1] in weeks}

    def inputs_at(
        self,
        at: float,
        chain: Chain,
        passes: list[Pass] | None = None,
        games: dict[int, dict[int, Game]] | None = None,
    ) -> Inputs | None:
        return Linked(
            self.season,
            counted_games(self.season) if games is None else games,
            self.state_at,
            self.passes if passes is None else passes,
            chain,
        ).inputs_at(at)


def carried(played: int) -> Carried:
    season, inputs = league()
    reviewed = by_the_rules(inputs, played)
    retyped = next(unit for (club, _), unit in reviewed["units"].items() if club == 1)
    level = retyped["a"]
    assert level is not None
    retyped["a"] = level + 0.3
    reviewed["defs"][5]["D"] += 0.1
    over = {week: first + OVER for week, (first, _) in season.kickoffs.items()}
    passes = [
        Pass(over[week] + 3600, over[week] + 3660) for week in range(2, played + 1)
    ]
    review = Pass(over[played] + 86400, over[played] + 86460)
    stages = [
        (p.start, published(season, by_the_rules(inputs, week)))
        for week, p in zip(range(2, played + 1), passes, strict=True)
    ] + [(review.start, published(season, reviewed))]
    return Carried(season, reviewed, over, [*passes, review], stages, [])


def assert_reviewed(found: Inputs | None, reviewed: Inputs) -> None:
    assert found is not None
    for key, unit in reviewed["units"].items():
        assert found["units"][key]["a"] == pytest.approx(unit["a"], abs=1e-9)
        assert found["units"][key]["m"] == pytest.approx(unit["m"], abs=1e-9)
    for club, defence in reviewed["defs"].items():
        assert found["defs"][club]["D"] == pytest.approx(defence["D"], abs=1e-9)


@pytest.mark.parametrize("played", [3, 4, 5])
def test_typed_inputs_hold_computed_ones_follow_the_rules_and_a_review_is_read(
    played: int,
) -> None:
    league_season = carried(played)
    chain = Chain()
    now = league_season.over[played] + 2 * 86400

    assert_reviewed(league_season.inputs_at(now, chain), league_season.reviewed)
    # Anchored just before the first game of the fourth week from the end is
    # over, and carried on from the latest link by a later call.
    assert league_season.asked[0] == league_season.over[3] - BEFORE
    league_season.asked.clear()
    league_season.inputs_at(now + 60.0, chain)
    assert league_season.asked == [now + 60.0]


def test_the_anchor_tracks_the_first_finish_even_when_a_different_game_started_first() -> (
    None
):
    season, _ = league()
    first = season.kickoffs[3][0]
    early = first + 3 * 3600
    for club in (1, season.game[1, 3][0]):
        opponent, side, _ = season.game[club, 3]
        season.game[club, 3] = opponent, side, first + 60
        season.finals[club, 3] = early
    assert anchor_at(season) == early - BEFORE


def test_a_link_taking_in_a_game_the_summaries_lacked_is_not_kept() -> None:
    league_season = carried(4)
    games = counted_games(league_season.season)
    lacking = {club: dict(weeks) for club, weeks in games.items()}
    opponent = lacking[6][3].opponent
    del lacking[6][3], lacking[opponent][3]
    chain = Chain()
    now = league_season.over[4] + 2 * 86400

    league_season.inputs_at(now, chain, games=lacking)

    assert_reviewed(league_season.inputs_at(now, chain), league_season.reviewed)


def test_a_pass_that_may_still_grow_is_not_kept() -> None:
    league_season = carried(3)
    *before, review = league_season.passes
    grown = Pass(review.start, review.end + 300.0)
    chain = Chain()

    # Read once the review looks settled, and again once more of it is seen,
    # from just before it as its lines may still be changing.
    league_season.inputs_at(review.end + SETTLED, chain)
    found = league_season.inputs_at(review.start - BEFORE, chain, [*before, grown])

    assert found is not None


def test_the_anchor_takes_each_clubs_level_from_its_starter() -> None:
    season, inputs = league()
    weeks = range(3, season.last_week + 1)
    lines = published(season, by_the_rules(inputs, 2))
    found = invert(season, {k: v for k, v in lines.items() if k[1] in weeks}, weeks)
    assert found is not None
    starter = found["units"][(1, player(1, QB))]
    # A backup seen in two weeks, whose level and multiplier come from his own
    # rows, listed first as his id is lower.
    found["units"] = {(1, 50): {"weeks_fit": 2, "a": 9.9, "m": 9.9}, **found["units"]}
    first = season.kickoffs[2][0] + OVER + 3600

    club = anchored(found, counted_games(season), first).clubs[1]

    assert (club.a, club.m) == (starter["a"], starter["m"])
