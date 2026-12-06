"""ESPN's line for the club-mate it promotes once it rules out a running back,
receiver or tight end, rebuilt from the arithmetic of its projections: a ruling
moves the club's shares and leaves its totals and the promoted player's own
rates per touch where they were."""

import math
import statistics
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from .position import Position

ATTEMPTS, COMPLETIONS, PASSING_YARDS, PASSING_TDS, SACKS = 0, 1, 3, 4, 64
CARRIES, RUSHING_YARDS, RUSHING_TDS, RUSHING_TWO_POINT = 23, 24, 25, 26
TARGETS, RECEPTIONS, RECEIVING_YARDS, RECEIVING_TDS = 58, 53, 42, 43
RECEIVING_TWO_POINT, PASSING_TWO_POINT, TWO_POINT = 44, 19, 62
INTERCEPTIONS, TURNOVERS = 20, 73
RUSHING_FUMBLES, RECEIVING_FUMBLES, FUMBLES = 66, 67, 68
RUSHING_FUMBLES_LOST, RECEIVING_FUMBLES_LOST, FUMBLES_LOST = 70, 71, 72
FUMBLE_TDS = 63

UNMOVED = (3, 4, 19, 20, 93, 101, 102, 103, 104)
"""Passing by a skill player, returns and defensive touchdowns, which a ruling
leaves as they were."""

YARD_COUNTERS = {
    RUSHING_YARDS: ((27, 5), (28, 10), (29, 20), (30, 25), (31, 50)),
    CARRIES: ((33, 5), (34, 10)),
    RECEIVING_YARDS: ((47, 5), (48, 10), (49, 20), (50, 25), (51, 50)),
}
"""ESPN's counters of each whole 5, 10, 20, 25 or 50, which it serves as the
floor of the projected total."""

THETA = 0.1474
YARDS_PER_TARGET_SLOPE = {
    Position.WR: 1.0,
    Position.TE: 0.4649401,
    Position.RB: 0.6901426,
}
"""A receiver's yards per target rise by THETA times his position's slope for
each target more he is projected, in the club multiplier's own gauge."""

LOST_PER_RUSHING_FUMBLE, LOST_PER_RECEIVING_FUMBLE = 0.46, 0.56
FUMBLE_TDS_PER_FUMBLE = 0.0044
FUMBLES_PER_TOUCH = {
    Position.RB: 0.008596493,
    Position.WR: 0.018296964,
    Position.TE: 0.012168233,
}
"""ESPN's default rate for a player with no fumble rate of his own."""

POINTS_ALLOWED_PER_TD = 6.95
"""Six for the touchdown, its extra point made about 95 times in a hundred
tries, and two-point tries for the rest."""

CARRY_BASE_FALLBACK = 0.95
"""Non-passer carries as a share of the club's designed rushes, for a week
whose shares cannot be solved."""


@dataclass(frozen=True, slots=True)
class StandIn:
    """A promoted player's share of his club's targets or designed rushes, in
    percent: `intercept`, plus `starter` per point of the starter's share for
    their club's last game, plus `own` per point of his own, plus `game` per
    point of his share of that game's targets or non-passer carries."""

    intercept: float
    starter: float
    own: float
    game: float = 0.0


STAND_INS: Mapping[Position, tuple[StandIn, StandIn | None]] = {
    Position.RB: (
        StandIn(intercept=2.5342, starter=0.2338, own=0.5594, game=0.1411),
        StandIn(intercept=8.9874, starter=0.4390, own=0.5917, game=0.1289),
    ),
    Position.WR: (StandIn(intercept=6.2051, starter=0.1966, own=0.5556), None),
    Position.TE: (
        StandIn(intercept=3.6664, starter=0.2119, own=0.3802, game=0.2676),
        None,
    ),
}
"""Targets, then carries, fitted by least absolute deviations on ESPN's
promotions of 2018 to 2022. A receiver's or tight end's carry share stays his
own."""


@dataclass(frozen=True, slots=True)
class Listed:
    """A player ESPN projects for the club in a week, and his line by ESPN
    stat id."""

    position: Position
    stats: Mapping[int, float]


@dataclass(frozen=True, slots=True)
class ClubWeek:
    listed: Mapping[int, Listed]
    """Every quarterback, running back, receiver and tight end ESPN projects
    for the club that week, by player id."""
    points_allowed: float | None
    """What ESPN projects the club's opponent's defence to allow."""


@dataclass(frozen=True, slots=True)
class Played:
    """A player's targets, carries and pass attempts in the club's game."""

    targets: float
    carries: float
    attempts: float


@dataclass(frozen=True, slots=True)
class _Rates:
    position: Position
    targets: float
    carries: float
    catch: float | None
    yards_per_target: float | None
    tds_per_target: float | None
    yards_per_carry: float | None
    tds_per_carry: float | None


_RATE_WEIGHTS = {
    "catch": "targets",
    "yards_per_target": "targets",
    "tds_per_target": "targets",
    "yards_per_carry": "carries",
    "tds_per_carry": "carries",
}


def _rates(listed: Listed) -> _Rates:
    stats = listed.stats
    targets, carries = stats.get(TARGETS, 0.0), stats.get(CARRIES, 0.0)

    def per(stat: int, volume: float) -> float | None:
        return stats.get(stat, 0.0) / volume if volume > 0 else None

    return _Rates(
        position=listed.position,
        targets=targets,
        carries=carries,
        catch=per(RECEPTIONS, targets),
        yards_per_target=per(RECEIVING_YARDS, targets),
        tds_per_target=per(RECEIVING_TDS, targets),
        yards_per_carry=per(RUSHING_YARDS, carries),
        tds_per_carry=per(RUSHING_TDS, carries),
    )


def _pooled(
    rates: Mapping[int, _Rates], members: Collection[int], name: str
) -> float | None:
    """`name`'s rate over `members`, weighted by the volume it is per."""
    weight = _RATE_WEIGHTS[name]
    total = volume = 0.0
    for player in members:
        found = rates.get(player)
        if found is None:
            continue
        rate, by = getattr(found, name), getattr(found, weight)
        if rate is not None and by > 0:
            total += rate * by
            volume += by
    return total / volume if volume > 0 else None


def _borrowed(
    rates: Mapping[int, _Rates],
    position: Position,
    starter: int,
    without: Collection[int],
) -> dict[str, float]:
    """Rates for a player with none of his own: those of the club's other
    players at his position, then of every non-quarterback, then nothing."""
    same = [
        player
        for player, found in rates.items()
        if found.position is position and player != starter and player not in without
    ]
    skill = [
        player for player, found in rates.items() if found.position is not Position.QB
    ]
    borrowed: dict[str, float] = {}
    for name in _RATE_WEIGHTS:
        rate = _pooled(rates, same, name)
        if rate is None:
            rate = _pooled(rates, skill, name)
        borrowed[name] = 0.0 if rate is None else rate
    return borrowed


def _on_half_percent(share: float) -> bool:
    return abs(2 * share - round(2 * share)) < 4e-4


def _carry_bases(
    carries: Sequence[float],
) -> list[tuple[int, float, list[float], list[bool]]]:
    """Every base the club's carries may be typed shares of, in percent on the
    half-percent grid, with how many land on it: tried from each of the eight
    largest carries as every half percent of the base up to all of it."""
    largest = sorted(range(len(carries)), key=lambda i: -carries[i])[:8]
    seen: set[int] = set()
    found = []
    for i in largest:
        for halves in range(1, 201):
            base = 100 * carries[i] / (halves / 2)
            key = round(math.log(base) * 2e6)
            if key in seen:
                continue
            seen.add(key)
            shares = [100 * value / base for value in carries]
            on = [_on_half_percent(share) for share in shares]
            if sum(on) >= 2:
                found.append((sum(on), base, shares, on))
    return found


def carry_base(listed: Mapping[int, Listed]) -> float:
    """The club's designed rushes for the week: the base every carrier but the
    passer holds a typed share of, the passer's own designed share being what
    the others leave of a hundred and his scrambles the rest of his carries."""
    others = [
        line.stats.get(CARRIES, 0.0)
        for line in listed.values()
        if line.stats.get(CARRIES, 0.0) > 1e-9 and line.stats.get(ATTEMPTS, 0.0) <= 0
    ]
    passers = [
        line.stats for line in listed.values() if line.stats.get(ATTEMPTS, 0.0) > 0
    ]
    passer = max(passers, key=lambda stats: stats.get(ATTEMPTS, 0.0), default=None)
    fallback = sum(others) / CARRY_BASE_FALLBACK
    if len(others) < 2:
        return fallback
    candidates = []
    for order, (count, base, shares, on) in enumerate(_carry_bases(others)):
        if count < max(2, math.ceil(0.6 * len(others))):
            continue
        typed = [round(2 * s) / 2 if o else float(round(s)) for s, o in zip(shares, on)]
        designed = 100 - sum(typed)
        if designed < -1e-9 or designed > 45:
            continue
        if passer is not None:
            dropbacks = passer.get(ATTEMPTS, 0.0) + passer.get(SACKS, 0.0)
            if dropbacks > 0:
                scrambles = (
                    passer.get(CARRIES, 0.0) - designed / 100 * base
                ) / dropbacks
                if scrambles < -1e-9 or scrambles > 0.2:
                    continue
        candidates.append(
            (-count, abs(designed - round(designed)), designed, order, base)
        )
    return min(candidates)[4] if candidates else fallback


def _passing(listed: Mapping[int, Listed]) -> tuple[float, float, float, float]:
    """The club's pass attempts, completions, passing yards and passing
    touchdowns over its passer lines."""
    lines = [
        line.stats for line in listed.values() if line.stats.get(ATTEMPTS, 0.0) > 0
    ]
    return (
        sum(stats.get(ATTEMPTS, 0.0) for stats in lines),
        sum(stats.get(COMPLETIONS, 0.0) for stats in lines),
        sum(stats.get(PASSING_YARDS, 0.0) for stats in lines),
        sum(stats.get(PASSING_TDS, 0.0) for stats in lines),
    )


def _game_share(player: int, game: Mapping[int, Played], name: str) -> float:
    """His share of the game's targets, or of its non-passer carries, in
    percent."""
    own = game.get(player)
    if name == "targets":
        total = sum(played.targets for played in game.values())
        return 100 * own.targets / total if own is not None and total > 0 else 0.0
    total = sum(played.carries for played in game.values() if played.attempts <= 0)
    if own is None or total <= 0 or own.attempts > 0:
        return 0.0
    return 100 * own.carries / total


def _stood_in(stand_in: StandIn, starter: float, own: float, game: float) -> float:
    share = stand_in.intercept + stand_in.starter * starter + stand_in.own * own
    return min(max(share + stand_in.game * game, 0.0), 100.0)


def promoted_line(
    position: Position,
    *,
    starter: int,
    named: int,
    last: ClubWeek,
    game: Mapping[int, Played],
    coming: ClubWeek,
) -> dict[int, float]:
    """The coming week's line ESPN can be expected to give `named` once it
    rules out `starter`, a running back, receiver or tight end at `position`,
    from the club's lines for its last game, that game's box score and the
    club's lines for the coming week as ESPN shows them before the ruling."""
    targets_stand_in, carries_stand_in = STAND_INS[position]
    rates = {player: _rates(line) for player, line in last.listed.items()}
    last_targets = (
        sum(line.stats.get(TARGETS, 0.0) for line in last.listed.values()) or 1.0
    )
    last_carries = carry_base(last.listed)
    target_shares = {
        player: 100 * line.stats.get(TARGETS, 0.0) / last_targets
        for player, line in last.listed.items()
        if line.stats.get(TARGETS, 0.0) > 0
    }
    carry_shares = {
        player: 100 * line.stats.get(CARRIES, 0.0) / last_carries
        for player, line in last.listed.items()
        if line.stats.get(CARRIES, 0.0) > 0 and line.stats.get(ATTEMPTS, 0.0) <= 0
    }
    target_base = sum(line.stats.get(TARGETS, 0.0) for line in coming.listed.values())
    rush_base = carry_base(coming.listed)

    own_targets = _stood_in(
        targets_stand_in,
        target_shares.get(starter, 0.0),
        target_shares.get(named, 0.0),
        _game_share(named, game, "targets"),
    )
    own_carries = (
        carry_shares.get(named, 0.0)
        if carries_stand_in is None
        else _stood_in(
            carries_stand_in,
            carry_shares.get(starter, 0.0),
            carry_shares.get(named, 0.0),
            _game_share(named, game, "carries"),
        )
    )

    own_position = last.listed[named].position if named in last.listed else position
    borrowed = _borrowed(rates, own_position, starter, (named,))
    own = rates.get(named)
    mine: dict[str, float] = {}
    for name in _RATE_WEIGHTS:
        rate = None if own is None else getattr(own, name)
        mine[name] = borrowed[name] if rate is None else float(rate)

    def rate_of(player: int, name: str) -> float:
        if player == named:
            return mine[name]
        found = rates.get(player)
        rate = None if found is None else getattr(found, name)
        if rate is not None:
            return float(rate)
        fallback_position = position if found is None else found.position
        return _borrowed(rates, fallback_position, starter, (player,))[name]

    passers = {
        player
        for week in (last, coming)
        for player, line in week.listed.items()
        if line.stats.get(ATTEMPTS, 0.0) > 0
    }
    others_targets = {
        player: share
        for player, share in target_shares.items()
        if player not in (named, starter)
    }
    others_carries = {
        player: share
        for player, share in carry_shares.items()
        if player not in (named, starter) and player not in passers
    }
    # The part of the starter's share the named player does not take goes to
    # no one in particular, at the rates of the starter's position's others.
    left_targets = target_shares.get(starter, 0.0) - (
        own_targets - target_shares.get(named, 0.0)
    )
    left_carries = carry_shares.get(starter, 0.0) - (
        own_carries - carry_shares.get(named, 0.0)
    )
    starter_position = rates[starter].position if starter in rates else own_position
    fellows = [
        player
        for player, found in rates.items()
        if found.position is starter_position and player != starter
    ]
    left: dict[str, float] = {}
    for name in _RATE_WEIGHTS:
        rate = _pooled(rates, fellows, name)
        left[name] = mine[name] if rate is None else rate

    total = sum(others_targets.values()) + own_targets + left_targets
    scale = 100 / total if total > 0 else 1.0
    caught = gained = scoring = 0.0
    for player, share in {**others_targets, named: own_targets}.items():
        if share == 0:
            continue
        volume = share / 100 * target_base * (1 if player == named else scale)
        per_target = rate_of(player, "yards_per_target")
        found = rates.get(player)
        if found is not None and found.targets > 0:
            per_target += (
                THETA
                * YARDS_PER_TARGET_SLOPE.get(found.position, 0.0)
                * (volume - found.targets)
            )
        elif player == named:
            per_target += THETA * YARDS_PER_TARGET_SLOPE.get(own_position, 0.0) * volume
        caught += volume * rate_of(player, "catch")
        gained += volume * per_target
        scoring += volume * rate_of(player, "tds_per_target")
    if left_targets:
        volume = left_targets * scale / 100 * target_base
        caught += volume * left["catch"]
        gained += volume * left["yards_per_target"]
        scoring += volume * left["tds_per_target"]

    targets = own_targets / 100 * target_base
    per_target = mine["yards_per_target"] + THETA * YARDS_PER_TARGET_SLOPE.get(
        own_position, 0.0
    ) * (targets - (own.targets if own is not None else 0.0))
    attempts, completions, passing_yards, passing_tds = _passing(coming.listed)
    if attempts <= 0:
        attempts, completions, passing_yards, passing_tds = _passing(last.listed)
    receptions = targets * mine["catch"] * completions / caught if caught > 0 else 0.0
    receiving_yards = (
        targets * per_target * passing_yards / gained if gained > 0 else 0.0
    )
    receiving_tds = (
        targets * mine["tds_per_target"] * passing_tds / scoring if scoring > 0 else 0.0
    )

    carries = own_carries / 100 * rush_base
    rushing_yards = carries * (
        mine["yards_per_carry"] + _defence_move(last, coming, game, (named, starter))
    )
    rushing_tds = _rushing_tds(last, coming, passing_tds)
    weighted = sum(
        share / 100 * rush_base * rate_of(player, "tds_per_carry")
        for player, share in {**others_carries, named: own_carries}.items()
        if share != 0
    )
    if left_carries:
        weighted += left_carries / 100 * rush_base * left["tds_per_carry"]
    last_passers = [
        player
        for player, line in last.listed.items()
        if line.stats.get(ATTEMPTS, 0.0) > 0
    ]
    for player, line in coming.listed.items():
        if line.stats.get(ATTEMPTS, 0.0) <= 0:
            continue
        found = rates.get(player)
        weight = found.tds_per_carry if found is not None else None
        if weight is None:
            weight = _pooled(rates, last_passers, "tds_per_carry")
        weighted += line.stats.get(CARRIES, 0.0) * (weight or 0.0)
    own_rushing_tds = (
        rushing_tds * carries * mine["tds_per_carry"] / weighted
        if weighted > 0
        else 0.0
    )

    block = last.listed[named].stats if named in last.listed else {}
    rebuilt = {
        TARGETS: targets,
        RECEPTIONS: receptions,
        RECEIVING_YARDS: receiving_yards,
        RECEIVING_TDS: receiving_tds,
        CARRIES: carries,
        RUSHING_YARDS: rushing_yards,
        RUSHING_TDS: own_rushing_tds,
        RUSHING_TWO_POINT: own_rushing_tds
        * _club_ratio(last, (starter, named), RUSHING_TWO_POINT, RUSHING_TDS),
        RECEIVING_TWO_POINT: receiving_tds
        * _club_ratio(last, (starter, named), RECEIVING_TWO_POINT, RECEIVING_TDS),
    }
    rebuilt.update(_fumbles(block, own_position, carries, receptions))
    rebuilt.update({stat: block[stat] for stat in UNMOVED if block.get(stat)})
    rebuilt[TWO_POINT] = (
        rebuilt.get(PASSING_TWO_POINT, 0.0)
        + rebuilt[RUSHING_TWO_POINT]
        + rebuilt[RECEIVING_TWO_POINT]
    )
    rebuilt[TURNOVERS] = rebuilt[FUMBLES_LOST] + rebuilt.get(INTERCEPTIONS, 0.0)
    for stat, counters in YARD_COUNTERS.items():
        rebuilt.update(
            {
                counter: float(math.floor(rebuilt[stat] / by + 1e-9))
                for counter, by in counters
            }
        )
    return rebuilt


def _defence_move(
    last: ClubWeek,
    coming: ClubWeek,
    game: Mapping[int, Played],
    without: Collection[int],
) -> float:
    """How far the opposing defence moves a carrier's yards per carry from the
    club's last game to the coming one, read on carriers whose own rate has no
    reason to move: those projected both weeks who had no carry in that game,
    or failing any, every carrier projected both weeks."""
    both = [
        player
        for player, line in last.listed.items()
        if player in coming.listed
        and player not in without
        and line.stats.get(CARRIES, 0.0) > 1e-6
        and coming.listed[player].stats.get(CARRIES, 0.0) > 1e-6
    ]
    idle = [
        player
        for player in both
        if (game[player].carries if player in game else 0.0) == 0
    ]
    moves = [
        coming.listed[player].stats.get(RUSHING_YARDS, 0.0)
        / coming.listed[player].stats[CARRIES]
        - last.listed[player].stats.get(RUSHING_YARDS, 0.0)
        / last.listed[player].stats[CARRIES]
        for player in (idle or both)
    ]
    return statistics.median(moves) if moves else 0.0


def _rushing_tds(last: ClubWeek, coming: ClubWeek, passing_tds: float) -> float:
    """The club's rushing touchdowns in the coming week: its touchdowns in the
    last game's lines, moved by how much more the coming opponent's defence is
    projected to allow, less the coming week's passing touchdowns."""
    last_passing = _passing(last.listed)[3]
    last_rushing = sum(
        line.stats.get(RUSHING_TDS, 0.0) for line in last.listed.values()
    )
    if last.points_allowed is not None and coming.points_allowed is not None:
        moved = (coming.points_allowed - last.points_allowed) / POINTS_ALLOWED_PER_TD
        return max(last_passing + last_rushing + moved - passing_tds, 0.0)
    return (
        passing_tds * last_rushing / last_passing if last_passing > 0 else last_rushing
    )


def _club_ratio(
    last: ClubWeek, players: Sequence[int], numerator: int, denominator: int
) -> float:
    """One of the ratios ESPN holds once per club and week, such as two-point
    conversions per rushing touchdown, read off the first of `players` whose
    line carries it."""
    for player in players:
        line = last.listed.get(player)
        if line is not None and line.stats.get(denominator, 0.0) > 1e-9:
            return line.stats.get(numerator, 0.0) / line.stats[denominator]
    return 0.0


def _fumbles(
    block: Mapping[int, float], position: Position, carries: float, receptions: float
) -> dict[int, float]:
    """Fumbles at his own rates per carry and per reception, or ESPN's
    position default where his line had no touches to carry one."""
    rushes, catches = block.get(CARRIES, 0.0), block.get(RECEPTIONS, 0.0)
    default = (
        block.get(FUMBLES, 0.0) / (rushes + catches)
        if rushes + catches > 0
        else FUMBLES_PER_TOUCH.get(position, 0.01)
    )
    per_rush = block.get(RUSHING_FUMBLES, 0.0) / rushes if rushes > 0 else default
    per_catch = block.get(RECEIVING_FUMBLES, 0.0) / catches if catches > 0 else default
    rushing, receiving = per_rush * carries, per_catch * receptions
    tds_per_fumble = (
        block.get(FUMBLE_TDS, 0.0) / block[FUMBLES]
        if block.get(FUMBLES, 0.0) > 0
        else FUMBLE_TDS_PER_FUMBLE
    )
    return {
        RUSHING_FUMBLES: rushing,
        RECEIVING_FUMBLES: receiving,
        FUMBLES: rushing + receiving,
        RUSHING_FUMBLES_LOST: LOST_PER_RUSHING_FUMBLE * rushing,
        RECEIVING_FUMBLES_LOST: LOST_PER_RECEIVING_FUMBLE * receiving,
        FUMBLES_LOST: LOST_PER_RUSHING_FUMBLE * rushing
        + LOST_PER_RECEIVING_FUMBLE * receiving,
        FUMBLE_TDS: tds_per_fumble * (rushing + receiving),
    }
