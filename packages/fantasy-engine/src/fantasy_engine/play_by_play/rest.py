"""Correlate substitutions across drives in the same blowout."""

import numpy as np

from .parameters import Array, Fit, expit
from .simulation import BLOCK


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
    rng: np.random.Generator,
    game: Array,
    clock: Array,
    margin: Array,
    no_pass: Array,
    resting_qb: Array,
) -> Array:
    eligible = (abs(margin) > 8) & (clock >= 0)
    role = roles(clock, margin, resting_qb, no_pass)
    neutral = roles(clock, np.sign(margin) * 7, np.zeros(len(game)), no_pass)
    ratio = expit(role @ fit["skill"]) / expit(neutral @ fit["skill"])
    bench = (rng.random((BLOCK, 2))[game] > ratio) & eligible[:, None]
    return np.column_stack([np.zeros(len(game), bool), bench, resting_qb])
