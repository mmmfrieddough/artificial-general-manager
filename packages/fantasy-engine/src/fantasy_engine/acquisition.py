"""Which channel a league acquires through, and what a claim through it costs.

A player is taken by an immediate add, by a claim ordered on waiver position,
or by a claim priced in budget, and nothing about one of those transfers to
another. So what has to be established before anything else is which of them
the league is on, and a league whose settings do not say is refused rather than
assumed.

The order half is the position itself: where the owner sits, who claims ahead
of him, and what a successful claim leaves him holding. Whether the position is
worth spending is a judgement about a season; what spending it costs is not.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum, auto

NO_WAIVERS = "FREEAGENCY"
"""ESPN's token for a league where an available player is taken outright. The
waiver settings stay populated beside it and mean nothing there, so this token
is the only thing that says whether a claim exists at all."""

WAIVER_ACQUISITION_TYPES = frozenset({"WAIVERS_TRADITIONAL", "WAIVERS_CONTINUOUS"})
"""The tokens under which a player is claimed rather than added. They differ in
when a player reaches waivers, not in how a claim between two teams is
settled."""


class ClaimAllocation(StrEnum):
    """How a league settles two teams wanting the same player."""

    # `auto()` under `StrEnum` makes each value the lowercased member name, so
    # renaming a member changes what serializes.
    IMMEDIATE = auto()
    """No claim at all: the player belongs to whoever asks first."""

    PRIORITY = auto()
    """A league-wide order, whose cost depends on the order model below."""

    BUDGET = auto()
    """A sealed first-price bid against a seasonal budget."""


class WaiverOrderModel(StrEnum):
    """What a successful claim does to the claimant's place in the order."""

    RESET = auto()
    """The order is regenerated each period from the league's own rule, so a
    claim costs nothing that carries forward."""

    ROLLING = auto()
    """The claimant drops to last, which makes the position a resource with a
    single use."""


@dataclass(frozen=True, slots=True)
class WaiverPosition:
    """One team's place in the order, as the owner's own claim meets it."""

    team_id: int
    rank: int
    claims_first: bool
    """Whether this team's claim on the same player beats the owner's."""

    passed_by_claim: bool
    """Whether a successful claim by the owner would leave this team ahead of
    him. Every team not already claiming ahead of him is, since he lands at
    the back of the order. Nobody is under the reset model, where the order is
    rebuilt at the period boundary rather than by use."""


@dataclass(frozen=True, slots=True)
class WaiverOrder:
    """The league-wide order, and what one successful claim would do to it."""

    model: WaiverOrderModel
    rank: int
    """Where the owner sits. A lower number claims earlier."""

    positions: tuple[WaiverPosition, ...]
    """Every team, in claiming order."""

    rank_after_claim: int | None
    """Where a successful claim leaves the owner, and nothing under the reset
    model: there the claim moves no team, and what the next period's order
    holds comes from the league's regeneration rule rather than from this."""


def resolve_claim_allocation(
    *, acquisition_type: str, uses_budget: bool
) -> ClaimAllocation:
    """Which channel this league acquires through.

    A token nothing here decodes is refused rather than read as one of the
    three. The allocation decides which currency an acquisition is even priced
    in, so a guess at it is not a small error: it is a confident answer about a
    league that works another way.
    """
    if acquisition_type == NO_WAIVERS:
        return ClaimAllocation.IMMEDIATE
    if acquisition_type not in WAIVER_ACQUISITION_TYPES:
        raise ValueError(
            f"'{acquisition_type}' is not an acquisition type this decodes, so "
            "whether the league claims on priority, claims on budget, or does "
            "not claim at all cannot be established"
        )
    return ClaimAllocation.BUDGET if uses_budget else ClaimAllocation.PRIORITY


def waiver_order(
    ranks: Mapping[int, int], *, team_id: int, model: WaiverOrderModel
) -> WaiverOrder:
    """Read the owner's position out of the league-wide order.

    `ranks` is every team's published place, which is the whole exposure: no
    read states which end of it claims first, and that the lowest number does
    is inferred from the range. Ahead and behind are settled by comparing the
    numbers rather than by counting from either end, so an order a commissioner
    has edited into something other than one number per team still answers.

    Under the rolling model a successful claim leaves the owner at the back,
    so every team not already claiming ahead of him ends up there. A team level
    with him counts among those, since claiming leaves it above him. Under the
    reset model both of those are empty rather than computed.
    """
    if team_id not in ranks:
        raise ValueError(
            f"team {team_id} holds no place in the waiver order, which lists "
            f"{sorted(ranks)}"
        )
    own = ranks[team_id]
    rolling = model is WaiverOrderModel.ROLLING
    return WaiverOrder(
        model=model,
        rank=own,
        positions=tuple(
            WaiverPosition(
                team_id=team,
                rank=rank,
                claims_first=rank < own,
                passed_by_claim=rolling and rank >= own and team != team_id,
            )
            for team, rank in sorted(
                ranks.items(), key=lambda place: (place[1], place[0])
            )
        ),
        rank_after_claim=max(ranks.values()) if rolling else None,
    )
