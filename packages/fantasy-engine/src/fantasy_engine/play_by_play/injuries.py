"""Draw who gets hurt in a simulated game and how long he stays out."""

from collections.abc import Callable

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


def lost_work(risk: Array, work: Array, seconds: int, fit: Fit) -> Array:
    """The fraction of his remaining work each player can expect to lose to
    injuries still to come, given his projected work for the whole game."""
    touch, other = risk.T
    chance = touch * work + other * SNAPS
    remaining = max(seconds, 1) / 3600
    # How much of the game is left as each quarter starts and ends.
    start = np.minimum(np.array([4, 3, 2, 1]) / 4, remaining)
    end = np.minimum(np.array([3, 2, 1, 0]) / 4, remaining)
    hurt = fit["hurt_clock"] * (start - end) / remaining
    brief = float(fit["delays"][:-1] @ DELAYS[:-1]) / SNAPS
    gone = fit["delays"][-1] * (start + end) / 2
    return np.asarray(chance * (hurt @ (gone + brief)))


def injure(
    risk: Array,
    fit: Fit,
    rng: np.random.Generator,
    game: Array,
    quarter: Array,
    down: Array,
    active: Array,
    carrier: Callable[[Array], Array],
) -> tuple[Array, Array]:
    """Who is on the field for each play once the injuries are drawn, and who left
    each game for good. `carrier` gives the row of whoever gets the ball on each play
    when those players are available."""
    draws = rng.random(active.shape)
    clock = fit["hurt_clock"][quarter]
    snaps = down.cumsum()
    # Few draws could mean an injury even on a touch. Only those need another look.
    plays, players = np.nonzero(draws < risk.max(1) * clock[:, None])
    draws = draws[plays, players]
    touch, other = risk[players].T * clock[plays]
    other = other * down[plays]
    ends = np.searchsorted(game, game[plays], side="right")
    healthy = active
    while True:
        chance = np.where(carrier(active)[plays] == players, touch, other)
        hurt = draws < chance
        # Below the chance the draw is uniform. Reuse it for the delay, so that an
        # injury in one game never moves the random stream for another.
        scaled = (draws[hurt] / chance[hurt])[:, None]
        waits = DELAYS[(scaled >= fit["delays"].cumsum()[:-1]).sum(1)]
        before, active = active, healthy.copy()
        left = np.zeros((BLOCK, len(risk)), bool)
        for play, player, wait, end in zip(
            plays[hurt], players[hurt], waits, ends[hurt], strict=True
        ):
            # He cannot be hurt again on a play an earlier injury already cost him.
            if active[play, player]:
                later = slice(play + 1, end)
                missed = snaps[later] - down[later] - snaps[play]
                active[later, player] &= missed >= wait
                left[game[play], player] = wait == np.inf
        # An injury gives its later plays to teammates, who can be hurt on them, and
        # changes nothing before it. So the draw settles in the order of the plays.
        if np.array_equal(before, active):
            return active, left
