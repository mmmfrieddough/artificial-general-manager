"""Individual changes in ESPN's lines when a teammate loses his projection."""

from collections.abc import Mapping

from .position import Position
from .promoted_line import (
    FUMBLES,
    FUMBLES_LOST,
    GAMES,
    RECEIVING_FUMBLES,
    RECEIVING_FUMBLES_LOST,
    RECEIVING_TDS,
    RECEIVING_TWO_POINT,
    RECEIVING_YARDS,
    RECEPTIONS,
    TARGETS,
    finish,
)

# Median fractions of withdrawn targets, by the players' PPR ranks before
# the revision. The deeper receivers share a fitted rate per receiver.
WR3_AFTER_WR2 = 0.23863636360251844
DEEPER_AFTER_WR2 = 0.20
TE3_AFTER_TE1 = 0.3076923075256218


def extra_targets(
    position: Position,
    *,
    missing_rank: int,
    player_rank: int,
    withdrawn: float,
    ordinary: Mapping[int, float],
) -> dict[int, float] | None:
    """A secondary receiver's line at his existing rates per target.

    New players can enter and team totals can change, so individual gains
    need not add up to the withdrawn targets.
    """
    targets = ordinary.get(TARGETS, 0.0)
    if targets <= 0 or withdrawn <= 0:
        return None
    if position is Position.WR and missing_rank == 2 and player_rank >= 3:
        fraction = WR3_AFTER_WR2 if player_rank == 3 else DEEPER_AFTER_WR2
    elif position is Position.TE and missing_rank == 1 and player_rank == 3:
        fraction = TE3_AFTER_TE1
    else:
        return None
    scale = 1 + fraction * withdrawn / targets
    line = dict(ordinary)
    for stat in (
        TARGETS,
        RECEPTIONS,
        RECEIVING_YARDS,
        RECEIVING_TDS,
        RECEIVING_TWO_POINT,
        RECEIVING_FUMBLES,
        RECEIVING_FUMBLES_LOST,
    ):
        line[stat] = ordinary.get(stat, 0.0) * scale
    for total, part in (
        (FUMBLES, RECEIVING_FUMBLES),
        (FUMBLES_LOST, RECEIVING_FUMBLES_LOST),
    ):
        line[total] = ordinary.get(total, 0.0) + line[part] - ordinary.get(part, 0.0)
    return finish(line, ordinary.get(GAMES))
