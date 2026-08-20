"""The engine carries the derived rates as constants, so a re-derivation landing
in the tool's output without reaching the engine leaves the board discounting on
figures nothing measured any more, and every number it prints still looks
ordinary.
"""

import json
from pathlib import Path

from fantasy_engine import Position, SeasonProjection, convert_preseason_projections
from fantasy_engine.availability import (
    BASIS_GAMES,
    DEEP_QUARTERBACK_GAMES_MISSED,
    DEEP_QUARTERBACK_RANK,
)

DERIVED = (
    Path(__file__).resolve().parent.parent
    / "tools"
    / "nfl-availability"
    / "factors.json"
)


def test_the_engine_discounts_by_the_figures_the_tool_derived() -> None:
    derived = json.loads(DERIVED.read_text())

    # One of each position, so no quarterback ranks deep enough for the tier
    # and every factor here is the settled per-position rate.
    converted = convert_preseason_projections(
        [
            SeasonProjection(player_id=player_id, position=position, raw_points=1.0)
            for player_id, position in enumerate(Position, start=1)
        ]
    )

    assert derived["basis_games"] == BASIS_GAMES
    assert derived["qb_tier"]["threshold_rank"] == DEEP_QUARTERBACK_RANK
    assert derived["qb_tier"]["deep_games_missed"] == DEEP_QUARTERBACK_GAMES_MISSED
    assert {
        line.projection.position.value: round(line.factor, 4) for line in converted
    } == derived["p"]
