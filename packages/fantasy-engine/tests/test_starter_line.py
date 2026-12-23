"""A line drawn at the wrong player, or a week counted that the player will not
play, still leaves every player with a plausible figure, and the order they
come out in is wrong without anything looking it.
"""

import pytest
from fantasy_engine import (
    LineCandidate,
    Position,
    ProjectedWeek,
    season_value,
    starter_lines,
)

RB_SLOT, WR_SLOT, FLEX_SLOT, BENCH_SLOT = 2, 4, 23, 20
BACK = frozenset({RB_SLOT, FLEX_SLOT, BENCH_SLOT})
RECEIVER = frozenset({WR_SLOT, FLEX_SLOT, BENCH_SLOT})


def back(points: float) -> LineCandidate:
    return LineCandidate(position=Position.RB, slots=BACK, projection=points)


def receiver(points: float) -> LineCandidate:
    return LineCandidate(position=Position.WR, slots=RECEIVER, projection=points)


def test_the_line_is_the_last_player_every_team_starts_flex_included() -> None:
    # Two teams each start a back, a receiver and a flex. The flex goes to the
    # best player left once the backs' and receivers' own slots are full, so
    # the back line sits at the third back, who starts only in a flex.
    pool = [back(20.0), back(18.0), back(15.0), back(10.0)]
    pool += [receiver(17.0), receiver(16.0), receiver(12.0), receiver(9.0)]

    lines = starter_lines(pool, seats={RB_SLOT: 1, WR_SLOT: 1, FLEX_SLOT: 1}, teams=2)

    assert lines == {Position.RB: 15.0, Position.WR: 12.0}


def test_a_starter_is_reseated_where_two_flex_slots_overlap() -> None:
    # One flex takes a back or a receiver and the other a receiver or a tight
    # end. Filling them in turn seats the second receiver where only he and
    # the tight ends fit, and starts a back ten points worse than the second
    # tight end.
    def player(position: Position, slots: set[int], points: float) -> LineCandidate:
        return LineCandidate(
            position=position, slots=frozenset(slots), projection=points
        )

    rb_wr, wr_te, te = 3, 5, 6
    pool = [player(Position.RB, {RB_SLOT, rb_wr}, p) for p in (20.0, 10.0, 5.0)]
    pool += [player(Position.WR, {rb_wr, WR_SLOT, wr_te}, p) for p in (19.0, 18.0)]
    pool += [player(Position.TE, {wr_te, te}, p) for p in (17.0, 16.0)]

    lines = starter_lines(
        pool, seats={RB_SLOT: 1, rb_wr: 1, WR_SLOT: 1, wr_te: 1, te: 1}, teams=1
    )

    assert lines == {Position.RB: 20.0, Position.WR: 18.0, Position.TE: 16.0}


def test_the_line_does_not_depend_on_the_order_players_arrive_in() -> None:
    pool = [back(points) for points in (9.0, 14.0, 11.0, 20.0)]

    forward = starter_lines(pool, seats={RB_SLOT: 1}, teams=3)
    backward = starter_lines(reversed(pool), seats={RB_SLOT: 1}, teams=3)

    assert forward == backward == {Position.RB: 11.0}


def test_a_position_nobody_starts_has_no_line_rather_than_a_zero_one() -> None:
    lines = starter_lines([back(12.0), receiver(30.0)], seats={RB_SLOT: 1}, teams=1)

    assert lines == {Position.RB: 12.0}


LINES = {week: {Position.RB: 10.0} for week in range(6, 18)}


def weeks(points: dict[int, float]) -> list[ProjectedWeek]:
    return [ProjectedWeek(scoring_period=w, points=p) for w, p in points.items()]


def test_weeks_missed_cost_their_points_but_not_his_average() -> None:
    injured = season_value(
        Position.RB, weeks({w: 14.0 for w in range(10, 18)}), lines=LINES, misses={}
    )
    healthy = season_value(
        Position.RB, weeks({w: 9.0 for w in range(6, 18)}), lines=LINES, misses={}
    )

    assert (injured.games, injured.per_game, injured.line_gap) == (8, 14.0, 4.0)
    assert injured.points_above_line == 32.0
    assert (healthy.games, healthy.per_game, healthy.line_gap) == (12, 9.0, -1.0)
    assert healthy.points_above_line == 0.0


def test_only_the_weeks_above_the_line_add_points_above_it() -> None:
    # A fill-in starts while the starter is out and sits behind him after,
    # which an average of the two would describe as neither.
    fill_in = season_value(
        Position.RB, weeks({6: 13.0, 7: 12.0, 8: 4.0, 9: 4.0}), lines=LINES, misses={}
    )

    assert fill_in.points_above_line == 5.0
    assert fill_in.per_game == pytest.approx(8.25)


def test_a_token_projection_is_a_week_he_is_not_expected_to_play() -> None:
    value = season_value(
        Position.WR, weeks({7: 0.04, 9: 11.8, 10: 12.1, 11: 10.0}), lines={}, misses={}
    )

    assert value.games == 3
    assert value.per_game == pytest.approx(11.3)


def test_a_player_projected_low_every_week_keeps_his_weeks() -> None:
    value = season_value(
        Position.RB, weeks({6: 0.01, 7: 0.02, 8: 0.01}), lines={}, misses={}
    )

    assert value.games == 3


def test_each_week_above_the_line_counts_for_the_chance_he_plays_it() -> None:
    value = season_value(
        Position.RB,
        weeks({6: 20.0, 7: 20.0}),
        lines={6: {Position.RB: 10.0}, 7: {Position.RB: 10.0}},
        misses={6: 0.5, 7: 0.1},
    )

    assert value.points_above_line == 20.0
    assert value.expected_points_above_line == pytest.approx(14.0)


def test_a_week_espn_pulled_from_a_hurt_player_is_worth_his_chance_of_a_return() -> (
    None
):
    value = season_value(
        Position.RB,
        [],
        lines={9: {Position.RB: 10.0}},
        misses={9: 0.4},
        if_plays={9: 20.0},
    )

    assert (value.games, value.points_above_line) == (0, None)
    assert value.expected_points_above_line == pytest.approx(6.0)


def test_a_week_with_no_line_counts_as_a_game_and_nothing_against_a_line() -> None:
    value = season_value(
        Position.RB,
        weeks({17: 14.0, 18: 30.0}),
        lines={17: {Position.RB: 10.0}},
        misses={},
    )

    assert (value.games, value.per_game) == (2, 22.0)
    assert (value.line_gap, value.points_above_line) == (4.0, 4.0)


def test_no_projected_week_is_unknown_rather_than_worth_nothing() -> None:
    value = season_value(Position.QB, [], lines=LINES, misses={})

    assert value.games == 0
    assert value.per_game is value.line_gap is value.points_above_line is None
