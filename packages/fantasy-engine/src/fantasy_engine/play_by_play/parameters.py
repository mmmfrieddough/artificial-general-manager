"""Expand the compact pass and clock fits once per process."""

from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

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
    # Each fit uses only prior seasons. Rows group QBs and other skill players
    # separately. Columns give probabilities of missing 0, 1, or 5 offensive
    # snaps, or the rest of the game.
    fit["returns"] = np.array(
        [[0.13540, 0.34455, 0.05427, 0.46578], [0.07833, 0.33506, 0.14957, 0.43704]]
        if year >= 2026
        else [[0.229, 0.185, 0.053, 0.533], [0.071, 0.355, 0.103, 0.471]]
    )
    # Rows are RB, WR, and TE. Columns give the chance of an injury on a play
    # where he gets the ball and on any other snap by his offense.
    fit["hurt"] = np.array(
        [[0.00343, 0.00041], [0.00766, 0.00053], [0.00732, 0.00035]]
        if year >= 2026
        else [[0.00319, 0.00053], [0.00672, 0.00059], [0.00727, 0.00038]]
    )
    # That chance in each quarter over its average.
    fit["hurt_clock"] = np.array(
        [0.624, 0.969, 1.011, 1.396] if year >= 2026 else [0.659, 0.860, 1.047, 1.434]
    )
    # Chances that an injury costs one snap, five, or the rest of the game.
    fit["delays"] = np.array(
        [0.2162, 0.0965, 0.6873] if year >= 2026 else [0.2280, 0.0660, 0.7060]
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
        (fit["levels"], air.ravel(), after.ravel(), fit["clock"], fit["sudden"])
    )
    if not np.isfinite(table).all():
        raise ValueError("Invalid snap fit")
    return fit, table.tobytes()
