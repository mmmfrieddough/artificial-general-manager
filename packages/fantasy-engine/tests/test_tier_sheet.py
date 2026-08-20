"""A sheet the owner plans a draft against, wrong in ways it would not show."""

from collections.abc import Sequence

import pytest
from fantasy_engine import (
    BoardCandidate,
    Position,
    Tier,
    TierSheet,
    ValueBoard,
    build_tier_sheet,
    build_value_board,
    owner_pick_numbers,
)

TEAMS = 4
ROUNDS = 6
OWNER_PICKS = owner_pick_numbers(draft_slot=1, teams=TEAMS, rounds=ROUNDS)
"""The first seat: 1, then 8 and 9 at the turn, so a tier has six picks of
other people's drafting to survive before it comes round again."""

ELITE_BACKS = (300.0, 297.0, 294.0)
"""Three backs and then a forty-point cliff, which is the shape the sheet
exists to show and the ordered board cannot."""

MARKET_STRIDE = 7
"""ESPN ranks its whole player universe, so a pool the size of one draft carries
ranks scattered far past its own length. The fixture spreads them the same way:
where the two happen to count the same players, differencing a board rank
against an ESPN rank looks sensible while measuring nothing."""


def _run(
    position: Position,
    first_id: int,
    points: Sequence[float],
    market_order: Sequence[int | None],
) -> list[BoardCandidate]:
    return [
        BoardCandidate(
            player_id=first_id + offset,
            position=position,
            expected_points=season,
            draft_rank=None if place is None else place * MARKET_STRIDE,
        )
        for offset, (season, place) in enumerate(zip(points, market_order, strict=True))
    ]


def _board(*, elite_ranks: Sequence[int | None]) -> ValueBoard:
    backs = _run(
        Position.RB,
        200,
        [*ELITE_BACKS, *(254.0 - 2 * step for step in range(21))],
        [*elite_ranks, *range(6, 48, 2)],
    )
    receivers = _run(
        Position.WR,
        300,
        [280.0 - 2 * step for step in range(24)],
        [4, 5, *range(7, 51, 2)],
    )
    # The market's own answer to what a kicker is worth, and the board's.
    kickers = _run(Position.K, 400, [210.0, 208.0, 205.0], [9, 30, 40])
    return build_value_board([*backs, *receivers, *kickers], teams=TEAMS, rounds=ROUNDS)


def _sheet(*, elite_ranks: Sequence[int | None] = (1, 2, 3)) -> TierSheet:
    return build_tier_sheet(
        _board(elite_ranks=elite_ranks), owner_picks=OWNER_PICKS, disagreements=3
    )


def _tiers_at(sheet: TierSheet, position: Position) -> list[Tier]:
    return [tier for tier in sheet.tiers if tier.position is position]


def test_a_snake_seat_alternates_ends_of_the_round() -> None:
    assert owner_pick_numbers(draft_slot=3, teams=8, rounds=4) == (3, 14, 19, 30)


def test_the_last_seat_picks_back_to_back_at_the_turn() -> None:
    assert owner_pick_numbers(draft_slot=8, teams=8, rounds=4) == (8, 9, 24, 25)


def test_a_seat_the_order_does_not_have_is_refused() -> None:
    # The reversal turns one into picks that run backwards, and every tier then
    # reads as surviving a pick that already happened.
    with pytest.raises(ValueError, match="not a seat"):
        owner_pick_numbers(draft_slot=9, teams=8, rounds=3)


def test_a_cliff_cuts_the_position_and_carries_what_it_costs() -> None:
    sheet = _sheet()

    elite, rest = _tiers_at(sheet, Position.RB)
    assert tuple(line.candidate.player_id for line in elite.entries) == (200, 201, 202)
    assert len(rest.entries) == 21
    assert elite.gap_below == pytest.approx(40.0)
    assert rest.gap_below is None


def test_a_steep_head_over_a_flat_tail_is_one_tier_not_twelve() -> None:
    # The whole position's median gap here is the tail's 0.1, so normalizing
    # against it makes a cliff of every ordinary gap in the head. Against the
    # neighbourhood the head is its own normal and nothing breaks.
    head = [300.0 - 5 * step for step in range(13)]
    tail = [head[-1] - 0.1 * step for step in range(1, 41)]
    board = build_value_board(
        _run(Position.WR, 300, [*head, *tail], list(range(1, 54))),
        teams=TEAMS,
        rounds=ROUNDS,
    )

    sheet = build_tier_sheet(board, owner_picks=OWNER_PICKS, disagreements=3)

    assert len(sheet.tiers) == 1


def test_a_tier_the_market_takes_before_the_next_pick_expires_at_this_one() -> None:
    sheet = _sheet()

    first, second = sheet.picks[0], sheet.picks[1]
    assert (first.pick, first.next_pick) == (1, 8)
    assert [tier.entries[0].candidate.player_id for tier in first.expiring] == [200]
    assert second.expiring == ()


def test_a_tier_the_market_leaves_alone_survives_the_board_saying_otherwise() -> None:
    # The board's three best backs, and a room that does not rate them: survival
    # is the market's answer, not the board's, or every disagreement would
    # predict its own player gone.
    sheet = _sheet(elite_ranks=(20, 21, 22))

    assert sheet.picks[0].expiring == ()


def test_a_player_the_market_leaves_unranked_keeps_the_tier_alive() -> None:
    sheet = _sheet(elite_ranks=(1, 2, None))

    assert sheet.picks[0].expiring == ()


def test_nothing_expires_at_a_pick_with_no_pick_after_it() -> None:
    sheet = _sheet()

    assert sheet.picks[-1].next_pick is None
    assert sheet.picks[-1].expiring == ()


def test_a_disagreement_neither_side_drafts_is_an_argument_nobody_has() -> None:
    # Six backs the room and the board order identically, then six they order
    # almost backwards but that no pick in this draft reaches. Only the
    # agreements are inside the draft, so only they are left to report.
    board = build_value_board(
        _run(
            Position.RB,
            500,
            [100.0 - 5 * step for step in range(12)],
            [1, 2, 3, 4, 5, 6, 12, 11, 10, 9, 8, 7],
        ),
        teams=2,
        rounds=3,
    )

    sheet = build_tier_sheet(
        board,
        owner_picks=owner_pick_numbers(draft_slot=1, teams=2, rounds=3),
        disagreements=5,
    )

    assert [found.distance for found in sheet.disagreements] == [0, 0, 0, 0, 0]


def test_the_widest_disagreements_come_first_and_say_which_way() -> None:
    sheet = _sheet()

    # The kicker: the room takes one tenth off the board, and the board has it
    # twelve places later. Both places are counted over the players the market
    # ranks, so the published rank of 63 never enters the arithmetic.
    widest = sheet.disagreements[0]
    assert widest.entry.candidate.player_id == 400
    assert widest.distance == -12
    assert [abs(found.distance) for found in sheet.disagreements] == sorted(
        (abs(found.distance) for found in sheet.disagreements), reverse=True
    )
