"""The pre-draft value board: what each pick is worth, ordered to draft from.

The board encodes value only, because roster need comes from the owner looking
at their own roster and encoding it here would count it twice.

Replacement level is the best player expected to go undrafted, which prices the
alternative an owner actually has, and it is what keeps kickers and defences
off the early board.
"""

import math
from collections.abc import Container, Iterable, Mapping, Sequence
from dataclasses import dataclass

from .position import Position


@dataclass(frozen=True, slots=True)
class BoardCandidate:
    """One player the board may rank."""

    player_id: int
    position: Position
    expected_points: float
    """A player ESPN publishes no projection for has no expected value and is
    not a candidate at all."""

    draft_rank: int | None
    """ESPN's own draft rank, or nothing where it publishes none. It is read as
    a market ordering of who goes when, never as a forecast, and a player it
    leaves out is one the draft is expected to leave out."""


@dataclass(frozen=True, slots=True)
class BoardEntry:
    rank: int
    """Where the board puts this player among every candidate, counting from
    one, so a position's slice does not renumber."""

    candidate: BoardCandidate
    value: float
    """Expected points above the position's replacement baseline."""


@dataclass(frozen=True, slots=True)
class ValueBoard:
    entries: tuple[BoardEntry, ...]
    baselines: Mapping[Position, float]
    """Only the positions the pool carries players at."""

    draft_depth: int
    """How many picks the draft was assumed to run. Every baseline is priced
    against it."""

    predicted_drafted: frozenset[int]
    """Who the market's own order expects that many picks to take, which is
    everybody the baselines above were priced without."""


def refuse_unsupported_board_lineup(
    *, quarterback_slots: int, superflex_slots: int
) -> None:
    """Raise where the lineup starts more than one quarterback.

    The board reads the draft's expected order from a rank published for
    one-quarterback lineups, and a second startable quarterback moves both that
    order and where replacement sits. Nothing about the board that came out
    would look wrong; the quarterbacks on it would simply be far too low.
    """
    startable = quarterback_slots + superflex_slots
    if startable > 1:
        raise ValueError(
            f"a lineup starting {startable} quarterbacks is not supported: the "
            "board's market ordering and replacement level assume one"
        )


def _market_key(candidate: BoardCandidate) -> tuple[float, int]:
    """The market's order, with the unranked behind everyone and the player id
    settling what a shared rank leaves open."""
    rank = math.inf if candidate.draft_rank is None else candidate.draft_rank
    return rank, candidate.player_id


def expected_pick_order(candidates: Iterable[BoardCandidate]) -> dict[int, int]:
    """The pick each player is expected to go at, running the draft in the
    market's own order.

    A player the market publishes no rank for is one it expects to go
    undrafted, and is left out rather than placed last.
    """
    ranked = sorted(
        (c for c in candidates if c.draft_rank is not None), key=_market_key
    )
    return {c.player_id: pick for pick, c in enumerate(ranked, start=1)}


def replacement_levels(
    candidates: Sequence[BoardCandidate], drafted: Container[int]
) -> dict[Position, float | None]:
    """The best player left at each position the pool carries.

    Nothing where the position went entirely, which prices it against nobody
    rather than against a low number.
    """
    levels: dict[Position, float | None] = {}
    for position in Position:
        pool = [c for c in candidates if c.position is position]
        if not pool:
            continue
        left = [c.expected_points for c in pool if c.player_id not in drafted]
        levels[position] = max(left) if left else None
    return levels


def build_value_board(
    candidates: Sequence[BoardCandidate], *, teams: int, rounds: int
) -> ValueBoard:
    """Order players by expected points above their position's replacement.

    The draft is assumed to run `teams * rounds` picks in the market's own
    order, so replacement at a position is the best player that ordering leaves
    undrafted.

    Raises `ValueError` where a position has players but the draft is expected
    to take all of them, which prices the position against nothing and lands it
    at the top of the board rather than at the bottom. A pool shorter than the
    draft is the way that happens.
    """
    depth = teams * rounds
    expected = expected_pick_order(candidates)
    drafted = {player_id for player_id, pick in expected.items() if pick <= depth}

    baselines: dict[Position, float] = {}
    for position, level in replacement_levels(candidates, drafted).items():
        if level is None:
            raise ValueError(
                f"the draft is expected to take every {position.value} in the "
                "pool, leaving nothing to price the position against"
            )
        baselines[position] = level

    def value(candidate: BoardCandidate) -> float:
        return candidate.expected_points - baselines[candidate.position]

    # The board is rewritten as a refresh rather than written once, so equal
    # value has to resolve the same way every run or the owner's ranking churns
    # under them with nothing behind the change.
    ordered = sorted(candidates, key=lambda c: (-value(c), *_market_key(c)))
    return ValueBoard(
        entries=tuple(
            BoardEntry(rank=rank, candidate=candidate, value=value(candidate))
            for rank, candidate in enumerate(ordered, start=1)
        ),
        baselines=baselines,
        draft_depth=depth,
        predicted_drafted=frozenset(drafted),
    )
