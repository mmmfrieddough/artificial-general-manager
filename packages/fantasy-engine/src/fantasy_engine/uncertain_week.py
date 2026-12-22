"""What a team scores in a week whose players may each sit, its manager
starting the best lineup from whoever plays."""

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import sqrt
from statistics import fmean, pvariance

from .season_odds import TeamScore
from .win_chance import Starter, lineup_spread, projected_points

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


def seat_best(
    candidates: Sequence[Candidate], seats: Mapping[int, int]
) -> tuple[Candidate, ...]:
    """The highest-projected players who can all be seated at once, a locked
    one first. Taking them in projection order and reseating the others to make
    room finds the best set."""
    ranked = sorted(
        candidates,
        key=lambda one: (not one.locked, -one.starter.projection, one.player_id),
    )
    holders: dict[int, list[int]] = {slot: [] for slot in seats}
    room = sum(seats.values())

    def seat(index: int, tried: set[int]) -> bool:
        for slot in sorted(ranked[index].slots & seats.keys() - tried):
            tried.add(slot)
            held = holders[slot]
            if len(held) < seats[slot]:
                held.append(index)
                return True
            for place, holder in enumerate(held):
                if not ranked[holder].locked and seat(holder, tried):
                    held[place] = index
                    return True
        return False

    seated: list[Candidate] = []
    for index, candidate in enumerate(ranked):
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
    scores: dict[frozenset[int], tuple[float, float]] = {}
    drawn: list[tuple[float, float]] = []
    for _ in range(DRAWS if luck else 1):
        out = frozenset(
            one.player_id
            for one in candidates
            if one.sits >= 1.0
            or (one.player_id in luck and luck[one.player_id].random() < one.sits)
        )
        if out not in scores:
            seated = seat_best(
                [one for one in candidates if one.locked or one.player_id not in out],
                seats,
            )
            playing = [one.starter for one in seated if one.player_id not in out]
            scores[out] = (projected_points(playing), lineup_spread(playing) ** 2)
        drawn.append(scores[out])
    means = [mean for mean, _ in drawn]
    variance = fmean(variance for _, variance in drawn) + pvariance(means)
    return TeamScore(mean=fmean(means), spread=sqrt(variance))
