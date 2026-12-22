import random
from datetime import UTC, datetime

import pytest
from fantasy_engine import LineupCandidate, PlayerGame, optimize_current_lineup
from fantasy_engine.position import Position
from fantasy_engine.uncertain_week import (
    Candidate,
    in_seating_order,
    seat_best,
    uncertain_week,
)
from fantasy_engine.win_chance import Starter

SEATS = {0: 1, 2: 2, 4: 2, 6: 1, 23: 1, 16: 1, 17: 1}
SLOTS = {
    Position.QB: {0},
    Position.RB: {2, 23},
    Position.WR: {4, 23},
    Position.TE: {6, 23},
    Position.K: {17},
    Position.DST: {16},
}


def candidate(
    player_id: int, position: Position, points: float, *, sits: float = 0.0
) -> Candidate:
    return Candidate(
        player_id=player_id,
        slots=frozenset(SLOTS[position]),
        starter=Starter(position, points),
        sits=sits,
    )


def test_the_seating_scores_what_the_optimizer_does() -> None:
    generator = random.Random(1)
    game = PlayerGame(kickoff=datetime(2027, 1, 3, 18, tzinfo=UTC))
    for _ in range(60):
        roster = [
            candidate(
                player_id, generator.choice(list(SLOTS)), generator.uniform(1, 20)
            )
            for player_id in range(16)
        ]
        best = optimize_current_lineup(
            [
                LineupCandidate(
                    player_id=one.player_id,
                    eligible_slots=one.slots,
                    slot=20,
                    game=game,
                    projection=one.starter.projection,
                    ruled_out=False,
                )
                for one in roster
            ],
            starting_slots=SEATS,
            now=datetime(2027, 1, 1, tzinfo=UTC),
        )
        seated = sum(
            one.starter.projection
            for one in seat_best(in_seating_order(roster, SEATS), SEATS)
        )
        assert seated == pytest.approx(best.recommended_points)


def test_a_player_in_doubt_is_worth_the_gap_to_his_replacement() -> None:
    roster = [
        candidate(1, Position.QB, 20.0, sits=0.5),
        candidate(2, Position.QB, 12.0),
    ]
    certain = uncertain_week(roster[1:], {0: 1}, week=5, seed=1)
    doubted = uncertain_week(roster, {0: 1}, week=5, seed=1)
    assert doubted.mean == pytest.approx(16.0, abs=0.7)
    assert doubted.spread > certain.spread


def test_a_locked_starter_who_sits_is_not_replaced() -> None:
    locked = Candidate(1, frozenset({0}), Starter(Position.QB, 20.0), 1.0, True)
    score = uncertain_week(
        [locked, candidate(2, Position.QB, 12.0)], {0: 1}, week=5, seed=1
    )
    assert score.mean == 0.0
