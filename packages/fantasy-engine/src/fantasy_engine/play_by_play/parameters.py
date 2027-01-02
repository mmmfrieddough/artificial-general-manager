"""Expand the compact pass and clock fits once per process."""

from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from .runbacks import fitted, packed

type Array = NDArray[Any]
type Fit = dict[str, Array]


def expit(x: Array) -> Array:
    return np.asarray(1 / (1 + np.exp(-x)))


def softmax(x: Array) -> Array:
    p = np.exp(x - x.max(axis=-1, keepdims=True))
    return np.asarray(p / p.sum(axis=-1, keepdims=True))


DEPTH = np.arange(-15, 66)
YAC = np.arange(-4, 76)


def features(d: Array, y: Array, f: Array, a: Array) -> Array:
    d, y, f, a = np.broadcast_arrays(d, y, f, a)
    left = y - a
    end = f - a
    l = np.log1p(y) / 3
    behind = np.tanh((a - 1) / 3)
    deep = np.tanh((a - 10) / 12)
    goal = np.exp(-f / 12)
    sticks = np.exp(-abs(left) / 2.0)
    reach = np.tanh((a - y) / 2.0)
    late = (d >= 3).astype(float)
    endzone = (end <= 0).astype(float)
    group = [a < 0, a == 0, behind, deep, deep**2, a / 25, (a / 30) ** 2]
    shape = [
        *group,
        sticks,
        reach,
        endzone,
        np.exp(-abs(end) / 2),
        np.minimum(end, 0) / 5,
    ]
    return np.stack(
        [
            *shape,
            *(z * late for z in shape),
            *(z * l for z in group),
            *(z * goal for z in group),
            l * late * reach,
            l * late * sticks,
            reach * (d == 4),
            sticks * (d == 4),
            deep * (d == 2),
            behind * (d == 2),
            deep * (d == 4),
            goal * reach,
            goal * sticks,
            (a == y),
            (left == -1),
            np.ones_like(a),
            l,
            goal,
            late,
            d == 2,
            d == 4,
        ],
        axis=-1,
    ).astype(float)


def hazard(n: Array, a: int | Array, left: Array, end: Array) -> Array:
    n, a, left, end = np.broadcast_arrays(n, a, left, end)
    behind = np.tanh((1 - a) / 3)
    deep = np.tanh((a - 10) / 10)
    short = np.exp(-np.maximum(n, 0) / 4)
    sticks = left - n
    goal = end - n
    return np.stack(
        [
            np.ones_like(n),
            n == -4,
            n == -3,
            n == -2,
            n == -1,
            n == 0,
            n == 1,
            n == 2,
            n == 3,
            n == 4,
            short,
            np.log1p(np.maximum(n, 0)) / 4,
            behind,
            deep,
            deep**2,
            behind * short,
            deep * short,
            behind * (n == 0),
            deep * (n == 0),
            behind * (n < 0),
            a < 0,
            np.tanh(sticks / 3),
            np.exp(-abs(sticks) / 2),
            sticks == 0,
            sticks == -1,
            sticks == -2,
            (left <= 0) * short,
            (left <= 0) * (n == 0),
            np.exp(-goal / 4),
            goal == 1,
            goal == 2,
            short * np.exp(-end / 6),
        ],
        axis=-1,
    ).astype(float)


@cache
def parameters(year: int) -> tuple[Fit, bytes]:
    with np.load(Path(__file__).with_name(f"fit-{year}.npz"), allow_pickle=False) as z:
        fit = dict(z)
    fit["modern"] = np.asarray(year >= 2025)
    # Rows are QBs, other skill players a play announced hurt, and those known
    # only from a tag or a note. Columns give probabilities of missing 0, 1, or
    # 5 offensive snaps, or the rest of the game. Each fit uses only prior
    # seasons, except that the last row for 2026 is fitted on 2026 itself.
    # Earlier seasons have no such data, so theirs repeats the row before.
    fit["returns"] = np.array(
        [
            [0.13250, 0.35340, 0.05279, 0.46131],
            [0.06782, 0.35584, 0.14159, 0.43475],
            [0.03720, 0.19515, 0.07765, 0.69000],
        ]
        if year >= 2026
        else [
            [0.225, 0.182, 0.051, 0.542],
            [0.069, 0.357, 0.102, 0.472],
            [0.069, 0.357, 0.102, 0.472],
        ]
    )
    # Rows are RB, WR, and TE. Columns give the chance of an injury on a play
    # where he gets the ball and on any other snap by his offense.
    fit["hurt"] = np.array(
        [[0.00373, 0.00034], [0.00873, 0.00050], [0.00773, 0.00030]]
        if year >= 2026
        else [[0.00363, 0.00042], [0.00794, 0.00053], [0.00788, 0.00032]]
    )
    # That chance in each quarter over its average.
    fit["hurt_clock"] = np.array(
        [0.635, 0.945, 1.031, 1.389] if year >= 2026 else [0.683, 0.833, 1.066, 1.418]
    )
    # Chances that an injury costs one snap, five, or the rest of the game.
    fit["delays"] = np.array(
        [0.2374, 0.0944, 0.6682] if year >= 2026 else [0.2366, 0.0676, 0.6957]
    )
    # Chances that a player in doubt keeps each share of his snaps in roles.KEPT.
    fit["limited"] = np.array(
        [0.792, 0.123, 0.043, 0.026, 0.016]
        if year >= 2026
        else [0.777, 0.123, 0.056, 0.021, 0.023]
    )
    # That share is raised to this power in each quarter, so it falls through the game.
    fit["late"] = np.array(
        [0.51, 0.84, 1.07, 1.80] if year >= 2026 else [0.40, 0.80, 1.25, 1.88]
    )
    # Rows predict completions, interceptions, sacks, and yards per attempt
    # from an intercept and the starter's standardized projected rate.
    fit["relief"] = np.array(
        [
            [0.59378, 0.01491],
            [0.03440, -0.00365],
            [0.08056, 0.00857],
            [6.04204, 0.50901],
        ]
        if year >= 2026
        else [
            [0.59563, 0.01606],
            [0.03138, -0.00422],
            [0.07317, 0.00560],
            [6.20644, 0.38161],
        ]
    )
    # The extra columns flag a prior starter projection for the backup
    # and give the slope on his standardized rate from that projection.
    fit["known_relief"] = np.array(
        [
            [0.58990, 0.01488, 0.00768, 0.01265],
            [0.03966, -0.00344, -0.00699, 0.00100],
            [0.09396, 0.01047, -0.01215, 0.02552],
            [6.06043, 0.45121, 0.03093, 0.45235],
        ]
        if year >= 2026
        else [
            [0.59449, 0.01512, 0.00597, 0.01333],
            [0.03559, -0.00378, -0.00598, -0.00046],
            [0.08067, 0.00668, -0.00476, 0.01473],
            [6.14187, 0.32596, 0.00290, 0.48077],
        ]
    )
    fit["designed"] = np.array(0.06085 if year >= 2026 else 0.05128)
    # Logistic coefficients in the feature order returned by roles.silence.
    fit["silence"] = np.array(
        [-2.7478, 1.118, 0.8514, 0.1767, -1.0936, -0.8603]
        if year >= 2026
        else [-2.6273, 0.8439, 0.8874, 0.1108, -0.9406, -0.942]
    )
    # Once the next overtime score wins, logistic coefficients for kicking before
    # fourth down and for running otherwise: an intercept, the down from second,
    # and tens of yards from the 25. Last, the chance to kick in the final 20
    # seconds.
    fit["sudden"] = np.array(
        [-2.590, 1.044, -1.317, 2.011, -0.468, -0.938, 0.824]
        if year >= 2026
        else [-2.522, 0.709, -1.007, 2.660, -0.493, -1.614, 0.833]
    )
    # Near a team's own goal line, by its yards from it: log odds shifts for a run,
    # a sack, a completion, and a run that ends behind the line, each times
    # exp(-yards / 5), then for a sack that ends behind it, times the yards. Last,
    # the chance that an offensive penalty is in the end zone, times exp(-yards / 5).
    fit["backed_up"] = np.array(
        [1.44, -1.88, -0.35, -0.52, -0.19, 0.139]
        if year >= 2026
        else [1.38, -1.53, -0.24, -0.55, -0.18, 0.138]
    )
    kicks = fitted(year)
    fit["lineman_scores"] = np.array(kicks["kept_fumble_unlisted"])
    b, c, by = fit["depth"], fit["conditional"], fit["yac"]
    # Each down, distance, and field position has a depth CDF and the
    # conditional chances of interception, completion, and no target.
    air = np.empty((4 * 20 * 99, 4, 81))
    for i in range(0, len(air), 300):
        idx = np.arange(i, min(i + 300, len(air)))[:, None]
        d, yards, f = idx // 1980 + 1, idx // 99 % 20 + 1, idx % 99 + 1
        x = features(d, yards, f, DEPTH)
        logits = x[..., :-6] @ b[:-81] + b[-81:]
        eta = np.where(DEPTH <= f + 9, logits, -np.inf)
        air[idx.ravel(), 0] = softmax(eta).cumsum(1)
        air[idx.ravel(), 1:] = expit(x @ c.T).transpose(0, 2, 1)
    air[:, 0, -1] = 1
    after = np.empty((36, 21, 17, len(YAC)))
    for i in range(36):
        left = np.arange(-5, 16)[:, None, None]
        # Index by the distance still to run at each yard, not by the
        # distance at the catch. The last index means open field.
        end = np.arange(1, 18)[None, :, None] + YAC
        end[:, -1, :] = 100

        h = expit(hazard(YAC, i - 10, left, end) @ by)
        after[i] = h
    after[..., -1] = 1
    table = np.concatenate(
        (
            fit["levels"],
            air.ravel(),
            after.ravel(),
            fit["clock"],
            fit["sudden"],
            fit["backed_up"],
            packed(kicks),
        )
    )
    if not np.isfinite(table).all():
        raise ValueError("Invalid snap fit")
    return fit, table.tobytes()
