"""Valuations the owner would draft from without seeing that they went wrong."""

import pytest
from fantasy_engine import (
    BoardCandidate,
    BoardEntry,
    Position,
    ValueBoard,
    build_value_board,
    refuse_unsupported_board_lineup,
)

TEAMS = 2
ROUNDS = 3
"""Six picks, so ESPN's top six ranks are the draft and the rest is the wire."""

THIN_WR, TOP_K, UNRANKED_RB = 105, 106, 111

POOL = tuple(
    BoardCandidate(
        player_id=player_id, position=position, expected_points=points, draft_rank=rank
    )
    for player_id, position, points, rank in (
        (101, Position.QB, 300.0, 1),
        (102, Position.RB, 280.0, 2),
        (103, Position.WR, 270.0, 3),
        (104, Position.RB, 250.0, 4),
        (THIN_WR, Position.WR, 205.0, 5),
        (TOP_K, Position.K, 210.0, 6),
        (107, Position.QB, 220.0, 7),
        (108, Position.RB, 200.0, 8),
        (109, Position.WR, 190.0, 9),
        (110, Position.K, 208.0, 10),
    )
)


def entry(board: ValueBoard, player_id: int) -> BoardEntry:
    return next(line for line in board.entries if line.candidate.player_id == player_id)


def test_replacement_is_the_best_player_the_draft_is_expected_to_leave() -> None:
    board = build_value_board(POOL, teams=TEAMS, rounds=ROUNDS)

    assert board.baselines[Position.QB] == 220.0
    assert board.baselines[Position.RB] == 200.0
    assert board.baselines[Position.K] == 208.0


def test_a_position_the_pool_carries_nobody_at_gets_no_baseline() -> None:
    board = build_value_board(POOL, teams=TEAMS, rounds=ROUNDS)

    assert Position.TE not in board.baselines


def test_a_pool_the_draft_would_exhaust_is_refused_rather_than_priced() -> None:
    # Short the pool against the draft and every position empties, so each one
    # would price against nothing and lead the board on its raw projection.
    with pytest.raises(ValueError, match="nothing to price"):
        build_value_board(POOL, teams=TEAMS, rounds=len(POOL))


def test_a_kicker_ranks_below_a_receiver_projected_for_fewer_points() -> None:
    board = build_value_board(POOL, teams=TEAMS, rounds=ROUNDS)

    kicker, receiver = entry(board, TOP_K), entry(board, THIN_WR)
    assert kicker.candidate.expected_points > receiver.candidate.expected_points
    assert kicker.rank > receiver.rank


def test_equal_value_ranks_the_same_however_the_pool_arrives() -> None:
    forward = build_value_board(POOL, teams=TEAMS, rounds=ROUNDS)
    backward = build_value_board(POOL[::-1], teams=TEAMS, rounds=ROUNDS)

    values = [line.value for line in forward.entries]
    assert len(set(values)) < len(values), "the pool has to tie for this to mean much"
    assert [line.candidate.player_id for line in forward.entries] == [
        line.candidate.player_id for line in backward.entries
    ]


def test_a_player_the_market_does_not_rank_is_expected_to_go_undrafted() -> None:
    sleeper = BoardCandidate(
        player_id=UNRANKED_RB,
        position=Position.RB,
        expected_points=260.0,
        draft_rank=None,
    )

    board = build_value_board((*POOL, sleeper), teams=TEAMS, rounds=ROUNDS)

    # The sleeper prices the wire rather than consuming a pick, so it moves its
    # own baseline and leaves the cutoff every other baseline reads from alone.
    assert board.baselines[Position.RB] == 260.0
    assert board.baselines[Position.K] == 208.0
    assert entry(board, UNRANKED_RB).value == 0.0


def test_a_lineup_starting_a_second_quarterback_is_refused() -> None:
    with pytest.raises(ValueError, match="not supported"):
        refuse_unsupported_board_lineup(quarterback_slots=2, superflex_slots=0)

    with pytest.raises(ValueError, match="not supported"):
        refuse_unsupported_board_lineup(quarterback_slots=1, superflex_slots=1)


def test_a_lineup_starting_one_quarterback_is_supported() -> None:
    refuse_unsupported_board_lineup(quarterback_slots=1, superflex_slots=0)
