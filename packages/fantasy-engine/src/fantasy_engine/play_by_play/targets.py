"""Estimate team means and regulation tie probability by reweighting past games."""

import numpy as np

from .parameters import Array, Fit, expit, softmax


def tilt(lines: Array, goal: Array) -> Array:
    # Penalize extreme weights when the corpus cannot support the full target.
    theta = np.zeros(lines.shape[1])
    for _ in range(12):
        w = softmax(lines @ theta)
        m = w @ lines
        delta = m - goal + 0.15 * theta
        if np.max(abs(delta)) < 1e-7:
            break
        h = (lines.T * w) @ lines - np.outer(m, m) + np.eye(len(m)) * 0.15
        step = np.linalg.solve(h, delta)
        theta -= step / max(1, np.linalg.norm(step))
    return softmax(lines @ theta)


def strengths(
    fit: Fit, team: Array, defense: Array, qb: Array, home: bool
) -> tuple[Array, Array, float]:
    sample, aux = fit["sample"], fit["aux"]
    tied = fit["overtime"].astype(bool)

    def normalize(w: Array, rate: float) -> Array:
        w[tied] *= rate / w[tied].sum()
        w[~tied] *= (1 - rate) / w[~tied].sum()
        return w

    mu, sd, intercept, slope, site = fit["residual"].T
    x = team[:, [0, 1, 3, 4, 20, 23, 24, 25, 83, 86, 64]]
    target = x + intercept + (x - mu) / sd * slope + np.array([[1], [-1]]) * home * site
    d = defense[::-1]
    other = np.c_[team[:, [72, 84, 75, 74, 87]], d[:, [105, 97, 98, 120]]]
    mu, sd, beta = fit["lost"]
    other[:, 0] = np.maximum(
        0.05, fit["lost_mean"] + ((np.c_[team[:, 72], d[:, 96]] - mu) / sd) @ beta
    )
    scale = fit["error_scale"]
    extra = np.array([0.7, 0.6, 0.9, 0.8, 0.3, 0.45, 0.4, 0.3, 0.4]) / aux.std(
        (0, 1)
    ).clip(0.04)
    bank = np.concatenate([sample / scale, aux * extra], 2).reshape(len(sample), -1)
    w = tilt(bank, np.c_[target / scale, other * extra].ravel())
    points = d[:, 120]
    rate = float(
        expit(
            np.array([1, abs(points[0] - points[1]) / 6, (points.sum() - 44) / 7])
            @ fit["ot"]
        )
    )
    if fit["modern"]:
        w[fit["incompatible"]] = 0
    normalize(w, rate)
    avg = np.einsum("i,ijk->jk", w, sample)
    diff = ((sample - avg) / fit["std"])[:, :, [0, 1, 2, 5, 6]]
    w = normalize(w * np.exp(-0.025 * (diff**2).sum((1, 2))), rate)
    # Long kicks, misses, and turnovers are rare enough to need their
    # own calibration after matching the high-volume stats.
    kicks = aux[:, :, 3]
    for _ in range(4):
        step = (team[:, 74] + fit["bias"][0] - w @ kicks) / 0.48
        w = normalize(w * np.exp((kicks @ step).clip(-20, 20)), rate)

    def adjust(events: Array, goal: float, strength: float) -> None:
        counts = events.sum(1)
        mean = w @ counts
        slope = max(0.05, w @ (counts**2) - mean**2)
        change = np.clip((2 * goal - mean) / slope, -0.8, 0.55) * strength
        w[:] = normalize(w * np.exp(change * counts), rate)

    adjust(aux[:, :, 6], aux[:, :, 6].mean(), 0.8)
    xp = 0.75 * fit["xp"] + 0.25 * team[:, 88].sum() / max(1.0, team[:, 87].sum())
    adjust(fit["misses"], (w @ aux[:, :, 4]).mean() * xp, 0.8)
    adjust(sample[:, :, 0], team[:, 0].mean() + fit["bias"][1], 0.65)
    adjust(sample[:, :, 4], team[:, 20].mean() + fit["bias"][2], 0.45)
    adjust(aux[:, :, 5], aux[:, :, 5].mean(), 0.4)
    adjust(aux[:, :, 7], aux[:, :, 7].mean(), 0.5)
    rate = float(np.clip(rate * fit["ot_shift"], 0.01, 0.15))
    normalize(w, rate)

    # Match differences between the two teams while preserving tie mass.
    attempts = team[:, 0, None].clip(10)
    features = np.c_[
        team[:, [3, 1, 4, 20, 64]] / attempts,
        team[:, 24] / team[:, 23].clip(8),
        team[:, [25, 23]],
        attempts,
        qb[:, [24, 25, 23, 4, 3]],
        d[:, [120, 127]],
        team[:, [86, 84]],
    ]
    gaps = fit["gaps"]
    sd = gaps.std(0).clip(0.05)
    goal = (
        np.r_[features[0] - features[1], float(home)] / fit["norm"] @ fit["performance"]
    ) / sd
    values = gaps / sd
    beta = np.zeros_like(goal)
    base = w
    for _ in range(4):
        mean = w @ values
        cov = (values.T * w) @ values - np.outer(mean, mean)
        beta += np.linalg.solve(cov + np.eye(len(mean)) * 1.5, goal - mean - 1.5 * beta)
        w = normalize(base * np.exp((values @ beta).clip(-6, 6)), rate)
    totals = np.einsum("i,ijk->jk", w, sample)
    events = np.einsum("i,ijk->jk", w, aux)
    return (
        np.c_[
            totals[:, [0, 2, 3, 4, 10, 5, 6, 7]],
            events[:, 1],
            totals[:, 8],
            events[:, 3],
            w @ fit["misses"],
        ],
        w @ fit["scores"][:, :, 0],
        rate,
    )


def accuracy(team: Array, fit: Fit) -> bytes:
    distance = np.arange(120)
    d = (distance - 40.0) / 10.0
    band = np.where(distance < 40, 80, np.where(distance < 50, 77, 74))
    avg = np.where(distance < 40, 0.94, np.where(distance < 50, 0.82, 0.65))
    p = np.where(
        team[:, band + 1] > 0, team[:, band] / team[:, band + 1].clip(0.001), avg
    )
    design = np.c_[np.ones_like(d), d, d.clip(0), (d - 1).clip(0), (d - 1.5).clip(0)]
    coeff = fit["kick"]
    return expit(
        design @ coeff[:-1]
        + ((p - avg) * 10).clip(-3, 3) * coeff[-1]
        - 0.009 * (distance - 55).clip(0) ** 2
    ).tobytes()
