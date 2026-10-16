"""Post-draft readings that would be believed however wrong they came out."""

import pytest
from fantasy_engine import (
    BaselineError,
    BoardCandidate,
    DraftedPick,
    Position,
    RosterPlayer,
    build_deviation_log,
    build_value_board,
    calibrate_baselines,
    rank_rosters,
)
from fantasy_engine.availability import VACANT_SLOT_SHARE

TEAMS = 2
ROUNDS = 3
"""Six picks, so ESPN's top six ranks are the draft the board expects."""

POOL = tuple(
    BoardCandidate(
        player_id=player_id, position=position, expected_points=points, draft_rank=rank
    )
    for player_id, position, points, rank in (
        (101, Position.QB, 300.0, 1),
        (102, Position.RB, 280.0, 2),
        (103, Position.WR, 270.0, 3),
        (104, Position.K, 130.0, 4),
        (105, Position.QB, 220.0, 5),
        (106, Position.RB, 210.0, 6),
        (107, Position.WR, 205.0, 7),
        (108, Position.K, 128.0, 8),
        (109, Position.QB, 180.0, 9),
        (110, Position.RB, 200.0, 10),
        (111, Position.WR, 190.0, 11),
        (112, Position.K, 110.0, 12),
    )
)

BOARD = build_value_board(POOL, teams=TEAMS, rounds=ROUNDS)

OWNER = 1


OWNER_PICKS = (1, 4, 5)
"""The first seat of a two-team snake, which is where the owner drafts here."""


def picks(*taken: int) -> tuple[DraftedPick, ...]:
    """A completed draft, in overall order, seats alternating by the snake."""
    return tuple(
        DraftedPick(
            overall_pick_number=number,
            team_id=OWNER if number in OWNER_PICKS else OWNER + 1,
            player_id=player_id,
        )
        for number, player_id in enumerate(taken, start=1)
    )


def error(errors: tuple[BaselineError, ...], position: Position) -> BaselineError:
    return next(found for found in errors if found.position is position)


def test_the_room_reaching_past_the_board_reprices_replacement() -> None:
    # The room took a second receiver early and no kicker at all, which moves
    # replacement in opposite directions at the two positions.
    errors = calibrate_baselines(BOARD, picks(101, 102, 103, 105, 106, 107))

    receiver = error(errors, Position.WR)
    assert receiver.predicted == 205.0
    assert receiver.actual == 190.0
    assert receiver.error == pytest.approx(-15.0)

    kicker = error(errors, Position.K)
    assert kicker.predicted == 128.0
    assert kicker.actual == 130.0
    assert kicker.error == pytest.approx(2.0)


def test_the_two_directions_the_rank_proxy_can_fail_are_counted_apart() -> None:
    errors = calibrate_baselines(BOARD, picks(101, 102, 103, 105, 106, 107))

    receiver = error(errors, Position.WR)
    assert receiver.wrongly_expected_undrafted == 1
    assert receiver.wrongly_expected_drafted == 0

    kicker = error(errors, Position.K)
    assert kicker.wrongly_expected_undrafted == 0
    assert kicker.wrongly_expected_drafted == 1

    quarterback = error(errors, Position.QB)
    assert quarterback.wrongly_expected_undrafted == 0
    assert quarterback.wrongly_expected_drafted == 0


def test_a_position_the_room_emptied_is_left_unpriced_rather_than_guessed() -> None:
    errors = calibrate_baselines(BOARD, picks(101, 102, 104, 103, 107, 111))

    receiver = error(errors, Position.WR)
    assert receiver.actual is None
    assert receiver.error is None


def test_a_pick_is_measured_against_what_the_whole_room_had_left() -> None:
    # The owner takes the second runner at pick 4 with the second quarterback
    # still on the board, then takes that quarterback at pick 5.
    log = build_deviation_log(BOARD, picks(101, 102, 103, 106, 105, 104), team_id=OWNER)

    (deviation,) = log
    assert deviation.overall_pick_number == 4
    assert deviation.best_available.candidate.player_id == 105
    assert deviation.taken is not None
    assert deviation.taken.candidate.player_id == 106
    assert deviation.value_forgone == pytest.approx(30.0)


def test_a_record_holding_no_picks_is_refused_rather_than_calibrated() -> None:
    # An unfinished draft reports no picks at all, and pricing replacement
    # against the whole pool reads exactly like a result.
    with pytest.raises(ValueError, match="empty record"):
        calibrate_baselines(BOARD, ())

    with pytest.raises(ValueError, match="took none"):
        build_deviation_log(BOARD, (), team_id=OWNER)


def test_a_team_that_took_nothing_is_refused_rather_than_read_as_obedient() -> None:
    with pytest.raises(ValueError, match="took none"):
        build_deviation_log(BOARD, picks(101, 102, 103, 106, 105, 104), team_id=99)


def test_a_player_the_board_never_carried_deviates_at_no_stated_cost() -> None:
    log = build_deviation_log(BOARD, picks(101, 102, 103, 999, 105, 104), team_id=OWNER)

    (deviation,) = log
    assert deviation.taken is None
    assert deviation.value_forgone is None
    assert deviation.best_available.candidate.player_id == 105


QUARTERBACK, RUNNING_BACK, RECEIVER, TIGHT_END = 1, 2, 3, 4
RUNNING_BACK_RECEIVER, RECEIVER_TIGHT_END, FLEX = 5, 6, 7
"""Slot ids of the test's own, since the solve matches them and reads nothing
into them."""


WEEK = 5


def team(*roster: tuple[int, frozenset[int], float, float]) -> list[RosterPlayer]:
    """Players projected in one week only."""
    return [
        RosterPlayer(
            player_id=player_id,
            eligible_slots=slots,
            adjusted_points={WEEK: adjusted},
            raw_points={WEEK: raw},
        )
        for player_id, slots, adjusted, raw in roster
    ]


def test_a_slot_takes_the_player_the_lineup_needs_it_to_rather_than_its_best() -> None:
    # Two flexes that overlap without nesting: filling either with the best
    # player it can hold strands the receiver both of them want.
    roster = team(
        (
            1,
            frozenset({RECEIVER, RUNNING_BACK_RECEIVER, RECEIVER_TIGHT_END}),
            100.0,
            100.0,
        ),
        (2, frozenset({RUNNING_BACK, RUNNING_BACK_RECEIVER}), 90.0, 90.0),
        (3, frozenset({TIGHT_END, RECEIVER_TIGHT_END}), 20.0, 20.0),
    )

    ranking = rank_rosters(
        {7: roster}, starting_slots={RUNNING_BACK_RECEIVER: 1, RECEIVER_TIGHT_END: 1}
    )

    (standing,) = ranking.adjusted
    assert [start.player_id for start in standing.lineup.starters] == [1, 2]
    assert standing.lineup.starting_points == pytest.approx(190.0)
    assert standing.lineup.bench_points == pytest.approx(VACANT_SLOT_SHARE * 20.0)


STARTING_SLOTS = {QUARTERBACK: 1, FLEX: 1}

ROSTERS = {
    10: team(
        (11, frozenset({QUARTERBACK}), 200.0, 220.0),
        (12, frozenset({RUNNING_BACK, FLEX}), 150.0, 160.0),
        (13, frozenset({RUNNING_BACK, FLEX}), 100.0, 110.0),
    ),
    20: team(
        (21, frozenset({QUARTERBACK}), 190.0, 240.0),
        (22, frozenset({RECEIVER, FLEX}), 160.0, 165.0),
        (23, frozenset({TIGHT_END, FLEX}), 90.0, 95.0),
    ),
}


def test_a_roster_is_ranked_by_its_lineup_with_the_bench_discounted() -> None:
    ranking = rank_rosters(ROSTERS, starting_slots=STARTING_SLOTS)

    leader, second = ranking.adjusted
    assert leader.team_id == 10
    assert leader.lineup.points == pytest.approx(350.0 + VACANT_SLOT_SHARE * 100.0)
    assert leader.gap_to_leader == 0.0
    assert second.gap_to_leader == pytest.approx(
        leader.lineup.points - second.lineup.points
    )


def test_the_adjustment_flipping_the_order_is_reported_rather_than_resolved() -> None:
    ranking = rank_rosters(ROSTERS, starting_slots=STARTING_SLOTS)

    assert ranking.adjusted[0].team_id == 10
    assert ranking.raw[0].team_id == 20
    assert {
        (found.team_id, found.adjusted_place, found.raw_place)
        for found in ranking.disagreements
    } == {(10, 1, 2), (20, 2, 1)}


def test_a_ranking_with_nothing_to_rank_is_refused_rather_than_answered() -> None:
    # A lineup with no startable slot scores every roster on its discounted
    # bench alone, in the same shape and the same order a real ranking has.
    with pytest.raises(ValueError, match="no starting slot"):
        rank_rosters(ROSTERS, starting_slots={})

    with pytest.raises(ValueError, match="no starting slot"):
        rank_rosters(ROSTERS, starting_slots={QUARTERBACK: -1})

    with pytest.raises(ValueError, match="no rosters"):
        rank_rosters({}, starting_slots=STARTING_SLOTS)


def test_the_slots_a_league_does_not_field_are_not_a_missing_lineup() -> None:
    # ESPN sends all 25 slots and zeroes the unused ones, so refusing a map
    # that holds a zero refuses the shape the league read hands over.
    unfielded = {**STARTING_SLOTS, RECEIVER_TIGHT_END: 0, RUNNING_BACK: 0}

    assert rank_rosters(ROSTERS, starting_slots=unfielded).adjusted


def test_two_rankings_that_agree_report_no_disagreement() -> None:
    agreed = {
        **ROSTERS,
        20: team(
            (21, frozenset({QUARTERBACK}), 190.0, 190.0),
            (22, frozenset({RECEIVER, FLEX}), 160.0, 160.0),
            (23, frozenset({TIGHT_END, FLEX}), 90.0, 90.0),
        ),
    }

    ranking = rank_rosters(agreed, starting_slots=STARTING_SLOTS)

    assert ranking.disagreements == ()


def test_a_starter_s_missing_weeks_are_filled_by_whoever_starts_instead() -> None:
    # Team 20's quarterback misses week 6, and its backup starts there rather
    # than the slot scoring nothing.
    def held(player_id: int, weeks: dict[int, float]) -> RosterPlayer:
        return RosterPlayer(
            player_id=player_id,
            eligible_slots=frozenset({QUARTERBACK}),
            adjusted_points=weeks,
            raw_points=weeks,
        )

    rosters = {
        10: [held(11, {5: 20.0, 6: 20.0}), held(12, {5: 15.0, 6: 15.0})],
        20: [held(21, {5: 20.0}), held(22, {5: 15.0, 6: 15.0})],
    }

    ranking = rank_rosters(rosters, starting_slots={QUARTERBACK: 1})

    lineups = {standing.team_id: standing.lineup for standing in ranking.raw}
    assert lineups[10].starting_points == pytest.approx(40.0)
    assert lineups[20].starting_points == pytest.approx(35.0)
    assert [(s.player_id, s.weeks, s.points) for s in lineups[20].starters] == [
        (21, 1, 20.0),
        (22, 1, 15.0),
    ]
    assert lineups[20].bench_points == pytest.approx(VACANT_SLOT_SHARE * 15.0)
