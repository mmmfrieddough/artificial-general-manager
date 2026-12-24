"""Summarize independent source blocks, keeping search and evaluation separate."""

import argparse
from pathlib import Path

import numpy as np
from reuse import BLOCK

TITLE = ("plain", "weeks4", "games4", "games16", "integrated", "integrated4")
WEEK = ("weekly", "weekly4", "weekly16")


def pool(values, k):
    return values.reshape((-1, k, *values.shape[1:])).mean(axis=1)


def rms(values):
    return np.sqrt(np.mean(values**2))


def sd(values):
    return rms(values.std(axis=0, ddof=1))


def report_noise(panel):
    # The first 12 menus correspond to the 12 different teams in the same league.
    for key in (*TITLE, *WEEK):
        v = panel[key][:, :96].reshape(-1, 12, 8) * 100
        base = v[:, :, 0]
        delta = v[:, :, 1:] - v[:, :, :1]
        print(
            key,
            "headline, gap SD",
            sd(base),
            sd(delta),
            "team 1 SD",
            base[:, 0].std(ddof=1),
        )
        print(
            "95% repeat budget for 0.5 pp for team 1",
            2 * BLOCK * (1.96 * base[:, 0].std(ddof=1) / 0.5) ** 2,
        )
        print("gap repeat budget 0.1pp", 2 * BLOCK * (1.96 * sd(delta) / 0.1) ** 2)
        if key == "games16":
            # The squared difference of two title indicators is 1 when they differ.
            nominal = panel["changes16"][:, :96].reshape(-1, 12, 8)[:, :, 1:]
            naive = (
                np.sqrt((nominal - (delta / 100) ** 2).mean() / (BLOCK * 16 - 1)) * 100
            )
            print(
                "naive paired SD",
                naive,
                "headline",
                np.sqrt((base * (100 - base)).mean() / (BLOCK * 16 - 1)),
            )
        for k in (1, 4, 16, 64):
            sample = pool(v, k)
            same = (sample[::2].argmax(axis=-1) == sample[1::2].argmax(axis=-1)).mean()
            print(
                k * BLOCK,
                "repeat agreement",
                same,
                "SD",
                sd(sample[:, :, 0]),
                sd(sample[:, :, 1:] - sample[:, :, :1]),
            )


def measure(selections, leader, audit):
    # Vary audit blocks with choices fixed, then vary searches with audit values fixed.
    frequencies = (selections[:, :, None] == np.arange(audit.shape[-1])).mean(axis=0)
    worth = (audit * frequencies).sum(axis=2)
    gap = (audit[:, np.arange(len(leader)), leader] - worth).mean(axis=1)
    mean = audit.mean(axis=0)
    loss = (
        mean[np.arange(len(leader)), leader] - mean[np.arange(len(leader)), selections]
    )
    return (
        (selections == leader).mean(),
        gap.mean(),
        gap.std(ddof=1) / np.sqrt(len(gap)),
        loss.mean(axis=1).std(ddof=1) / np.sqrt(len(selections)),
        (loss > 0.1).mean(),
    )


def elimination(blocks):
    kept = np.ones(blocks.shape[::2] + (blocks.shape[-1],), bool)
    for k in (4, 8):
        stage = blocks[:, :k]
        mean = stage.mean(axis=1)
        lead = np.where(kept, mean, -np.inf).argmax(axis=-1)
        gaps = np.take_along_axis(stage, lead[:, None, :, None], axis=3) - stage
        kept &= gaps.mean(axis=1) <= 2 * gaps.std(axis=1, ddof=1) / np.sqrt(k)
    return kept


def decisions(panel, cols, width):
    def get(name):
        return panel[name][:, cols].reshape(len(panel[name]), -1, width) * 100

    reference = get("integrated4")
    select = reference[256:384].mean(axis=0)
    audit = reference[384:]
    leader = select.argmax(axis=1)
    print(
        "menu",
        width,
        "leaders",
        leader,
        "held-out improvement vs first (pp)",
        (audit.mean(axis=0)[np.arange(len(leader)), leader] - audit.mean(axis=0)[:, 0]),
    )
    print(
        "agreement, shortfall in pp, audit SE, search SE, fraction losing >0.1pp on audit"
    )
    print("first", *measure(np.zeros((2, len(leader)), dtype=int), leader, audit))
    for key in TITLE:
        search = get(key)[:256]
        for k in (1, 4, 16, 64):
            sample = pool(search, k)
            choice = sample.argmax(axis=2)
            print(key, k * BLOCK, *measure(choice, leader, audit))
            if k in (4, 16):
                blocks = search.reshape(len(sample), k, *sample.shape[1:])
                gap = (
                    np.take_along_axis(blocks, choice[:, None, :, None], axis=-1)[
                        :, :, :, 0
                    ]
                    - blocks[:, :, :, 0]
                )
                clear = gap.mean(axis=1) > 2 * gap.std(axis=1, ddof=1) / np.sqrt(k)
                print(
                    "clear",
                    key,
                    k * BLOCK,
                    clear.mean(),
                    *measure(np.where(clear, choice, 0), leader, audit),
                )
        if width == 8:
            pairs = search.reshape(-1, 16, 12, width)
            keep = elimination(pairs)
            picked = np.where(keep, pairs.mean(axis=1), -np.inf).argmax(axis=2)
            print(
                "sequential",
                keep.mean() * width,
                "leader out",
                1 - keep[:, np.arange(12), leader].mean(),
                *measure(picked, leader, audit),
            )
            top = np.argsort(-pairs[:, :4].mean(axis=1), axis=2, kind="stable")[
                :, :, :2
            ]
            mask = (top[:, :, :, None] == np.arange(width)).any(axis=2)
            for label, values in (("fresh", pairs[:, 4:]), ("retained", pairs)):
                picked = np.where(mask, values.mean(axis=1), -np.inf).argmax(axis=2)
                print(
                    label,
                    "leader out",
                    1 - mask[:, np.arange(12), leader].mean(),
                    *measure(picked, leader, audit),
                )


def summary(directory):
    parts = []
    for i in range(32):
        with np.load(directory / f"result-{i}.npz") as rows:
            parts.append(dict(rows))
    panel = {key: np.vstack([p[key] for p in parts]) for key in parts[0]}
    report_noise(panel)
    for width, cols in [
        (2, np.array([8 * t + i for t in range(12) for i in (0, 1)])),
        (7, np.array([8 * t + i for t in range(12) for i in range(1, 8)])),
        (8, slice(0, 96)),
        (32, slice(96, 128)),
    ]:
        decisions(panel, cols, width)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draws", type=Path)
    summary(parser.parse_args().draws)
