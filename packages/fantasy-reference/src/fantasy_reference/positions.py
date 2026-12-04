"""The engine's positions by ESPN's position id."""

from espn_fantasy import POSITION_NAMES
from fantasy_engine import Position

POSITIONS = {
    position_id: Position(name.replace("/", ""))
    for position_id, name in POSITION_NAMES.items()
}
