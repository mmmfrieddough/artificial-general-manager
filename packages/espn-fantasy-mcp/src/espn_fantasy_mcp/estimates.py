"""How far ESPN can be expected to move a player's later projections once it
takes in a game it has not yet, in this league's scoring."""

from collections.abc import Mapping, Sequence

from espn_fantasy import ScoringRule, StatLine
from fantasy_engine import Position
from fantasy_engine.projection_update import Stat, expected_moves
from fantasy_engine.scoring import ScoringRule as Rule
from fantasy_engine.scoring import score

ESPN_STATS: Mapping[Stat, int] = {
    Stat.PASS_ATTEMPTS: 0,
    Stat.COMPLETIONS: 1,
    Stat.PASSING_YARDS: 3,
    Stat.PASSING_TOUCHDOWNS: 4,
    Stat.INTERCEPTIONS: 20,
    Stat.CARRIES: 23,
    Stat.RUSHING_YARDS: 24,
    Stat.RUSHING_TOUCHDOWNS: 25,
    Stat.TARGETS: 58,
    Stat.RECEPTIONS: 53,
    Stat.RECEIVING_YARDS: 42,
    Stat.RECEIVING_TOUCHDOWNS: 43,
}

POSITIONS: Mapping[int, Position] = {
    1: Position.QB,
    2: Position.RB,
    3: Position.WR,
    4: Position.TE,
    5: Position.K,
    16: Position.DST,
}

LINEUP_SLOTS: Mapping[int, int] = {1: 0, 2: 2, 3: 4, 4: 6, 5: 17, 16: 16}
"""Each position's own lineup slot. ESPN keys a scoring override for a defence
by 16, which is the same in both spaces, and no league seen has keyed one for
another position, so either id may be the one it uses."""


def scoring(rules: Sequence[ScoringRule]) -> dict[int, Rule]:
    """A league's points-per-unit rules, leaving out any settled by ranking."""
    return {
        rule.stat_id: Rule(points=rule.points, overrides=rule.points_overrides)
        for rule in rules
        if not rule.is_reverse
    }


def weekly_move(
    *,
    position_id: int,
    projected: StatLine | None,
    result: StatLine | None,
    rules: Mapping[int, Rule],
) -> float | None:
    """The points each later week's projection can be expected to move by, from
    the played week's projection and result. Nothing where either is missing
    or the position does not move with its own stats."""
    position = POSITIONS.get(position_id)
    if position is None or projected is None or result is None:
        return None
    if not projected.components or not result.components:
        return None

    def named(line: StatLine) -> dict[Stat, float]:
        return {
            stat: line.components.get(espn_id, 0.0)
            for stat, espn_id in ESPN_STATS.items()
        }

    moves = expected_moves(position, named(projected), named(result))
    if moves is None:
        return None
    return score(
        {ESPN_STATS[stat]: move for stat, move in moves.items()},
        rules,
        position_ids=(position_id, LINEUP_SLOTS[position_id]),
    )
