"""The sets of players that can fill a lineup's open seats."""

from collections.abc import Collection, Mapping
from heapq import heapify, heappop, heappush
from math import fsum


def legal_lineups(
    players: Mapping[int, Collection[int]],
    worth: Mapping[int, float],
    seats: Mapping[int, int],
    *,
    most: int,
) -> list[frozenset[int]]:
    """Every set of `players` that fills as many of the seats as they can, the
    highest total `worth` first, and no more than `most` of them.

    `players` gives the slots each one fits. Any such set but the best is one
    exchange from another worth at least as much, so following exchanges from the
    best reaches them all in order.
    """
    ranked = sorted(players, key=lambda player: (-worth[player], player))
    best = frozenset(
        held for holders in _seated(ranked, players, seats).values() for held in holders
    )

    def entry(lineup: frozenset[int]) -> tuple[float, list[int]]:
        return -fsum(worth[player] for player in lineup), sorted(lineup)

    found: list[frozenset[int]] = []
    queue, seen = [entry(best)], {best}
    heapify(queue)
    while queue and len(found) < most:
        lineup = frozenset(heappop(queue)[1])
        found.append(lineup)
        holders = _seated(sorted(lineup), players, seats)
        for player in ranked:
            if player in lineup:
                continue
            for leaving in _making_way(player, players, holders):
                other = lineup - {leaving} | {player}
                if other not in seen:
                    seen.add(other)
                    heappush(queue, entry(other))
    return found


def _seated(
    order: Collection[int],
    players: Mapping[int, Collection[int]],
    seats: Mapping[int, int],
) -> dict[int, list[int]]:
    """Who holds each slot once everyone who can be is seated, in order."""
    holders: dict[int, list[int]] = {slot: [] for slot in seats}

    def seat(player: int, tried: set[int]) -> bool:
        for slot in sorted(holders.keys() & players[player]):
            if slot in tried:
                continue
            tried.add(slot)
            held = holders[slot]
            if len(held) < seats[slot]:
                held.append(player)
                return True
            for place, holder in enumerate(held):
                if seat(holder, tried):
                    held[place] = player
                    return True
        return False

    for player in order:
        seat(player, set())
    return holders


def _making_way(
    player: int,
    players: Mapping[int, Collection[int]],
    holders: Mapping[int, Collection[int]],
) -> set[int]:
    """Who can leave for `player` to start, the rest reseated to make room."""
    leaving: set[int] = set()
    reached = set(holders.keys() & players[player])
    pending = list(reached)
    while pending:
        for holder in holders[pending.pop()]:
            leaving.add(holder)
            further = (holders.keys() & players[holder]) - reached
            reached |= further
            pending.extend(further)
    return leaving
