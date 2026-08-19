"""The pre-draft value board: what each pick is worth, ordered to draft from.

The board encodes value only, because roster need comes from the owner looking
at their own roster and encoding it here would count it twice.

Replacement level is the best player expected to go undrafted, which prices the
alternative an owner actually has. It is what keeps kickers and defences off
the early board, and it rises on its own as a league deepens.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum


class Position(Enum):
    """The positions a board takes a replacement baseline over."""

    QB = "QB"
    RB = "RB"
    WR = "WR"
    TE = "TE"
    K = "K"
    DST = "DST"


@dataclass(frozen=True, slots=True)
class BoardCandidate:
    """One player the board may rank, carrying the figures a valuation needs."""

    player_id: int
    position: Position
    expected_points: float
    """Season points expected of this player. A player with no projection has
    no expected value and is not a candidate at all."""

    draft_rank: int | None
    """ESPN's own draft rank, or nothing where it publishes none. It is read as
    a market ordering of who goes when, never as a forecast, and a player it
    leaves out is one the draft is expected to leave out."""


@dataclass(frozen=True, slots=True)
class BoardEntry:
    rank: int
    player_id: int
    position: Position
    expected_points: float
    draft_rank: int | None
    value: float
    """Expected points above the position's replacement baseline."""


@dataclass(frozen=True, slots=True)
class ValueBoard:
    entries: tuple[BoardEntry, ...]
    baselines: Mapping[Position, float]
    draft_depth: int
    """Picks the draft is expected to run, which is the assumption every
    baseline rests on."""


def _market_rank(candidate: BoardCandidate) -> float:
    """Where the market takes a player, with the unranked behind everyone."""
    return math.inf if candidate.draft_rank is None else candidate.draft_rank


def build_value_board(
    candidates: Sequence[BoardCandidate], *, teams: int, rounds: int
) -> ValueBoard:
    """Order players by expected points above their position's replacement.

    The draft is assumed to run `teams * rounds` picks in the market's own
    order, so replacement at a position is the best player that ordering leaves
    undrafted. A position whose entire pool is expected to go has nothing to
    price against and falls back to a zero baseline.
    """
    depth = teams * rounds
    ranked = sorted(
        (c for c in candidates if c.draft_rank is not None), key=_market_rank
    )
    drafted = {c.player_id for c in ranked[:depth]}

    baselines: dict[Position, float] = {}
    for position in Position:
        pool = sorted(
            (c for c in candidates if c.position is position),
            key=lambda c: -c.expected_points,
        )
        replacement = next((c for c in pool if c.player_id not in drafted), None)
        baselines[position] = replacement.expected_points if replacement else 0.0

    def value(candidate: BoardCandidate) -> float:
        return candidate.expected_points - baselines[candidate.position]

    # The board is rewritten as a refresh rather than once, so equal value has
    # to resolve the same way every run or the owner's ranking churns under
    # them. The market breaks the tie and the player id settles what it cannot.
    ordered = sorted(
        candidates, key=lambda c: (-value(c), _market_rank(c), c.player_id)
    )
    return ValueBoard(
        entries=tuple(
            BoardEntry(
                rank=rank,
                player_id=candidate.player_id,
                position=candidate.position,
                expected_points=candidate.expected_points,
                draft_rank=candidate.draft_rank,
                value=value(candidate),
            )
            for rank, candidate in enumerate(ordered, start=1)
        ),
        baselines=baselines,
        draft_depth=depth,
    )
