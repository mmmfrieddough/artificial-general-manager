"""What a team scores in a week whose players may each sit, its manager
starting the best lineup from whoever plays."""

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import sqrt
from statistics import fmean, pvariance
from typing import Protocol

from .season_odds import TeamScore, lineup_score
from .win_chance import Starter

DRAWS = 200
"""How many times who plays is drawn for one team's week."""


@dataclass(frozen=True, slots=True)
class Candidate:
    player_id: int
    slots: frozenset[int]
    """The starting slots he may fill: the one he is locked in, or none for a
    player locked out of the lineup."""

    starter: Starter
    """As he counts if he plays."""

    sits: float
    locked: bool = False
    """He keeps his seat whether or not he plays."""


class Seated(Protocol):
    @property
    def locked(self) -> bool: ...


def in_seating_order(
    candidates: Sequence[Candidate], seats: Mapping[int, int]
) -> list[tuple[Candidate, list[int]]]:
    """A locked player first, then by projection, each with the seats he fits."""
    return [
        (one, sorted(one.slots & seats.keys()))
        for one in sorted(
            candidates,
            key=lambda one: (not one.locked, -one.starter.projection, one.player_id),
        )
    ]


def seat_best[T: Seated](
    ranked: Sequence[tuple[T, Sequence[int]]], seats: Mapping[int, int]
) -> tuple[T, ...]:
    """The highest-projected players who can all be seated at once. Taking them
    in seating order and reseating the others to make room finds the best set."""
    holders: dict[int, list[int]] = {slot: [] for slot in seats}
    room = sum(seats.values())

    def seat(index: int, tried: set[int]) -> bool:
        for slot in ranked[index][1]:
            if slot in tried:
                continue
            tried.add(slot)
            held = holders[slot]
            if len(held) < seats[slot]:
                held.append(index)
                return True
            for place, holder in enumerate(held):
                if not ranked[holder][0].locked and seat(holder, tried):
                    held[place] = index
                    return True
        return False

    seated: list[T] = []
    for index, (candidate, _) in enumerate(ranked):
        if len(seated) == room:
            break
        if seat(index, set()):
            seated.append(candidate)
    return tuple(seated)


def uncertain_week(
    candidates: Sequence[Candidate], seats: Mapping[int, int], *, week: int, seed: int
) -> TeamScore:
    """The team's expected score and its spread, over who plays as well as over
    how those who do score.

    Each player's draws are his own for the week, so a move that leaves him
    alone leaves them where they were.
    """
    luck = {
        one.player_id: random.Random(f"{seed}/{week}/{one.player_id}")
        for one in candidates
        if 0.0 < one.sits < 1.0
    }
    ranked = in_seating_order(candidates, seats)
    scores: dict[frozenset[int], TeamScore] = {}
    by_lineup: dict[tuple[int, ...], TeamScore] = {}
    drawn: list[TeamScore] = []
    for _ in range(DRAWS if luck else 1):
        out = frozenset(
            one.player_id
            for one in candidates
            if one.sits >= 1.0
            or (one.player_id in luck and luck[one.player_id].random() < one.sits)
        )
        if out not in scores:
            seated = seat_best(
                [one for one in ranked if one[0].locked or one[0].player_id not in out],
                seats,
            )
            playing = [one for one in seated if one.player_id not in out]
            lineup = tuple(one.player_id for one in playing)
            if lineup not in by_lineup:
                by_lineup[lineup] = lineup_score([one.starter for one in playing])
            scores[out] = by_lineup[lineup]
        drawn.append(scores[out])
    means = [score.mean for score in drawn]
    variance = fmean(score.spread**2 for score in drawn) + pvariance(means)
    return TeamScore(mean=fmean(means), spread=sqrt(variance))
