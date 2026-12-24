"""Which scoring categories an NFL game model covers, and how those that follow
from a whole game are worked out. Categories and positions go by ESPN's ids."""

from collections.abc import Mapping
from dataclasses import dataclass
from math import inf

from .scoring import ScoringRule


@dataclass(frozen=True, slots=True)
class Derived:
    terms: Mapping[int, int]
    """How many each stat adds to the total this is read from."""
    size: int = 1
    """One is counted for every this many. A negative total counts none."""
    band: tuple[float, float] | None = None
    """Where given, one is counted if the total lands within it, ends included."""


_YARD_STEPS = (5, 10, 20, 25, 50, 100)
_COUNT_STEPS = (5, 10)
_EVERY: tuple[tuple[Mapping[int, int], int, tuple[int, ...]], ...] = (
    # The total, the first of its consecutive categories, and their sizes.
    ({3: 1}, 5, _YARD_STEPS),
    ({1: 1}, 11, _COUNT_STEPS),
    ({0: 1, 1: -1}, 13, _COUNT_STEPS),
    ({24: 1}, 27, _YARD_STEPS),
    ({23: 1}, 33, _COUNT_STEPS),
    ({42: 1}, 47, _YARD_STEPS),
    ({53: 1}, 54, _COUNT_STEPS),
    ({214: 1}, 217, _YARD_STEPS),
    ({215: 1}, 223, _YARD_STEPS),
    ({216: 1}, 229, _YARD_STEPS),
)
_BANDS: Mapping[int, Mapping[int, tuple[float, float]]] = {
    3: {17: (300, 399), 18: (400, inf)},
    24: {37: (100, 199), 38: (200, inf)},
    42: {56: (100, 199), 57: (200, inf)},
    120: {
        89: (0, 0),
        90: (1, 6),
        91: (7, 13),
        92: (14, 17),
        121: (18, 21),
        122: (22, 27),
        123: (28, 34),
        124: (35, 45),
        125: (46, inf),
    },
    127: {
        128: (-inf, 99),
        129: (100, 199),
        130: (200, 299),
        131: (300, 349),
        132: (350, 399),
        133: (400, 449),
        134: (450, 499),
        135: (500, 549),
        136: (550, inf),
    },
}

DERIVED: Mapping[int, Derived] = {
    2: Derived({0: 1, 1: -1}),  # incompletions
    41: Derived({53: 1}),  # a second id for receptions
    73: Derived({20: 1, 72: 1}),  # turnovers
    100: Derived({99: 2}),  # half sacks
    **{
        first + i: Derived(terms, size)
        for terms, first, sizes in _EVERY
        for i, size in enumerate(sizes)
    },
    **{
        category: Derived({stat: 1}, band=band)
        for stat, bands in _BANDS.items()
        for category, band in bands.items()
    },
}
"""The categories worked out from a game's final totals. Two parts of a game
cannot add theirs up: 60 yards and 60 more make one 100-yard game."""


def uncovered(
    rules: Mapping[int, ScoringRule], supplied: Mapping[int, frozenset[int]]
) -> dict[int, frozenset[int | None]]:
    """The categories worth points here that a game model never credits, where a
    zero says nothing about the game. `supplied` is what that model can credit at
    each position. Each category comes with the positions it goes
    unscored at, and None for the rate the rule gives every other position.

    That rate counts as covered where the model credits the stat to anyone it
    pays: a kicker's catches are not missing.
    """
    missing: dict[int, frozenset[int | None]] = {}
    for stat, rule in rules.items():
        needed = DERIVED[stat].terms.keys() if stat in DERIVED else {stat}
        credited = {p for p, stats in supplied.items() if needed <= stats}
        positions: set[int | None] = {
            p for p, points in rule.overrides.items() if points and p not in credited
        }
        if rule.points and not any(rule.overrides.get(p, 1) for p in credited):
            positions.add(None)
        if positions:
            missing[stat] = frozenset(positions)
    return missing
