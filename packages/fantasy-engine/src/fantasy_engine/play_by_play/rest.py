"""Correlate substitutions across drives in the same blowout."""

import numpy as np

from .parameters import Array, Fit, expit
from .simulation import BLOCK


def design(t: Array, lead: Array, final: Array, week: Array, quality: Array) -> Array:
    ahead = lead > 0
    mag = np.minimum(np.abs(lead), 45)
    gap = np.maximum(0, (mag - 10) / 10)
    clock = (900 - t) / 450
    late = clock.clip(0, 2)
    end = expit((360 - t) / 85)
    stretch = expit((680 - t) / 150)
    return np.column_stack(
        [
            np.ones_like(t),
            clock,
            late,
            mag / 14,
            ahead,
            gap,
            late * gap,
            gap * ahead,
            late * ahead,
            mag >= 17,
            mag >= 25,
            stretch * gap,
            end * gap,
            stretch * gap * ahead,
            end * gap * ahead,
            final,
            week / 9,
            quality,
            quality * gap,
            quality * late,
        ]
    )


def roles(t: Array, lead: Array, other: Array, nopass: Array) -> Array:
    mag = np.abs(lead)
    l = (lead > 0) * 1.0
    late = np.clip((1050 - t) / 700, 0, 1.5)
    b = np.clip((mag - 8) / 16, 0, 1.5)
    return np.column_stack(
        [
            np.ones(len(t)),
            l,
            late,
            b,
            b * late,
            l * late,
            l * b,
            l * b * late,
            mag >= 17,
            mag >= 25,
            other,
            nopass,
            nopass * late,
            other * b,
            nopass * b,
            other * late,
        ]
    )


def rest(
    fit: Fit,
    week: int,
    rng: np.random.Generator,
    game: Array,
    clock: Array,
    margin: Array,
    no_pass: Array,
    resting_qb: bool,
) -> Array:
    w = np.full(len(game), week)
    q = np.zeros(len(game))
    x = design(clock, margin, w == 18, w, q)
    # Only the excess over a one-score game counts as a blowout substitution.
    # Ordinary QB exits are sampled separately.
    base = design(clock, np.sign(margin) * 7, w == 18, w, q)
    strength = np.clip((1200 - clock) / 300, 0, 1) * np.clip(
        (abs(margin) - 8) / 9, 0, 1
    )
    prob = np.maximum(
        0, expit(x @ fit["qb"] + strength * fit["cal"]) - expit(base @ fit["qb"])
    )
    eligible = (abs(margin) > 8) & (clock >= 0)
    change = (rng.random(len(game)) < prob) & eligible & ~no_pass
    first = np.full(BLOCK, len(game))
    np.minimum.at(first, game[change], np.flatnonzero(change))
    replaced = np.arange(len(game)) >= first[game]
    role = roles(clock, margin, replaced | resting_qb, no_pass)
    neutral = roles(clock, np.sign(margin) * 7, np.zeros(len(game)), no_pass)
    ratio = expit(role @ fit["skill"]) / expit(neutral @ fit["skill"])
    bench = (rng.random((BLOCK, 2))[game] > ratio) & eligible[:, None]
    if resting_qb:
        # The starter is already on the bench. A second substitution
        # here would send him back in for the relief quarterback.
        replaced[:] = False
    return np.column_stack([np.zeros(len(game), bool), bench, replaced])
