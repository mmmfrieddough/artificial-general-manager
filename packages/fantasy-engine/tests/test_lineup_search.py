"""A lineup missed here is never offered, and nothing else would show it."""

import random
from itertools import combinations
from math import fsum

from fantasy_engine.lineup_search import legal_lineups


def seatable(
    players: tuple[int, ...], slots: dict[int, set[int]], open_: list[int]
) -> bool:
    if not players:
        return True
    first, *rest = players
    return any(
        slot in slots[first]
        and seatable(tuple(rest), slots, open_[:at] + open_[at + 1 :])
        for at, slot in enumerate(open_)
    )


def test_every_legal_lineup_is_found_from_the_best_down() -> None:
    for seed in range(60):
        rng = random.Random(seed)
        seats = {slot: rng.randint(0, 2) for slot in range(4)}
        open_ = [slot for slot, count in seats.items() for _ in range(count)]
        slots = {
            player: set(rng.sample(range(4), rng.randint(1, 3)))
            for player in range(rng.randint(0, 8))
        }
        worth = {player: float(rng.randint(1, 6)) for player in slots}
        size = max(
            size
            for size in range(len(open_) + 1)
            if any(seatable(one, slots, open_) for one in combinations(slots, size))
        )
        legal = {
            frozenset(one)
            for one in combinations(slots, size)
            if seatable(one, slots, open_)
        }

        found = legal_lineups(slots, worth, seats, most=10_000)
        assert len(found) == len(legal)
        assert set(found) == legal
        totals = [fsum(worth[player] for player in one) for one in found]
        assert totals == sorted(totals, reverse=True)
        assert legal_lineups(slots, worth, seats, most=3) == found[:3]
