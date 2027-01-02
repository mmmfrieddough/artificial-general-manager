"""Draw who gets hurt in a simulated game and how long he stays out."""

import numpy as np

from ..projection_model import RB, TE, WR
from .parameters import Array, Fit
from .simulation import BLOCK

SNAPS = 64
"""Offensive snaps in a typical game."""

DELAYS = np.array([1, 5, np.inf])
"""The snaps an injury can cost. The last is the rest of the game."""


def risks(pos: Array, fit: Fit) -> Array:
    """Each player's chance of an injury on a play where he gets the ball, and on
    any other offensive snap by his club."""
    rates = np.zeros((len(pos), 2))
    for role, row in zip((RB, WR, TE), fit["hurt"], strict=True):
        rates[pos == role] = row
    return rates


def lost_work(pos: Array, work: Array, fit: Fit) -> Array:
    """The fraction of his game each player can expect to lose to injuries."""
    touch, other = risks(pos, fit).T
    chance = touch * work + other * SNAPS
    # The injuries of a quarter come on average in the middle of it.
    left = np.array([7, 5, 3, 1]) / 8
    after = float(fit["hurt_clock"] @ left) / 4
    brief = float(fit["delays"][:-1] @ DELAYS[:-1]) / SNAPS
    return np.asarray(chance * (fit["delays"][-1] * after + brief))


def injure(
    risk: Array,
    fit: Fit,
    rng: np.random.Generator,
    game: Array,
    quarter: Array,
    down: Array,
    actor: Array,
    active: Array,
) -> Array:
    """Take hurt players out of `active` for the plays they miss, and return who
    left each game for good. `actor` is the row of whoever got the ball."""
    left = np.zeros((BLOCK, len(risk)), bool)
    touched = actor[:, None] == np.arange(len(risk))
    chance = np.where(touched, risk[:, 0], risk[:, 1] * down[:, None])
    chance *= fit["hurt_clock"][quarter, None]
    draws = rng.random(chance.shape)
    hurt = np.argwhere(draws < chance)
    # Below the chance the draw is uniform. Reuse it for the delay, so that an
    # injury in one game never moves the random stream for another.
    scaled = (draws[draws < chance] / chance[draws < chance])[:, None]
    waits = DELAYS[(scaled >= fit["delays"].cumsum()[:-1]).sum(1)]
    ends = np.searchsorted(game, game[hurt[:, 0]], side="right")
    snaps = down.cumsum()
    for (play, player), wait, end in zip(hurt, waits, ends, strict=True):
        # He cannot be hurt again on a play an earlier injury already cost him.
        if active[play, player]:
            later = slice(play + 1, end)
            missed = snaps[later] - down[later] - snaps[play]
            active[later, player] &= missed >= wait
            left[game[play], player] = wait == np.inf
    return left
