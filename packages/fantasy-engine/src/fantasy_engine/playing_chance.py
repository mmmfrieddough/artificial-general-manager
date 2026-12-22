"""The chance a player misses each of his club's games ahead.

It covers injury, illness, and the reserve lists. A role lost is left to
ESPN's line, which drops when a player loses his job. Games are counted in his
club's games, byes skipped, from the coming one at zero.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum

from .position import Position

_HEALTHY: Mapping[Position, tuple[float, ...]] = {
    Position.QB: (0.024, 0.061, 0.079, 0.093, 0.107, 0.117, 0.122, 0.130),
    Position.RB: (0.026, 0.072, 0.100, 0.117, 0.127, 0.132, 0.138, 0.143),
    Position.WR: (0.028, 0.065, 0.085, 0.098, 0.108, 0.117, 0.123, 0.131),
    Position.TE: (0.025, 0.066, 0.091, 0.110, 0.123, 0.134, 0.134, 0.142),
    Position.K: (0.012, 0.022, 0.033, 0.043, 0.047, 0.051, 0.055, 0.058),
}
"""How often a player healthy after his last game missed each one after it
through injury. A team defence misses none."""

_HEALTHY_THIRTEENTH: Mapping[Position, float] = {
    Position.QB: 0.174,
    Position.RB: 0.194,
    Position.WR: 0.160,
    Position.TE: 0.175,
    Position.K: 0.081,
}


class Absence(Enum):
    """What a player listed for the coming game looks like, which says how long
    he stays out if he sits it."""

    OUT = "out"
    OUT_MISSED_ONE = "out, missed one"
    OUT_MISSED_TWO = "out, missed two or three"
    OUT_MISSED_FOUR = "out, missed four or more"
    RULED_OUT_EARLY = "out or doubtful by Tuesday after playing"
    DOUBTFUL = "doubtful"
    QUESTIONABLE_EARLY = "questionable before the practice reports"
    QUESTIONABLE = "questionable"
    RESERVE = "eligible to return from reserve"
    RESERVE_PASSED_OVER = "eligible to return for two to four games"
    RESERVE_LONG = "eligible to return for five games or more"


_STAYS_OUT: Mapping[Absence, tuple[float, ...]] = {
    Absence.OUT: (0.62, 0.43, 0.34, 0.30, 0.27, 0.24, 0.24, 0.22),
    Absence.OUT_MISSED_ONE: (0.66, 0.45, 0.34, 0.32, 0.29, 0.28, 0.25, 0.25),
    Absence.OUT_MISSED_TWO: (0.65, 0.46, 0.40, 0.38, 0.32, 0.32, 0.32, 0.32),
    Absence.OUT_MISSED_FOUR: (0.90, 0.80, 0.73, 0.63, 0.60, 0.58, 0.57, 0.57),
    Absence.RULED_OUT_EARLY: (0.89, 0.81, 0.69, 0.59, 0.52, 0.52, 0.49, 0.46),
    Absence.DOUBTFUL: (0.58, 0.39, 0.34, 0.31, 0.28, 0.23, 0.20, 0.20),
    Absence.QUESTIONABLE_EARLY: (0.59, 0.43, 0.38, 0.32, 0.27, 0.26, 0.26, 0.26),
    Absence.QUESTIONABLE: (0.37, 0.30, 0.28, 0.26, 0.26, 0.24, 0.24, 0.24),
    Absence.RESERVE: (0.84, 0.74, 0.66, 0.60, 0.60, 0.60, 0.60, 0.60),
    Absence.RESERVE_PASSED_OVER: (0.92, 0.83, 0.79, 0.79, 0.79, 0.78, 0.72, 0.71),
    Absence.RESERVE_LONG: (0.99, 0.98, 0.96, 0.95, 0.94, 0.94, 0.94, 0.94),
}
"""How often one who sat the coming game missed each game after it."""

_BACK_FROM_RESERVE = (0.82, 0.69, 0.61, 0.59, 0.53, 0.53, 0.51, 0.48)
"""How often one on reserve missed the first game he could return for, and each
after it."""

_PLAYED_THROUGH = (0.10, 0.14, 0.15, 0.17, 0.18, 0.20, 0.20, 0.22)
"""How often a listed player who played the coming game missed each after it."""


def _at(curve: Sequence[float], index: int) -> float:
    return curve[min(index, len(curve) - 1)]


def _healthy(position: Position, ahead: int) -> float:
    curve = _HEALTHY.get(position)
    if curve is None:
        return 0.0
    if ahead < len(curve):
        return curve[ahead]
    last = len(curve) - 1
    share = min(1.0, (ahead - last) / (12 - last))
    return curve[last] + share * (_HEALTHY_THIRTEENTH[position] - curve[last])


@dataclass(frozen=True, slots=True)
class Health:
    """A player as he stands before his club's coming game."""

    position: Position
    sits: float | None = None
    """His chance of sitting the coming game, and nothing where he is not in
    doubt for it, or is on reserve and it is one he may be back for."""

    absence: Absence | None = None
    """Nothing for one who is not listed."""

    reserve_games: int = 0
    """How many of his club's games from the coming one on he must still miss
    on a reserve list."""

    season_over: bool = False

    since: int | None = None
    """The week of the game he sat, where it has begun and the ones ahead
    follow it, and nothing where his coming game is his next."""


def miss_chance(player: Health, ahead: int) -> float:
    """The chance he misses his club's game `ahead` of the coming one."""
    if player.season_over or ahead < player.reserve_games:
        return 1.0
    if player.reserve_games:
        return _at(_BACK_FROM_RESERVE, ahead - player.reserve_games)
    if player.sits is None:
        if player.absence is None:
            return _healthy(player.position, ahead)
        return _at(_STAYS_OUT[player.absence], ahead)
    if ahead == 0:
        return player.sits
    after = (
        _healthy(player.position, ahead)
        if player.absence is None
        else _at(_PLAYED_THROUGH, ahead - 1)
    )
    stays = (
        after if player.absence is None else _at(_STAYS_OUT[player.absence], ahead - 1)
    )
    return player.sits * stays + (1.0 - player.sits) * after
