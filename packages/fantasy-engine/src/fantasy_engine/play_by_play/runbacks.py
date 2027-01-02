"""Pack the fitted kicks and runbacks in the order native/snaps/runback.hpp reads."""

import json
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

type Chances = NDArray[np.float64]

KINDS = (
    *(f"kickoff_{i}" for i in range(3)),
    *(f"punt_{i}" for i in range(3)),
    *(f"interception_{i}" for i in range(4)),
    "fumble",
    "sack_fumble",
)
REACHED = (0, 5, 10, 15, 20, 25, 30, 35, 40, 50, 60, 75, 110)
"""The ends of the stretches of yards that each have one chance of a stop per yard."""

CHANCES = (
    "kickoff_returned",
    "kickoff_lost",
    "punt_lost",
    "punt_blocked",
    "blocked_punt_scored",
    "blocked_punt_loss",
    "field_goal_blocked",
    "blocked_kick_scored",
    "extra_point_blocked",
    "blocked_try_returned",
    "failed_two_returned",
    "kept_fumble_scored",
)
PUNT = ("touchback", "returned", "dead", "caught")
SECONDS = ("kickoff", "punt", "dead_punt", "interception", "fumble")


def reach(stops: list[float]) -> Chances:
    """The chance a runback gets at least each number of yards, from zero to 110."""
    nowhere, *rates = stops
    hazard = np.repeat(rates, np.diff(REACHED))
    further = (1 - nowhere) * np.r_[1.0, (1 - hazard[:-1]).cumprod()]
    return np.asarray(np.r_[1.0, further])


def fitted(year: int) -> dict[str, Any]:
    """The latest fit no newer than the year's."""
    fits = json.loads(Path(__file__).with_name("fit-runbacks.json").read_text())
    found: dict[str, Any] = fits[str(max(y for y in map(int, fits) if y <= year))]
    return found


def packed(fit: dict[str, Any]) -> Chances:
    return np.concatenate(
        [
            *(reach(fit["stops"][kind]) for kind in KINDS),
            *(np.atleast_1d(fit[name]) for name in CHANCES),
            fit["kickoff_caught"],
            *(np.atleast_1d(punt[name]) for punt in fit["punts"] for name in PUNT),
            *(fit["seconds"][name] for name in SECONDS),
        ]
    )
