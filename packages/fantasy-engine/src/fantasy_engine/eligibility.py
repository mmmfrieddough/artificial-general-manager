"""Which of the league's starting slots each player may be placed in.

ESPN publishes the answer per player, as the slot ids that player is eligible
for, and that list is the whole of position eligibility: a slot admitting
several positions, a two-way player carrying defensive slots, and an
eligibility ESPN granted mid-season are all ordinary members of it.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class SlotGraph:
    """Every placement of a player into a starting slot the league allows."""

    seats: Mapping[int, int]
    """How many of each starting slot the lineup fields, keyed by ESPN's own
    slot id."""

    slots_by_player: Mapping[int, tuple[int, ...]]
    """The starting slots each player may fill, ascending. Empty for a player
    this lineup can only bench, which is a roster fact rather than a player
    left out."""


def build_slot_graph(
    eligibility: Mapping[int, Collection[int]],
    *,
    starting_slots: Mapping[int, int],
) -> SlotGraph:
    """Cross each player's eligibility against the lineup the league fields.

    `eligibility` is ESPN's own slot ids per player id, and `starting_slots`
    the league's slot counts with the bench and injured reserve already out.
    The ids are matched and never interpreted, so a slot nothing here can name
    still places the players eligible for it.

    ESPN sends every slot the game defines and zeroes the ones the league does
    not field.
    """
    seats = {slot: count for slot, count in sorted(starting_slots.items()) if count > 0}
    if not seats:
        raise ValueError("a lineup with no starting slot places nobody")
    return SlotGraph(
        seats=seats,
        slots_by_player={
            player_id: tuple(slot for slot in seats if slot in slots)
            for player_id, slots in eligibility.items()
        },
    )
