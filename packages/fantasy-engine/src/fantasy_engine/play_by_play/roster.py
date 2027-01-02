"""Estimate player shares from projections and usage so far."""

from collections import Counter
from collections.abc import Mapping

import numpy as np

from ..nfl_model import Opportunity, ShortRuns, Snapshot, defense, reconcile
from ..projection_model import QB, RB, TE, WR, K, kicker_line
from .injuries import SNAPS, lost_work, risks
from .parameters import Array, Fit, expit
from .passer import active_passer, relief_shift
from .roles import lost_roles, role_chances
from .simulation import BLOCK

AVERAGE_KICKER = kicker_line(2.1, 0.97, 2.3)
"""What ESPN projected for a club's kicker on average in weeks 4 to 17 of 2026."""


def shares(base: Array, volume: Array, fraction: Array, shift: Array) -> Array:
    base[:, base.sum(0) == 0] = volume[:, None]
    prob = base / base.sum(0) * (1 - fraction)
    prob[-1] = fraction
    z = np.maximum(prob, 1e-9) * np.exp(shift.clip(-60, 60))
    return np.asarray(z / z.sum(0))


def rushing(p: Array, pos: Array, fit: Fit) -> Array:
    a, b, c = p[:, [23, 24, 25]].T
    group = (pos[:, None] == [QB, RB, WR, TE]).astype(float)
    x = np.c_[
        group,
        np.arange(len(a)) == 0,
        a / 10,
        (a / 10) ** 2,
        group * (a / 10)[:, None],
        np.clip(b / a.clip(0.001), 0, 8) / 4,
        c / 0.5,
        p[:, 58] / 4,
        pos == 0,
    ]
    return shares(np.maximum(np.c_[a - c, c], 0), a, fit["run_base"], x @ fit["run"])


def receiving(p: Array, pos: Array, fit: Fit) -> Array:
    target, catch, yards, td = p[:, [58, 53, 42, 43]].T
    group = (pos[:, None] == [RB, WR, TE]).astype(float)
    ypc = (yards / catch.clip(0.01)).clip(4, 23)
    level = target / 5
    x = np.c_[
        group,
        level,
        level**2,
        (ypc - 11) / 4,
        (catch / target.clip(0.01) - 0.65) * 5,
        td / 0.3,
        level[:, None] * group,
        pos == 0,
    ]
    x[-1, :-1] = 0
    return shares(
        np.maximum(np.c_[target - catch, catch - td, td], 0),
        target,
        fit["rec_base"],
        x @ fit["rec"],
    )


def short_yardage(p: Array, pos: Array, fit: Fit) -> Array:
    # The prior for a roster with no recorded one-yard history.
    a, b, d = p[:, [23, 24, 25]].T
    group = np.eye(5)[np.where(pos <= 4, pos, 0)]
    rate = np.log(0.4 / 3.6)
    x = np.c_[
        np.ones(len(pos)),
        group,
        np.log1p(a),
        np.clip(b / a.clip(0.2), 0, 9) / 4,
        d / a.clip(0.2),
        d,
        np.full((len(pos), 2), rate),
        np.zeros(len(pos)),
        group * rate,
        group * np.log1p(a[:, None]),
        np.zeros(len(pos)),
    ]
    result = np.empty((2, 2, len(pos)))
    for td in (0, 1):
        chance = expit(x @ fit[f"yard{td}"]).clip(0.002, 0.98)
        base = fit[f"base{td}"]
        result[td] = [(1 - chance) / (1 - base), chance / base]
    return result


def keeper_multiplier(starter: int, runs: ShortRuns) -> float:
    """Change in the starter's odds against the other ordinary runners."""
    # The club's tendency carries over less reliably to a new starter.
    # Eight prior tries at one keeper in five temper small samples.
    kept = chances = 0.0
    for passer, ran in runs:
        weight = 1.0 if passer == starter else 0.5
        chances += weight
        kept += weight * ran
    return float(np.exp(4 * (kept - 0.2 * chances) / (8 + chances)))


def specialist_odds(
    carries: float, touchdowns: float, distances: tuple[int, ...]
) -> Array:
    """Odds against ordinary runners, indexed like the short-yardage fit."""
    # Half a carry per group gives an even split that a few runs can overturn.
    short = carries * (distances.count(1) + 0.5) / (len(distances) + 1)
    # One in five runs with a yard to go starts at the 1. Scale those 1:4
    # odds by projected TDs per carry relative to the 8% specialist average.
    # The signal is weak, so shrink the probability halfway back to 20%.
    touchdowns = max(0.0, touchdowns)
    goal = 0.1 + 0.5 * touchdowns / (touchdowns + 4 * 0.08 * carries)
    # Divide by the team's typical designed runs per game in each situation.
    # Treat the result as a Poisson mean per opportunity, so expm1 gives
    # the odds of at least one carry against none.
    rates = [short * goal / 0.5, short * (1 - goal) / 2, (carries - short) / 21]
    line, other, longer = np.expm1(rates)
    # Individual runners have too few carries to estimate down effects alone.
    return np.concatenate(
        (
            [longer],
            other * np.array([0.125, 0.125, 1, 2]),
            line * np.array([0.5, 1.25, 1.25, 2]),
        )
    )


def missed_work(ids: list[int], counts: Array, downs: tuple[Opportunity, ...]) -> Array:
    """Count only recorded opportunities during an absence. A stat line can lag
    the latest plays, so earlier plays claim its counts first."""
    missed = np.zeros_like(counts)
    if not any(d.missing for d in downs):
        return missed
    rows = {pid: i for i, pid in enumerate(ids)}
    remaining = counts.copy()
    for down in downs:
        for stat, actor in enumerate((down.target, down.runner, down.passer)):
            row = rows.get(actor)
            if row is None or remaining[row, stat] <= 0:
                continue
            remaining[row, stat] -= 1
            for pid in down.missing:
                if pid in rows:
                    missed[rows[pid], stat] += 1
    return missed


def usage(p: Array, pos: Array, counts: Array, missed: Array, fit: Fit) -> Array:
    pr = p[:, [58, 23, 0]].copy()
    pr[-1] = [1.2, 1.0, 0.5]
    prior = pr / pr.sum(0).clip(0.1)
    expected = prior * np.maximum(0, counts.sum(0) - missed)
    smooth = np.array([24, 12, 10]) * prior + 0.25
    z = np.log((counts + smooth) / (expected + smooth))
    factors = np.ones((2, len(p)))
    for kind in (0, 1):
        x = np.c_[
            z[:, kind],
            z[:, 1 - kind],
            (counts[:, kind] == 0) * np.minimum(expected[:, kind], 4),
            (counts.sum(1) == 0) * np.minimum(expected.sum(1), 4),
            z[:, kind] * (pos == RB),
            z[:, kind] * (pos == QB),
        ]
        factors[kind] = np.exp((x @ fit["usage"][kind, [0, 1, 2, 3, 6, 7]]).clip(-3, 2))
    factors[:, -1] = 1
    return factors


def cover(active: Array, role: Array, pos: Array, work: Array, ground: bool) -> Array:
    """Weights for who takes each play of an absent player with the given position.
    The last column represents unlisted players."""
    backs = role == RB
    if not ground:
        # In ESPN's revisions, WRs and TEs projected for fewer than four
        # targets gained about four times as many targets apiece as the rest.
        work = np.where(pos == RB, work, np.where(work < 4, 1.0, 0.25))
    shares = (active & (pos == role[:, None])) * work
    # Newly projected backs accounted for a third of the additional carries
    # and half of the additional targets in ESPN's revisions.
    shares[backs, -1] = shares[backs].sum(1) * (0.5 if ground else 1)
    if not ground:
        shares[~backs, -1] = 1
    shares[~shares.any(1), -1] = 1
    return np.asarray(shares)


def on_field(share: Array, lost: Array, pos: Array, work: Array, ground: bool) -> Array:
    """Each player's share of the work while he is unhurt, over his fitted share.

    The fitted shares already include the work players lose to injuries and what that
    leaves their teammates. Simulating the injuries would otherwise count both twice.
    """
    # Each row spreads one player's work over the others.
    taken = cover(~np.eye(len(pos), dtype=bool), pos, pos, work, ground)
    taken = taken / taken.sum(1, keepdims=True)
    gained = (share * lost) @ taken
    return np.asarray(((share - gained) / (1 - lost) / share).clip(0.5))


def return_chances(
    line: Array, quarterback: bool, unannounced: bool, missed: int, fit: Fit
) -> Array:
    """Chance of missing zero, one, or five snaps from injury, or the rest of the game.

    A player can return without getting the ball. Spread his projected work over
    64 offensive snaps to estimate how likely that silence is for each delay.
    """
    prior = fit["returns"][0 if quarterback else 2 if unannounced else 1]
    work = line[23] + (line[0] + line[64] if quarterback else line[58])
    quiet = 1 - min(0.95, work / SNAPS)
    weights = prior * quiet ** np.maximum(0, missed - np.array([0, 1, 5, missed]))
    return np.asarray(weights / weights.sum())


class Roster:
    def __init__(self, snapshot: Snapshot, side: int, fit: Fit):
        lines = reconcile(
            {pid: Counter(dict(line)) for pid, line in snapshot.sides[side].items()}
        )
        dst = defense(lines)
        if dst is None:
            raise ValueError("Each side needs a defense")
        self.dst = dst
        ids = sorted(
            (pid for pid in lines if pid > 0),
            key=lambda pid: (-lines[pid][0], -lines[pid][23], pid),
        )
        # Row zero is the projected starter at QB. Index -1 always resolves
        # to the unlisted player, represented by the placeholder ID zero.
        self.ids = np.array([*ids, 0], dtype=int)
        self.pos = np.array([snapshot.positions.get(pid, 0) for pid in self.ids])
        p = self.projections = np.zeros((len(self.ids), 218))
        for i, pid in enumerate(ids):
            for stat, value in lines[pid].items():
                if 0 <= stat < 218:
                    p[i, stat] = value
        self.defense = np.array([lines[dst][k] for k in range(218)], float)
        self.team = p.sum(0)
        if (
            not np.isfinite(p).all()
            or not np.isfinite(self.defense).all()
            or (p[:, [0, 23, 58]] < 0).any()
            or (self.team[[0, 23, 58]] <= 0).any()
        ):
            raise ValueError(
                "Need finite projections and positive pass, rush, and target totals"
            )
        self.qbs = np.flatnonzero((self.pos == QB) | (p[:, 0] > 0))
        self.kickers = np.flatnonzero((self.pos == K) | (p[:, 84] > 0))
        self.kickers = self.kickers[np.argsort(-p[self.kickers, 84], kind="stable")]
        if self.team[84] <= 0:
            # Whoever kicks is not known, so the unlisted player does.
            self.kickers = self.kickers[:0]
            for stat, value in AVERAGE_KICKER.items():
                self.team[stat] = value
        self.runners = np.r_[
            np.flatnonzero((p[:, 23] > 0) | (np.arange(len(p)) == 0)), -1
        ]
        self.keeper = keeper_multiplier(ids[0], snapshot.short_runs[side])
        self.specialists = {
            slot: specialist_odds(
                p[row, 23], p[row, 25], snapshot.prior_carries.get(ids[row], ())
            )
            for slot, row in enumerate(self.runners)
            if row > 0 and self.pos[row] in (QB, TE) and p[row, 0] == 0
        }
        self.receivers = np.r_[np.flatnonzero(p[:, 58] > 0), -1]
        self.rush = rushing(p[self.runners], self.pos[self.runners], fit)
        self.catch = receiving(p[self.receivers], self.pos[self.receivers], fit)
        self.short = short_yardage(p[self.runners], self.pos[self.runners], fit)
        recorded = snapshot.recorded[side]
        counts = np.array(
            [
                [recorded.get(int(pid), {}).get(k, 0) for k in [58, 23, 0]]
                for pid in self.ids
            ]
        )
        missed_counts = missed_work(ids, counts, snapshot.opportunities[side])
        self.change = usage(p, self.pos, counts, missed_counts, fit)
        self.stopped = lost_roles(snapshot, side, ids, self.pos, p, fit["silence"])
        self.returns = {
            i: (
                missed,
                return_chances(
                    p[i], self.pos[i] == QB, pid in snapshot.unannounced, missed, fit
                ),
            )
            for i, pid in enumerate(ids)
            if (missed := snapshot.injuries.get(pid)) is not None
        }
        seconds = snapshot.state.seconds if snapshot.state else 3600
        # Each player's usual share of his club's carries and targets so far, less
        # those while he was out hurt.
        had = np.maximum(0, counts.sum(0) - missed_counts)[:, :2]
        usual = p[:, [58, 23]] / self.team[[58, 23]] * had
        self.limited = {
            i: role_chances(counts[i, :2].sum(), usual[i].sum(), seconds, fit)
            for i, pid in enumerate(ids)
            if i and pid in snapshot.questionable and self.pos[i] in (RB, WR, TE)
        }
        passer = active_passer(snapshot, side, ids[0])
        # An injury makes the next passer uncertain even after a backup plays.
        prior = (
            snapshot.prior_passers.get(passer, {})
            if passer not in snapshot.injuries
            else {}
        )
        self.shift = relief_shift(p[0], prior, fit)
        self.replaced = (
            ids[0] in snapshot.injuries and snapshot.injuries[ids[0]] is None
        )
        if passer in ids:
            active = ids.index(passer)
            self.qbs = np.r_[
                0, active, self.qbs[(self.qbs != 0) & (self.qbs != active)]
            ]
            self.replaced = 0 not in self.returns
        self.resting_qb = bool(
            self.replaced
            and ids[0] not in snapshot.injuries
            and snapshot.state
            and abs(snapshot.state.margin) >= 17
        )
        self.starters = np.zeros(len(p), int)
        for group, n, stat, role in [(RB, 1, 23, 1), (WR, 2, 58, 2), (TE, 1, 58, 2)]:
            eligible = np.flatnonzero((self.pos == group) & (p[:, stat] > 0))
            self.starters[eligible[np.argsort(-p[eligible, stat])[:n]]] = role
        self.starters[0] = 3
        # Fitted full-game shares already include late substitutions.
        # Restore the starter's share while he is still playing.
        lost = np.r_[0.0, fit["exposure"], 0.0][self.starters[self.receivers]]
        multiplier = 1 / (1 - lost)
        mix = self.catch @ np.array([0.34, 0.61, 0.05])
        reserves = lost == 0
        multiplier[reserves] = max(
            0.5, 1 - ((multiplier - 1) @ mix) / mix[reserves].sum()
        )
        self.change[0, self.receivers] *= multiplier
        work = p[:, 23] + p[:, 58]
        # How often the starting passer leaves is fitted with the rest of the offense.
        exposed = (work > 0) & (np.arange(len(p)) > 0)
        self.risk = risks(self.pos, fit) * exposed[:, None]
        lost = lost_work(self.risk, work, seconds, fit)
        for kind, players, share in (
            (0, self.receivers, mix),
            (1, self.runners, self.rush[:, 0]),
        ):
            self.change[kind, players] *= on_field(
                share,
                lost[players],
                self.pos[players],
                p[players, 23 if kind else 58],
                bool(kind),
            )

    def available(self, absent: Mapping[int, Array]) -> Array:
        out = np.ones((BLOCK, len(self.ids)), bool)
        for i, pid in enumerate(self.ids[:-1]):
            if pid in absent:
                out[:, i] = ~absent[pid]
        return out
