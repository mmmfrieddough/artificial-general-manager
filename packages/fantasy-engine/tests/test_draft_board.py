"""Valuations the owner would draft from without seeing that they went wrong."""

from fantasy_engine import (
    BoardCandidate,
    BoardEntry,
    Position,
    ValueBoard,
    build_value_board,
)

TEAMS = 2
ROUNDS = 3
"""Six picks, so ESPN's top six ranks are the draft and the rest is the wire."""

TOP_QB, TOP_RB, TOP_WR = 101, 102, 103
SECOND_RB, THIN_WR, TOP_K = 104, 105, 106
SPARE_QB, SPARE_RB, SPARE_WR, SPARE_K = 107, 108, 109, 110
UNRANKED_RB = 111

POOL = (
    BoardCandidate(
        player_id=TOP_QB, position=Position.QB, expected_points=300.0, draft_rank=1
    ),
    BoardCandidate(
        player_id=TOP_RB, position=Position.RB, expected_points=280.0, draft_rank=2
    ),
    BoardCandidate(
        player_id=TOP_WR, position=Position.WR, expected_points=270.0, draft_rank=3
    ),
    BoardCandidate(
        player_id=SECOND_RB, position=Position.RB, expected_points=250.0, draft_rank=4
    ),
    BoardCandidate(
        player_id=THIN_WR, position=Position.WR, expected_points=205.0, draft_rank=5
    ),
    BoardCandidate(
        player_id=TOP_K, position=Position.K, expected_points=210.0, draft_rank=6
    ),
    BoardCandidate(
        player_id=SPARE_QB, position=Position.QB, expected_points=220.0, draft_rank=7
    ),
    BoardCandidate(
        player_id=SPARE_RB, position=Position.RB, expected_points=200.0, draft_rank=8
    ),
    BoardCandidate(
        player_id=SPARE_WR, position=Position.WR, expected_points=190.0, draft_rank=9
    ),
    BoardCandidate(
        player_id=SPARE_K, position=Position.K, expected_points=208.0, draft_rank=10
    ),
)


def entry(board: ValueBoard, player_id: int) -> BoardEntry:
    return next(line for line in board.entries if line.player_id == player_id)


def test_replacement_is_the_best_player_the_draft_is_expected_to_leave() -> None:
    board = build_value_board(POOL, teams=TEAMS, rounds=ROUNDS)

    assert board.draft_depth == 6
    assert board.baselines[Position.QB] == 220.0
    assert board.baselines[Position.RB] == 200.0
    assert board.baselines[Position.K] == 208.0


def test_a_position_nobody_projects_prices_against_nothing() -> None:
    board = build_value_board(POOL, teams=TEAMS, rounds=ROUNDS)

    assert board.baselines[Position.TE] == 0.0


def test_a_kicker_ranks_below_a_receiver_projected_for_fewer_points() -> None:
    board = build_value_board(POOL, teams=TEAMS, rounds=ROUNDS)

    kicker, receiver = entry(board, TOP_K), entry(board, THIN_WR)
    assert kicker.expected_points > receiver.expected_points
    assert kicker.rank > receiver.rank


def test_equal_value_ranks_the_same_however_the_pool_arrives() -> None:
    forward = build_value_board(POOL, teams=TEAMS, rounds=ROUNDS)
    backward = build_value_board(POOL[::-1], teams=TEAMS, rounds=ROUNDS)

    values = [line.value for line in forward.entries]
    assert len(set(values)) < len(values), "the pool has to tie for this to mean much"
    assert [line.player_id for line in forward.entries] == [
        line.player_id for line in backward.entries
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
