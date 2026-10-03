"""The tier sheet: what the ordered board cannot carry.

A ranking written to ESPN gives order and nothing else, so a sixty-point cliff
and a half-point gap render identically in the room. The sheet is delivered
outside ESPN and carries the rest: the size of the gaps, when the owner picks,
and where the board most disagrees with the market.
"""

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .draft_board import BoardEntry, ValueBoard, expected_pick_order
from .position import Position

TIER_BREAK_MULTIPLE = 4.0
"""How far a gap must exceed the median gap around it to be a cliff."""

TIER_BREAK_WINDOW = 10
"""Half-width of the neighbourhood the median gap is taken over. A positional
tail is nearly flat, so a median over the whole position sits near zero and
almost any early gap clears the multiple."""


@dataclass(frozen=True, slots=True)
class Tier:
    """A run of players at one position with no cliff between them."""

    position: Position
    entries: tuple[BoardEntry, ...]
    gap_below: float | None
    """Points between the last of these players and the next one down, or
    nothing where the position ends here: what missing the tier costs."""


@dataclass(frozen=True, slots=True)
class PickOutlook:
    """One of the owner's selections and the tiers that will not outlive it."""

    pick: int
    next_pick: int | None
    expiring: tuple[Tier, ...]
    """Tiers the market expects to empty in the gap between the two. Nothing
    expires at a final pick, which has no gap after it."""


@dataclass(frozen=True, slots=True)
class RankDisagreement:
    entry: BoardEntry
    distance: int
    """How many places later the market puts the player than the board does, so
    a positive distance is a player the board is higher on than the room."""


@dataclass(frozen=True, slots=True)
class TierSheet:
    tiers: tuple[Tier, ...]
    picks: tuple[PickOutlook, ...]
    disagreements: tuple[RankDisagreement, ...]


def owner_pick_numbers(*, draft_slot: int, teams: int, rounds: int) -> tuple[int, ...]:
    """The overall pick numbers a snake draft gives one seat.

    A seat outside the order is refused rather than returned: the reversal
    silently turns one into picks that run backwards.
    """
    if not 1 <= draft_slot <= teams:
        raise ValueError(
            f"draft slot {draft_slot} is not a seat in a {teams}-team league"
        )
    return tuple(
        (round_number - 1) * teams
        + (draft_slot if round_number % 2 else teams - draft_slot + 1)
        for round_number in range(1, rounds + 1)
    )


def _cliff_gaps(values: Sequence[float]) -> dict[int, float]:
    """Where a position's value curve breaks: index under each cliff, and the
    gap in points that makes it one.

    A position with fewer gaps than the window has no neighbourhood to normalize
    against and yields one tier rather than a guess.
    """
    gaps = [values[i - 1] - values[i] for i in range(1, len(values))]
    if len(gaps) < TIER_BREAK_WINDOW:
        return {}

    cliffs: dict[int, float] = {}
    for index, gap in enumerate(gaps):
        near = gaps[max(0, index - TIER_BREAK_WINDOW) : index + TIER_BREAK_WINDOW + 1]
        median = statistics.median(near)
        if median > 0 and gap > TIER_BREAK_MULTIPLE * median:
            cliffs[index + 1] = gap
    return cliffs


def _cut_tiers(board: ValueBoard) -> tuple[Tier, ...]:
    tiers: list[Tier] = []
    for position in Position:
        ranked = [line for line in board.entries if line.candidate.position is position]
        if not ranked:
            continue

        cliffs = _cliff_gaps([line.value for line in ranked])
        start = 0
        for cut in [*sorted(cliffs), len(ranked)]:
            tiers.append(
                Tier(
                    position=position,
                    entries=tuple(ranked[start:cut]),
                    gap_below=cliffs.get(cut),
                )
            )
            start = cut

    return tuple(sorted(tiers, key=lambda tier: tier.entries[0].rank))


def _survives_until(tier: Tier, expected: Mapping[int, int]) -> float:
    """The last pick the market leaves any of this tier available at.

    Survival is read in the market's order, not the board's: the rest of the
    room drafts from its own ranking. A player the market publishes no rank for
    is one it expects to go undrafted, so a tier holding one never empties.
    """
    return max(
        expected.get(line.candidate.player_id, math.inf) for line in tier.entries
    )


def _pick_outlooks(
    tiers: Sequence[Tier], owner_picks: Sequence[int], expected: Mapping[int, int]
) -> tuple[PickOutlook, ...]:
    survival = [_survives_until(tier, expected) for tier in tiers]
    outlooks: list[PickOutlook] = []
    for pick, next_pick in zip(owner_picks, [*owner_picks[1:], None], strict=True):
        expiring = (
            tuple(
                tier
                for tier, last in zip(tiers, survival, strict=True)
                if pick <= last < next_pick
            )
            if next_pick is not None
            else ()
        )
        outlooks.append(PickOutlook(pick=pick, next_pick=next_pick, expiring=expiring))
    return tuple(outlooks)


def _widest_disagreements(
    board: ValueBoard, expected: Mapping[int, int], count: int
) -> tuple[RankDisagreement, ...]:
    """The board's sharpest departures from the market, widest first.

    Both places are counted over the players the market ranks and nobody else.
    ESPN ranks its whole player universe while the board ranks the pool it was
    handed, so differencing the two published numbers measures how deep the
    pool goes rather than any disagreement.

    Only a player one ordering or the other puts inside the draft counts:
    nobody argues over a player neither side takes.
    """
    against_market = [
        line for line in board.entries if line.candidate.player_id in expected
    ]
    scored: list[RankDisagreement] = []
    for place, line in enumerate(against_market, start=1):
        market_place = expected[line.candidate.player_id]
        if min(place, market_place) <= board.draft_depth:
            scored.append(RankDisagreement(entry=line, distance=market_place - place))
    scored.sort(key=lambda found: (-abs(found.distance), found.entry.rank))
    return tuple(scored[:count])


def build_tier_sheet(
    board: ValueBoard, *, owner_picks: Sequence[int], disagreements: int
) -> TierSheet:
    """Cut the board into tiers and read it against the owner's seat."""
    tiers = _cut_tiers(board)
    expected = expected_pick_order(line.candidate for line in board.entries)
    return TierSheet(
        tiers=tiers,
        picks=_pick_outlooks(tiers, owner_picks, expected),
        disagreements=_widest_disagreements(board, expected, disagreements),
    )
