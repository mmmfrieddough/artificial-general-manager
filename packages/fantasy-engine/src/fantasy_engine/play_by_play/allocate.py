"""Turn the same play into offensive, receiving, kicking, and defensive credits."""

from collections.abc import Callable, Mapping

import numpy as np

from ..projection_model import QB, RB, TE, WR
from .injuries import injure
from .parameters import Array, Fit
from .rest import rest
from .roster import Roster, cover
from .simulation import (
    AGAINST,
    BLOCK,
    CATCH,
    CLOCK,
    DISTANCE,
    DOWN,
    DRIVE,
    FG,
    FUMBLE,
    GAIN,
    HALF,
    KICKED,
    KICKOFF,
    KIND,
    KNEEL,
    LEAD,
    LOST,
    MADE,
    NEED,
    PASSER,
    PICK,
    PUNT,
    RESTING,
    RUSH,
    SACK,
    SCRAMBLE,
    SPECIAL,
    SPIKE,
    SPOT,
    TD,
    TEAM,
    TRY,
    Plays,
)

type Columns = dict[int, dict[int, Array]]


def choose(
    weight: Array,
    active: Array,
    pos: Array,
    work: Array,
    ground: bool,
    draws: Array,
) -> Array:
    """Keep active players' draws. The last column represents unlisted players."""
    cumulative = weight.cumsum(1)
    u = draws * cumulative[:, -1]
    chosen = (u[:, None] >= cumulative).sum(1).clip(max=len(pos) - 1)
    rows = np.flatnonzero(~active[np.arange(len(weight)), chosen])
    if not len(rows):
        return chosen

    # Within the selected interval the draw is uniform. Reuse it so that
    # substitutions in one game never move the random stream for another.
    pick = rows, chosen[rows]
    fraction = np.minimum(1, (cumulative[pick] - u[rows]) / weight[pick])
    ends = cover(active[rows], pos[chosen[rows]], pos, work, ground).cumsum(1)
    chosen[rows] = (ends < (fraction * ends[:, -1])[:, None]).sum(1)
    return chosen


def depth_chart(available: Array, order: Array) -> Array:
    # Unlisted players take credits when no projected participant is left.
    viable = np.c_[available[:, order], np.ones(len(available), bool)]
    return np.asarray(np.r_[order, -1][viable.argmax(1)])


def drawn(weight: Array, active: Array, rng: np.random.Generator) -> Array:
    """A player for each row, by weight. Only the rows of an absent one are drawn
    again, so sitting him moves nobody else's."""
    first, second = rng.random((2, len(active)))
    who = np.searchsorted(weight.cumsum(), first * weight.sum(), side="right")
    gone = ~active[np.arange(len(who)), who] & (who < len(weight) - 1)
    ends = (weight * np.c_[active[gone, :-1], np.ones(gone.sum())]).cumsum(1)
    who[gone] = (second[gone, None] * ends[:, -1:] >= ends).sum(1)
    return np.asarray(who)


def returner(
    roster: Roster, stat: int, active: Array, rng: np.random.Generator
) -> Array:
    """Who has the ball on a kick that mattered, by his projected touchdowns on that
    kind of return. What ESPN projects for the defense beyond its listed returners
    is the unlisted player's."""
    weight = roster.projections[:, stat].clip(0)
    weight[-1] = max(1e-4, roster.defense[stat] - weight.sum())
    return drawn(weight, active, rng)


RESCUERS = {RB: 3, WR: 5, TE: 4, 0: 5}
"""Touchdowns on a teammate's fumble by the scorer's position, 2018 to 2025. Zero is
everyone fantasy does not list, mostly linemen."""


def rescuer(
    roster: Roster, active: Array, fumbler: Array, rng: np.random.Generator
) -> Array:
    """Who scores on a teammate's fumble, by work within his position."""
    work = roster.projections[:, 23] + roster.projections[:, 58]
    weight = np.zeros(len(work))
    for pos, scored in RESCUERS.items():
        if (group := (roster.pos == pos) * work).any():
            weight += scored * group / group.sum()
    weight[-1] = RESCUERS[0]
    others = active.copy()
    others[np.arange(len(others)), fumbler] = False
    return drawn(weight, others, rng)


def touches(
    roster: Roster,
    fit: Fit,
    rng: np.random.Generator,
    game: Array,
    z: Array,
    active: Array,
    qb: Array,
    benched: Array,
    volume: Array | None,
) -> Callable[[Array, Array], Array]:
    """Weigh who gets each play. The function returned picks him for the plays at some
    rows, given who is on the field for each, from the same draws each time. So only an
    absent player's plays move."""
    # Touch shares vary together across a player's opportunities in one game.
    ground = volume is not None
    players = roster.runners if ground else roster.receivers
    p = roster.projections[players]
    pos = roster.pos[players]
    gain = z[:, GAIN].astype(float)
    td = z[:, TD]
    if volume is not None:
        shares = roster.rush.copy()
        shares[0, 0] = max(0.003, shares[0, 0] - 0.03)
        shares[:, 0] /= shares[:, 0].sum()
        shape = np.maximum(
            0.03,
            shares[:, 0]
            * np.where(pos == 2, np.where(roster.starters[players] == 1, 20, 14), 60),
        )
        mult = rng.gamma(shape, 1 / shape, (BLOCK, len(players)))
        mult[:, [0, -1]] = 1
        # Unusually pass-heavy, run-heavy, and kneel-heavy games change
        # how much of the rushing volume goes to the QB and lead back.
        change = volume @ fit["corr"]
        lead = np.flatnonzero(roster.starters[players] == 1)
        if len(lead):
            change[:, 0] += change[:, 1] * shares[lead[0], 0]
            mult[:, lead[0]] *= np.exp(change[:, 1])
        mult[:, 0] *= np.exp(change[:, 0])
        category = td
        efficiency = (p[:, 24] / p[:, 23].clip(0.01)).clip(1, 8)
        efficiency[-1] = 4
        length = 0.022 * (gain.clip(-6, 32) - 4)
    else:
        shares = roster.catch
        shape = np.maximum(0.02, 60 * shares[:, 1])
        targets = p[:, 58]
        amount = np.clip((8 - targets) / 5, 0, 1) * targets.clip(0, 1)
        prob = np.clip((5.5 - targets) * 0.012, 0, 0.04) * (targets - 1).clip(0, 1)
        variation = rng.gamma(shape, 1 / shape, (BLOCK, len(players)))
        mult = (
            (1 + (variation - 1) * amount)
            * (rng.random(variation.shape) >= prob)
            / (1 - prob)
        )
        category = (z[:, KIND] == CATCH).astype(int) + td
        efficiency = (
            0.65 * p[:, 42] / p[:, 53].clip(0.01)
            + 0.35 * fit["lengths"][pos.clip(0, 9)]
        ).clip(4, 23)
        efficiency[-1] = 10
        length = 0.012 * (gain.clip(-5, 50) - 10) * (category > 0)
    prob_matrix = shares.T[category]
    weight = prob_matrix * mult[game] * roster.change[int(ground), players]
    weight *= np.exp(
        length[:, None] * (efficiency - (prob_matrix @ efficiency)[:, None])
    )
    if ground:
        short = z[:, NEED] == 1
        weight *= roster.short[td, short.astype(int)]
        role = np.where(pos <= 4, pos, 0)
        row = np.where(short, z[:, DOWN] + 4 * (z[:, SPOT] == 1), 0)
        weight[short] *= fit["short"][row[short, None], role]
        # Recover the designed share the short-yardage fits assume. Their
        # calibration mixed in 7% scrambles with sixfold QB odds.
        share = shares[0, 0]
        low, high = 0.0, 1.0
        for _ in range(18):
            mid = (low + high) / 2
            if 0.93 * mid + 0.07 * 6 * mid / (1 + 5 * mid) < share:
                low = mid
            else:
                high = mid
        weight[:, 0] *= low / (1 - low) * (1 - share) / share
    eligible = active[:, players]
    # Resting starters and changes at quarterback already have their own
    # substitution model. Only absences leave a role to fill.
    skill = (pos == RB) | (pos == WR) | (pos == TE)
    available_role = eligible | (skill & ~benched[:, roster.starters[players]])
    weight *= available_role
    stopped = roster.stopped[players]
    # Cumulative usage already discounts a gap. Offset the extra chance of
    # losing the role, keeping each position's total fixed to preserve QB runs.
    for role in np.unique(pos[stopped > 0]):
        group = pos == role
        original = weight[:, group]
        boosted = original / (1 - stopped[group]).clip(0.5)
        weight[:, group] = (
            boosted * (original.sum(1) / boosted.sum(1).clip(1e-30))[:, None]
        )
    if ground:
        designed = z[:, KIND] == RUSH
        backup = z[:, PASSER] != 0
        relief = backup & designed
        starter_run = designed & (qb == 0)
        if roster.keeper != 1:
            # Rows 3 and 4 cover third and fourth down, 5 to 8 all downs
            # at the 1. Adjust first so specialists keep their shares.
            weight[starter_run & (row >= 3), 0] *= roster.keeper
        # With two or three yards to go, rushing shares overpredict keepers
        # on early downs, especially away from the goal, and underpredict
        # them on third and fourth down.
        few = starter_run & ((z[:, NEED] == 2) | (z[:, NEED] == 3))
        goal = z[few, SPOT] == z[few, NEED]
        weight[few, 0] *= np.where(z[few, DOWN] >= 3, 1.25, np.where(goal, 0.6, 0.25))
        # Counting scrambles separately leaves fewer early-down keepers,
        # especially for pocket passers.
        early = starter_run & (z[:, NEED] >= 4) & (z[:, DOWN] <= 2)
        weight[early, 0] *= 0.14 * (p[0, 23] / 3) ** 1.15
        # Sneaks tend to gain one or two yards. The goal-line fit
        # already accounts for one-yard touchdowns.
        sneak = starter_run & short & (td == 0)
        yards = gain[sneak]
        weight[sneak, 0] *= np.select(
            [yards < 0, (yards == 1) | (yards == 2), yards >= 5],
            [0.2, 2.0, 0.35],
            default=1.0,
        )
        # Only the reserve actually starting in place of an absent QB
        # keeps his ordinary rushing projection.
        packages = {}
        for slot in roster.specialists:
            packages[slot] = designed & ((qb != players[slot]) | backup)
            weight[packages[slot], slot] = 0
        # Even a pocket passer can get a carry for a botched exchange.
        # A fumble the offense recovers at the line is a strong clue.
        exchange = starter_run & (gain == 0) & (z[:, FUMBLE] == 1)
        odds = np.where(z[exchange, LOST] == 1, 1.75, 5.0)
        weight[exchange, 0] = odds * weight[exchange, 1:].sum(1)
        if packages:
            # All specialists need the same denominator, independent of order.
            ordinary = weight.sum(1)
            for slot, odds in roster.specialists.items():
                regular = packages[slot]
                weight[regular, slot] = (
                    ordinary[regular]
                    * odds[row[regular]]
                    * available_role[regular, slot]
                    * roster.change[1, players[slot]]
                )
        # Slot zero represents the active QB on designed runs in relief.
        # His own projected carries would give him a second share.
        weight[np.ix_(relief, pos == QB)] = 0
        rate = float(fit["designed"])
        weight[relief, 0] = weight[relief].sum(1) * rate / (1 - rate)
    work = p[:, 23 if ground else 58]
    draws = rng.random(len(z))

    def pick(rows: Array, active: Array) -> Array:
        eligible = active[:, players]
        if ground:
            eligible[relief[rows], 0] = True
        who = players[choose(weight[rows], eligible, pos, work, ground, draws[rows])]
        if ground:
            kind = z[rows, KIND]
            kept = (kind == SCRAMBLE) | (kind == KNEEL)
            fixed = kept | (backup[rows] & (who == 0))
            who[fixed] = qb[rows[fixed]]
        return np.asarray(who)

    return pick


def allocate(
    plays: Plays,
    side: int,
    roster: Roster,
    fit: Fit,
    seconds: int,
    pregame: bool,
    absent: Mapping[int, Array],
    rng: np.random.Generator,
) -> tuple[Columns, Array, Array]:
    slots, snaps = plays
    mine = snaps[:, TEAM] == side
    kicked = np.isin(snaps[:, KIND], [PUNT, KICKOFF])
    # Nobody on offense takes part in a kickoff.
    own = mine & (snaps[:, KIND] != KICKOFF)
    z = snaps[own]
    game = slots[own]
    columns: Columns = {roster.dst: {}}
    k = z[:, KIND]
    passing = ((k >= CATCH) & (k <= SACK)) | (k == SPIKE)
    drives = np.zeros(BLOCK, np.int32)
    left = np.zeros((BLOCK, len(roster.ids)), bool)
    role_rng, injury_rng, return_rng = rng.spawn(3)
    listed = available = roster.available(absent)
    # Who is hurt on each of his own side's plays, for kicks between them.
    out = np.zeros((len(z), len(roster.ids)), bool)

    # Accumulate by run and actor before expanding to ESPN player IDs.
    def tally(rows: Array, actor: Array, values: dict[int, Array]) -> None:
        if not len(rows):
            return
        index = rows + BLOCK * (actor % len(roster.ids))
        for stat, counts in values.items():
            sums = (
                np.bincount(index, weights=counts, minlength=BLOCK * len(roster.ids))
                .astype(np.int32)
                .reshape(-1, BLOCK)
            )
            for row in np.flatnonzero(sums.any(1)):
                line = columns.setdefault(int(roster.ids[row]), {})
                if stat in line:
                    line[stat] += sums[row]
                else:
                    line[stat] = sums[row]

    if len(z):
        start = np.r_[True, (game[1:] != game[:-1]) | (z[1:, DRIVE] != z[:-1, DRIVE])]
        # A live down belongs to a drive already in progress. A defensive
        # touchdown can put the other team on the field for just the try.
        new = start & ((z[:, DRIVE] > 1) | pregame) & (k != TRY)
        np.add.at(drives, game[new], 1)
        drive = start.cumsum() - 1
        no_pass = np.bincount(drive, weights=passing) == 0
        clock = np.where(z[start, HALF] == 1, z[start, CLOCK], -1)
        benched = rest(
            fit,
            rng,
            game[start],
            clock,
            z[start, LEAD],
            no_pass,
            (z[start, PASSER] == RESTING) | roster.resting_qb,
        )[drive]
        if roster.stopped.any():
            # One draw for the rest of the game, independent of the streams
            # for return delays and the assignment of individual touches.
            draws = role_rng.random(available.shape)
            available = listed & (draws >= roster.stopped)
        active = available[game] & ~benched[:, roster.starters]
        relief = z[:, PASSER] != 0
        if roster.replaced or 0 in roster.returns:
            active[relief, 0] = False
        elif relief.any():
            # The quarterback who started this draw may himself have
            # been filling in for an absent player before kickoff.
            starters = depth_chart(available, roster.qbs)[game]
            gone = relief & (starters >= 0)
            active[gone, starters[gone]] = False
        down = (k <= SCRAMBLE) | (k == KNEEL) | (k == SPIKE)
        if roster.returns:
            # Count ordinary downs before each snap, restarting at each draw.
            before = down.cumsum() - down
            first = np.flatnonzero(np.r_[True, game[1:] != game[:-1]])
            elapsed = before - np.repeat(
                before[first], np.diff(np.r_[first, len(game)])
            )
            for i, (missed, chances) in roster.returns.items():
                if i == 0:
                    continue
                wait = rng.choice([0, 1, 5, np.inf], BLOCK, p=chances)
                out[:, i] = elapsed + missed < wait[game]
                active[:, i] &= ~out[:, i]
        qb = depth_chart(active, roster.qbs)

        def credit(mask: Array, actor: Array, values: dict[int, Array]) -> None:
            tally(game[mask], actor, values)

        drop = z[passing]
        sack = drop[:, KIND] == SACK
        complete = drop[:, KIND] == CATCH
        credit(
            passing,
            qb[passing],
            {
                0: ~sack,
                1: complete,
                3: complete * drop[:, GAIN],
                4: drop[:, TD],
                20: drop[:, KIND] == PICK,
                64: sack,
                68: sack * drop[:, FUMBLE],
                72: sack * drop[:, LOST],
            },
        )
        two_pass = (k == TRY) & (z[:, SPECIAL] == 2)
        credit(two_pass, qb[two_pass], {19: two_pass[two_pass], 62: two_pass[two_pass]})

        def counts_of(mask: Array) -> Array:
            return np.bincount(game[mask], minlength=BLOCK)

        remaining = seconds / 3600
        attempts = counts_of(passing & ~(k == SACK))
        primary = counts_of(passing & (k != SACK) & (qb == 0))
        rush = (k == RUSH) | (k == SCRAMBLE) | (k == KNEEL)
        carries = counts_of(rush)
        volume = np.column_stack(
            [
                (attempts - roster.team[0] * remaining) / 10,
                (carries - roster.team[23] * remaining) / 8,
                np.where(attempts == 0, 0.0, 1 - primary / attempts.clip(1)) - 0.04,
                counts_of(k == KNEEL) - 0.8 * remaining,
            ]
        )
        picks = []
        for ground in (True, False):
            mask = (
                rush if ground else ((k >= CATCH) & (k <= PICK) & (z[:, SPECIAL] != -1))
            )
            conversion = (k == TRY) & (z[:, SPECIAL] == (3 if ground else 2))
            use = mask | conversion
            pick = touches(
                roster,
                fit,
                rng,
                game[use],
                z[use],
                active[use],
                qb[use],
                benched[use],
                volume if ground else None,
            )
            picks.append((ground, conversion, use, pick))

        def carrier(at: Array, active: Array) -> Array:
            who = np.full(len(at), -1)
            for _, _, use, pick in picks:
                mine = use[at]
                rows = use.cumsum()[at[mine]] - 1
                who[mine] = pick(rows, active[at[mine]])
            return who

        # A snap with exactly 900 seconds left in a half opens its second quarter.
        # Overtime counts as the fourth.
        quarter = np.minimum(2 * z[:, HALF] + (z[:, CLOCK] <= 900), 3)
        actor, left, unhurt = injure(
            roster.risk, fit, injury_rng, game, quarter, down, active, carrier
        )
        out |= active & ~unhurt
        for ground, conversion, use, _ in picks:
            event = z[use]
            converted = conversion[use]
            complete = event[:, KIND] == CATCH
            stats = (
                {23: ~converted, 24: event[:, GAIN], 25: event[:, TD], 26: converted}
                if ground
                else {
                    58: ~converted,
                    53: complete,
                    42: complete * event[:, GAIN],
                    43: event[:, TD],
                    44: converted,
                }
            )
            credit(
                use,
                actor[use],
                {**stats, 62: converted, 68: event[:, FUMBLE], 72: event[:, LOST]},
            )
        attempt = (k == FG) | ((k == TRY) & np.isin(z[:, SPECIAL], KICKED))
        field = k[attempt] == FG
        dist = z[attempt, DISTANCE]
        made = z[attempt, MADE].astype(bool)
        kicks = {214: dist * made, 215: dist * ~made, 216: dist}
        for base, group in [
            (74, dist >= 50),
            (77, (dist >= 40) & (dist < 50)),
            (80, field & (dist < 40)),
            (83, field),
            (86, ~field),
            (198, (dist >= 50) & (dist < 60)),
            (201, dist >= 60),
        ]:
            kicks.update({base: group & made, base + 1: group, base + 2: group & ~made})
        credit(attempt, depth_chart(available, roster.kickers)[game[attempt]], kicks)

        rescued = np.flatnonzero(z[:, SPECIAL] == 63)
        if len(rescued):
            who = rescuer(roster, unhurt[rescued], actor[rescued], return_rng)
            tally(game[rescued], who, {63: np.ones(len(rescued))})

    theirs = ~mine
    other = snaps[theirs]
    kind = other[:, KIND]
    special = other[:, SPECIAL]
    against = other[:, AGAINST]

    def total(v: Array) -> Array:
        return np.bincount(slots[theirs], weights=v, minlength=BLOCK).astype(np.int32)

    for which, stat in ((KICKOFF, 101), (PUNT, 102)):
        rows = np.flatnonzero(
            (kind == which) & ((against == stat) | (other[:, LOST] == 1))
        )
        if not len(rows):
            continue
        at = slots[theirs][rows]
        scored = against[rows] == stat
        # His side's latest play before the kick, or its first, says who is hurt.
        latest = np.searchsorted(np.flatnonzero(own), np.flatnonzero(theirs)[rows]) - 1
        latest = np.maximum(latest, np.searchsorted(game, at))
        known = np.append(game, -1)[latest] == at
        able = listed[at]
        able[known] &= ~out[latest[known]]
        who = returner(roster, stat, able, return_rng)
        tally(at, who, {stat: scored, 105: scored, 68: ~scored, 72: ~scored})

    returned = {stat: total(against == stat) for stat in (93, 101, 102, 103, 104)}
    allowed = (
        6 * (other[:, TD] + (special == 63))
        + 3 * ((kind == FG) * other[:, MADE])
        + (kind == TRY) * (other[:, MADE] + 2 * np.isin(special, [2, 3]))
    )
    # A returner's touchdown counts against the side that kicked to him.
    conceded = np.bincount(
        slots[mine],
        weights=np.isin(snaps[mine, AGAINST], [93, 101, 102]),
        minlength=BLOCK,
    ).astype(np.int32)
    dropped = np.bincount(
        slots[mine], weights=snaps[mine, LOST] * kicked[mine], minlength=BLOCK
    ).astype(np.int32)
    columns[roster.dst] = {
        95: total(kind == PICK),
        96: total(other[:, LOST] * ~kicked[theirs]) + dropped,
        97: total(special == 97),
        99: total(kind == SACK),
        98: total(against == 98),
        **returned,
        94: returned[103] + returned[104],
        105: np.sum([*returned.values()], axis=0),
        120: total(allowed) + 6 * conceded,
        127: total(
            other[:, GAIN] * np.isin(kind, [RUSH, CATCH, SACK, SCRAMBLE, KNEEL])
        ),
        206: total(against == 206),
    }
    return columns, drives, left
