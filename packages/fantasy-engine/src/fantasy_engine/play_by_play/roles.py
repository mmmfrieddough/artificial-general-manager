"""Evidence for a change of role since a player's last carry or target."""

from collections.abc import Mapping

import numpy as np

from ..nfl_model import Opportunity, Snapshot
from ..projection_model import RB, TE, WR
from .parameters import Array, expit


def silence(
    downs: tuple[Opportunity, ...],
    positions: Mapping[int, int],
    pid: int,
    rush: float,
    targets: float,
    back_runs: float,
    team_targets: float,
    seconds: int,
) -> tuple[list[float], float, float] | None:
    """Gap features and the player's shares of RB carries and team targets."""
    if rush + targets < 2:
        return None
    carries = looks = runs = passes = 0
    gap_runs = gap_passes = later_runs = later_passes = 0
    drive = None
    for down in downs:
        if pid in down.missing:
            continue
        run = positions.get(down.runner) == RB
        target = bool(down.target)
        runs += run
        passes += target
        if pid in (down.runner, down.target):
            carries += down.runner == pid
            looks += down.target == pid
            drive = down.drive
            gap_runs = gap_passes = later_runs = later_passes = 0
        else:
            gap_runs += run
            gap_passes += target
            if drive != down.drive:
                later_runs += run
                later_passes += target
    if drive is None:
        return None
    # Use the prior sample sizes and unlisted player's projection from
    # roster.usage. A carry by a QB says little about a back's role.
    back = positions[pid] == RB
    carry = (12 * rush / (back_runs + 1) + carries) / (12 + runs) if back else 0.0
    look = (24 * targets / (team_targets + 1.2) + looks) / (24 + passes)
    features = [
        1.0,
        float(back),
        min(6.0, gap_runs * carry + gap_passes * look),
        min(5.0, later_runs * carry + later_passes * look),
        (rush + targets) / 10,
        seconds / 1800,
    ]
    return features, carry, look


def lost_roles(
    snapshot: Snapshot,
    side: int,
    ids: list[int],
    positions: Array,
    p: Array,
    beta: Array,
) -> Array:
    """Chance of no further role due to the gap since the player's last use."""
    stopped = np.zeros(len(p))
    downs = snapshot.opportunities[side]
    if not downs or snapshot.state is None:
        return stopped
    runs = p[positions == RB, 23].sum()
    targets = p[:, 58].sum()
    for i, pid in enumerate(ids):
        if positions[i] not in (RB, WR, TE) or pid in snapshot.injuries:
            continue
        seen = silence(
            downs,
            snapshot.positions,
            pid,
            p[i, 23],
            p[i, 58],
            runs,
            targets,
            snapshot.state.seconds,
        )
        if seen:
            x, _, _ = seen
            # The draw already allows a player to finish with no more work.
            # Apply only the excess over the same player with no gap.
            chance = float(expit(x @ beta))
            x[2:4] = [0, 0]
            baseline = float(expit(x @ beta))
            stopped[i] = (chance - baseline) / (1 - baseline)
    return stopped
