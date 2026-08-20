"""The tier sheet: what the ordered board cannot carry.

A ranking written to ESPN gives order and nothing else, so a sixty-point cliff
and a half-point gap render identically in the room. The sheet is delivered
outside ESPN and carries the rest: where the value curve breaks, when the owner
picks, which tiers will not reach their next pick, and where the board disagrees
most with the market it is drafting against.

A tier break is the only real source of draft urgency, which is why the sheet is
worth little without the owner's seat: the last player in a tier costs the whole
gap to the next one, and whether that cost lands on this pick depends entirely
on when the owner picks again.
"""

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .draft_board import BoardEntry, ValueBoard, market_key
from .position import Position

TIER_BREAK_MULTIPLE = 4.0
"""How far a gap must exceed the median gap around it to be a cliff.

Measured insensitive: 3.0, 4.0, and 6.0 give five, five, and four breaks in the
top sixteen of the fixture, which is what makes a chosen constant defensible
where a fitted cluster count would not be.
"""

TIER_BREAK_WINDOW = 10
"""Half-width of the neighbourhood the median gap is taken over.

Normalizing against the whole position instead was measured wrong: a positional
tail is nearly flat, which drags the median toward zero until almost any early
gap clears any plausible multiple.
"""


@dataclass(frozen=True, slots=True)
class Tier:
    """A run of players at one position with no cliff between them."""

    position: Position
    entries: tuple[BoardEntry, ...]
    gap_below: float | None
    """Points between the last of these players and the next one down, or
    nothing where the position ends here. It is what missing the tier costs,
    and printing it leaves a poor cut visible rather than authoritative."""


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
    """ESPN's rank less the board's, so a positive distance is a player the
    board is higher on than the room. These are the picks the room will apply
    pressure at, and the only thing that helps is having the reasoning in
    hand."""


@dataclass(frozen=True, slots=True)
class TierSheet:
    tiers: tuple[Tier, ...]
    picks: tuple[PickOutlook, ...]
    disagreements: tuple[RankDisagreement, ...]


def owner_pick_numbers(*, draft_slot: int, teams: int, rounds: int) -> tuple[int, ...]:
    """The overall pick numbers a snake draft gives one seat.

    Odd rounds run the order forward and even rounds run it back, so the
    distance to the next pick alternates and the turn is the back-to-back pair
    the reversal creates.
    """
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


def _expected_picks(board: ValueBoard) -> dict[int, int]:
    """The pick each player is expected to go at, running the draft in the
    market's own order.

    The board already prices replacement on that assumption. Predicting survival
    from board order instead would assume the rest of the room drafts from this
    board, which is exactly what the disagreements say it will not.
    """
    ranked = sorted(
        (
            line.candidate
            for line in board.entries
            if line.candidate.draft_rank is not None
        ),
        key=market_key,
    )
    return {candidate.player_id: pick for pick, candidate in enumerate(ranked, start=1)}


def _survives_to(tier: Tier, pick: int, expected: Mapping[int, int]) -> bool:
    """Whether the market leaves any of the tier for the owner at `pick`.

    A player the market publishes no rank for is one it expects to go
    undrafted, so a tier holding one never empties.
    """
    return any(
        line.candidate.player_id not in expected
        or expected[line.candidate.player_id] >= pick
        for line in tier.entries
    )


def _pick_outlooks(
    tiers: Sequence[Tier], owner_picks: Sequence[int], expected: Mapping[int, int]
) -> tuple[PickOutlook, ...]:
    outlooks: list[PickOutlook] = []
    for index, pick in enumerate(owner_picks):
        following = owner_picks[index + 1 :]
        next_pick = following[0] if following else None
        expiring = (
            tuple(
                tier
                for tier in tiers
                if _survives_to(tier, pick, expected)
                and not _survives_to(tier, next_pick, expected)
            )
            if next_pick is not None
            else ()
        )
        outlooks.append(PickOutlook(pick=pick, next_pick=next_pick, expiring=expiring))
    return tuple(outlooks)


def _widest_disagreements(
    board: ValueBoard, count: int
) -> tuple[RankDisagreement, ...]:
    """The board's sharpest departures from the market, widest first.

    A player the market leaves unranked is not a disagreement: there is no
    second opinion to differ from.
    """
    scored = [
        RankDisagreement(entry=line, distance=line.candidate.draft_rank - line.rank)
        for line in board.entries
        if line.candidate.draft_rank is not None
    ]
    scored.sort(key=lambda found: (-abs(found.distance), found.entry.rank))
    return tuple(scored[:count])


def build_tier_sheet(
    board: ValueBoard, *, owner_picks: Sequence[int], disagreements: int
) -> TierSheet:
    """Cut the board into tiers and read it against the owner's seat."""
    tiers = _cut_tiers(board)
    expected = _expected_picks(board)
    return TierSheet(
        tiers=tiers,
        picks=_pick_outlooks(tiers, owner_picks, expected),
        disagreements=_widest_disagreements(board, disagreements),
    )
