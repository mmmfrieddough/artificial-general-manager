"""ESPN's line for the club-mate it promotes once it rules out a running back,
receiver or tight end, rebuilt from the arithmetic of its projections: a ruling
moves the club's shares and leaves its totals and the promoted player's own
rates per touch where they were."""

import math
import statistics
from collections.abc import Collection, Iterable, Mapping, Sequence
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

GAMES = 210

UNMOVED = (
    PASSING_YARDS,
    PASSING_TDS,
    PASSING_TWO_POINT,
    INTERCEPTIONS,
    45,
    46,
    93,
    101,
    102,
    103,
    104,
    114,
    115,
    116,
    117,
    118,
    119,
)
"""Passing by a skill player, his typed long receiving touchdowns, returns and
defensive touchdowns, which a ruling leaves as they were."""

PASSING_COUNTERS = ((5, 5), (6, 10), (7, 20), (8, 25), (9, 50), (10, 100))
RUSHING_COUNTERS = ((27, 5), (28, 10), (29, 20), (30, 25), (31, 50))
RECEIVING_COUNTERS = ((47, 5), (48, 10), (49, 20), (50, 25), (51, 50))
"""(stat, divisor): ESPN's counters of each whole 5, 10, 20, 25, 50 or 100
yards, which it serves as the floor of the projected total."""

# Bonus stats as polynomials in the line's yards or carries, first downs as
# linear forms of it, named as `tools/espn-projection-model/model.py` names
# the constants it re-derives.
P15 = (0.004058196642, 9.209816477e-05, 2.933830576e-06)
R_LONG = 0.6535
P17 = (0.001623190648, -1.585779208e-05, 5.173408199e-08)
R18 = 119.0 / 881.0
P35 = (0.001833905229, 0.000016962086)
R36 = 0.7
P37 = (-7.39552e-06, 4.38678583e-05)
R38 = 33.0 / 967.0
P56 = (0.0006144058496, -4.172442101e-05, 1.9377817e-06, -1.156607727e-08)
R57 = 3.0 / 97.0
P211 = (0.26068828, 0.0234435, 0.4225055403, -0.2332760654)
P212 = (0.12188175, 0.06075319, 0.03376532, 0.74550182)
P213 = (0.227932975, 0.027576078, 0.408915593, -0.067630011)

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
        StandIn(
            intercept=2.0366793597668664,
            starter=0.26620783198162695,
            own=0.5666517693121125,
            game=0.14626998558633528,
        ),
        StandIn(
            intercept=9.701614640957969,
            starter=0.45010691248086154,
            own=0.5970824844287386,
            game=0.110066654766718,
        ),
    ),
    Position.WR: (
        StandIn(
            intercept=6.661020418270613,
            starter=0.13559304625107693,
            own=0.6101695386383229,
        ),
        None,
    ),
    Position.TE: (
        StandIn(
            intercept=3.6198576856710933,
            starter=0.22669611991303634,
            own=0.38914762798030206,
            game=0.24706056964262366,
        ),
        None,
    ),
}
"""Targets, then carries, chosen and fitted by least absolute deviations on
ESPN's promotions from 2018 to 2026's week 12. A receiver's or tight end's
carry share stays his own."""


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


def _pooled(members: Iterable[_Rates], name: str) -> float | None:
    """`name`'s rate over `members`, weighted by the volume it is per."""
    weight = _RATE_WEIGHTS[name]
    total = volume = 0.0
    for found in members:
        rate, by = getattr(found, name), getattr(found, weight)
        if rate is not None and by > 0:
            total += rate * by
            volume += by
    return total / volume if volume > 0 else None


def _borrowed(
    rates: Mapping[int, _Rates], position: Position, starter: int, named: int
) -> dict[str, float]:
    """Rates for a player with none of his own: those of the club's other
    players at his position, then of every non-quarterback, then zero."""
    same = [
        found
        for player, found in rates.items()
        if found.position is position and player not in (starter, named)
    ]
    skill = [found for found in rates.values() if found.position is not Position.QB]
    borrowed: dict[str, float] = {}
    for name in _RATE_WEIGHTS:
        rate = _pooled(same, name)
        if rate is None:
            rate = _pooled(skill, name)
        borrowed[name] = 0.0 if rate is None else rate
    return borrowed


def _on_half_percent(share: float) -> bool:
    return abs(2 * share - round(2 * share)) < 4e-4


def _carry_bases(
    carries: Sequence[float], needed: int
) -> list[tuple[float, list[float], list[bool]]]:
    """Every base at least `needed` of the club's carries are typed shares of,
    in percent on the half-percent grid, with which land on it: tried from each
    of the eight largest carries as every half percent of the base up to all of
    it."""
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
            if sum(on) >= needed:
                found.append((base, shares, on))
    return found


@dataclass(frozen=True, slots=True)
class DesignedRushes:
    base: float
    """The club's designed rushes for the week: the base every carrier but the
    passer holds a typed share of, the passer's own designed share being what
    the others leave of a hundred and his scrambles the rest of his carries."""
    scrambles: float | None
    """The passer's scrambles per dropback, where the week's shares solve."""
    designed: float | None
    """The passer's own designed share, in percent, where they solve."""


def designed_rushes(
    listed: Mapping[int, Listed], *, designed: float | None = None
) -> DesignedRushes:
    """The club's designed rushes for the week, solved from its lines. Where
    more than one base puts every carrier on the grid, the passer's designed
    share as ESPN last typed it decides, where known, and the smaller one
    otherwise."""
    others = [
        line.stats.get(CARRIES, 0.0)
        for line in listed.values()
        if line.stats.get(CARRIES, 0.0) > 1e-9 and line.stats.get(ATTEMPTS, 0.0) <= 0
    ]
    passers = [
        line.stats for line in listed.values() if line.stats.get(ATTEMPTS, 0.0) > 0
    ]
    passer = max(passers, key=lambda stats: stats.get(ATTEMPTS, 0.0), default=None)
    fallback = DesignedRushes(
        base=sum(others) / CARRY_BASE_FALLBACK, scrambles=None, designed=None
    )
    if len(others) < 2:
        return fallback
    dropbacks = (
        0.0 if passer is None else passer.get(ATTEMPTS, 0.0) + passer.get(SACKS, 0.0)
    )
    passer_carries = 0.0 if passer is None else passer.get(CARRIES, 0.0)
    candidates = []
    for base, shares, on in _carry_bases(others, math.ceil(0.6 * len(others))):
        typed = [round(2 * s) / 2 if o else float(round(s)) for s, o in zip(shares, on)]
        share = 100 - sum(typed)
        if share < -1e-9 or share > 45:
            continue
        scrambles = None
        if dropbacks > 0:
            scrambles = (passer_carries - share / 100 * base) / dropbacks
            if scrambles < -1e-9 or scrambles > 0.2:
                continue
        candidates.append(
            (
                (
                    -sum(on),
                    abs(share - round(share)),
                    0.0 if designed is None else abs(share - designed),
                    share,
                ),
                DesignedRushes(base=base, scrambles=scrambles, designed=share),
            )
        )
    return (
        min(candidates, key=lambda candidate: candidate[0])[1]
        if candidates
        else fallback
    )


def carry_base(listed: Mapping[int, Listed]) -> float:
    return designed_rushes(listed).base


def _passer(listed: Mapping[int, Listed]) -> int | None:
    passers = {
        player: line.stats[ATTEMPTS]
        for player, line in listed.items()
        if line.stats.get(ATTEMPTS, 0.0) > 0
    }
    return max(passers, key=lambda player: passers[player], default=None)


def _kept(last: ClubWeek, coming: ClubWeek, rushes: DesignedRushes) -> float | None:
    """The passer's designed share from the last game's lines where the same
    passer leads the coming week's, which ESPN keeps unless it retypes it."""
    passer = _passer(last.listed)
    return (
        rushes.designed
        if passer is not None and passer == _passer(coming.listed)
        else None
    )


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


def _game_shares(player: int, game: Mapping[int, Played]) -> tuple[float, float]:
    """His shares of the game's targets and of its non-passer carries, in
    percent."""
    own = game.get(player)
    targets = sum(played.targets for played in game.values())
    carries = sum(played.carries for played in game.values() if played.attempts <= 0)
    if own is None:
        return 0.0, 0.0
    return (
        100 * own.targets / targets if targets > 0 else 0.0,
        100 * own.carries / carries if carries > 0 and own.attempts <= 0 else 0.0,
    )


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
) -> dict[int, float] | None:
    """The coming week's line ESPN can be expected to give `named` once it
    rules out `starter`, a running back, receiver or tight end at `position`,
    from the club's lines for its last game, that game's box score and the
    club's lines for the coming week as ESPN shows them before the ruling.
    Nothing where the club's last game shows no passer line, without which its
    touchdowns cannot be split."""
    stand_ins = STAND_INS.get(position)
    last_passers = [
        player
        for player, line in last.listed.items()
        if line.stats.get(ATTEMPTS, 0.0) > 0
    ]
    if stand_ins is None or not last_passers:
        return None
    targets_stand_in, carries_stand_in = stand_ins
    rates = {player: _rates(line) for player, line in last.listed.items()}
    last_targets = (
        sum(line.stats.get(TARGETS, 0.0) for line in last.listed.values()) or 1.0
    )
    last_rushes = designed_rushes(last.listed)
    last_carries = last_rushes.base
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
    rush_base = designed_rushes(
        coming.listed, designed=_kept(last, coming, last_rushes)
    ).base

    game_targets, game_carries = _game_shares(named, game)
    own_targets = _stood_in(
        targets_stand_in,
        target_shares.get(starter, 0.0),
        target_shares.get(named, 0.0),
        game_targets,
    )
    own_carries = (
        carry_shares.get(named, 0.0)
        if carries_stand_in is None
        else _stood_in(
            carries_stand_in,
            carry_shares.get(starter, 0.0),
            carry_shares.get(named, 0.0),
            game_carries,
        )
    )

    own_position = last.listed[named].position if named in last.listed else position
    borrowed = _borrowed(rates, own_position, starter, named)
    own = rates.get(named)
    mine: dict[str, float] = {}
    for name in _RATE_WEIGHTS:
        rate = None if own is None else getattr(own, name)
        mine[name] = borrowed[name] if rate is None else float(rate)

    def rate_of(player: int, name: str) -> float:
        """His rate, which a club-mate holding a share always has."""
        return mine[name] if player == named else float(getattr(rates[player], name))

    coming_passers = {
        player: line
        for player, line in coming.listed.items()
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
        if player not in (named, starter) and player not in coming_passers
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
        found
        for player, found in rates.items()
        if found.position is starter_position and player != starter
    ]
    left: dict[str, float] = {}
    for name in _RATE_WEIGHTS:
        rate = _pooled(fellows, name)
        left[name] = mine[name] if rate is None else rate

    targets = own_targets / 100 * target_base
    per_target = mine["yards_per_target"] + THETA * YARDS_PER_TARGET_SLOPE.get(
        own_position, 0.0
    ) * (targets - (own.targets if own is not None else 0.0))
    caught = gained = scoring = 0.0
    for player, share in others_targets.items():
        volume = share / 100 * target_base
        found = rates[player]
        slope = YARDS_PER_TARGET_SLOPE.get(found.position, 0.0)
        caught += volume * rate_of(player, "catch")
        gained += volume * (
            rate_of(player, "yards_per_target")
            + THETA * slope * (volume - found.targets)
        )
        scoring += volume * rate_of(player, "tds_per_target")
    if own_targets:
        caught += targets * mine["catch"]
        gained += targets * per_target
        scoring += targets * mine["tds_per_target"]
    if left_targets:
        volume = left_targets / 100 * target_base
        caught += volume * left["catch"]
        gained += volume * left["yards_per_target"]
        scoring += volume * left["tds_per_target"]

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
    for player, line in coming_passers.items():
        passer_rates = rates.get(player)
        weight = None if passer_rates is None else passer_rates.tds_per_carry
        if weight is None:
            weight = _pooled(
                (rates[passer] for passer in last_passers), "tds_per_carry"
            )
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
    if named in coming.listed and GAMES in coming.listed[named].stats:
        rebuilt[GAMES] = coming.listed[named].stats[GAMES]
    derive(rebuilt)
    return rebuilt


def _poly(coefficients: Sequence[float], x: float) -> float:
    """Powers 1, 2, ... of x, with no constant term."""
    return sum(c * x ** (k + 1) for k, c in enumerate(coefficients))


def _floor(x: float, by: float) -> float:
    return float(math.floor(x / by + 1e-9))


def _ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def derive(stats: dict[int, float]) -> None:
    """Add the stats ESPN derives from a line's own: its counters, bonuses for
    long touchdowns and big games, first downs, ratios and yards per game, for
    a line that is targeted, passes or carries."""
    games = stats.get(GAMES)
    if stats.get(TARGETS, 0.0) > 0:
        yards = stats.get(RECEIVING_YARDS, 0.0)
        catches, tds = stats.get(RECEPTIONS, 0.0), stats.get(RECEIVING_TDS, 0.0)
        stats[60] = _ratio(yards, catches)
        if games:
            stats[61] = yards / games
        stats[213] = P213[0] * catches + P213[1] * yards + P213[2] * tds + P213[3]
        stats[56] = _poly(P56, yards)
        stats[57] = R57 * stats[56]
        stats.update({counter: _floor(yards, by) for counter, by in RECEIVING_COUNTERS})
    if stats.get(ATTEMPTS, 0.0) > 0:
        attempts, completions = stats[ATTEMPTS], stats.get(COMPLETIONS, 0.0)
        yards, tds = stats.get(PASSING_YARDS, 0.0), stats.get(PASSING_TDS, 0.0)
        stats[2] = attempts - completions
        stats[21] = completions / attempts
        if games:
            stats[22] = yards / games
        stats[211] = P211[0] * completions + P211[1] * yards + P211[2] * tds + P211[3]
        stats[15] = P15[0] + P15[1] * yards + P15[2] * yards * yards
        stats[16] = R_LONG * stats[15]
        stats[17] = _poly(P17, yards)
        stats[18] = R18 * stats[17]
        stats.update({counter: _floor(yards, by) for counter, by in PASSING_COUNTERS})
        stats[11], stats[12] = _floor(completions, 5), _floor(completions, 10)
    if stats.get(CARRIES, 0.0) > 0:
        carries = stats[CARRIES]
        yards, tds = stats.get(RUSHING_YARDS, 0.0), stats.get(RUSHING_TDS, 0.0)
        stats.update({counter: _floor(yards, by) for counter, by in RUSHING_COUNTERS})
        stats[33], stats[34] = _floor(carries, 5), _floor(carries, 10)
        stats[35] = P35[0] * carries + P35[1] * carries * carries
        stats[36] = R36 * stats[35]
        stats[37] = P37[0] * yards + P37[1] * yards * yards
        stats[38] = R38 * stats[37]
        stats[39] = _ratio(yards, carries)
        if games:
            stats[40] = yards / games
        stats[212] = P212[0] + P212[1] * carries + P212[2] * yards + P212[3] * tds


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
    rushing_lost = LOST_PER_RUSHING_FUMBLE * rushing
    receiving_lost = LOST_PER_RECEIVING_FUMBLE * receiving
    tds_per_fumble = (
        block.get(FUMBLE_TDS, 0.0) / block[FUMBLES]
        if block.get(FUMBLES, 0.0) > 0
        else FUMBLE_TDS_PER_FUMBLE
    )
    return {
        RUSHING_FUMBLES: rushing,
        RECEIVING_FUMBLES: receiving,
        FUMBLES: rushing + receiving,
        RUSHING_FUMBLES_LOST: rushing_lost,
        RECEIVING_FUMBLES_LOST: receiving_lost,
        FUMBLES_LOST: rushing_lost + receiving_lost,
        FUMBLE_TDS: tds_per_fumble * (rushing + receiving),
    }


TARGET_STEP, CARRY_STEP = 0.2, 0.4
"""How far ESPN moves a listed player's share of his club's targets, and a
running back's of its designed rushes, toward his share of the game just
played, chosen on ESPN's later weeks from 2018 to 2026's week 12."""


def _on_grid(raw: Mapping[int, float], total: float, step: float) -> dict[int, float]:
    """`raw` scaled to `total` and rounded to multiples of `step` by largest
    remainder, as ESPN types a table."""
    kept = {player: max(share, 0.0) for player, share in raw.items()}
    whole = sum(kept.values())
    if whole <= 0:
        return dict.fromkeys(raw, 0.0)
    units = {player: share * total / whole / step for player, share in kept.items()}
    counts = {player: math.floor(unit + 1e-9) for player, unit in units.items()}
    short = round(total / step - sum(counts.values()))
    for player in sorted(units, key=lambda player: counts[player] - units[player])[
        : max(short, 0)
    ]:
        counts[player] += 1
    return {player: count * step for player, count in counts.items()}


def _carried(
    player: int, last: ClubWeek, coming: ClubWeek, defence: float
) -> tuple[_Rates, float] | None:
    """His rates as the coming week stands, rate for rate: from his coming
    line where it shows the rate, or else from his last line, his yards per
    carry moved by `defence` and every other rate as his club-mates' moved;
    with the targets his yards per target were read at."""
    now = _rates(coming.listed[player]) if player in coming.listed else None
    then = _rates(last.listed[player]) if player in last.listed else None
    if now is None and then is None:
        return None
    pairs = [
        (_rates(line), _rates(coming.listed[mate]))
        for mate, line in last.listed.items()
        if mate in coming.listed and mate != player
    ]
    found: dict[str, float | None] = {}
    for name in _RATE_WEIGHTS:
        rate = None if now is None else getattr(now, name)
        if (
            rate is None
            and then is not None
            and then.yards_per_carry is not None
            and name == "yards_per_carry"
        ):
            rate = then.yards_per_carry + defence
        elif rate is None and then is not None and getattr(then, name) is not None:
            factors = [
                getattr(after, name) / getattr(before, name)
                for before, after in pairs
                if getattr(before, name) and getattr(after, name) is not None
            ]
            rate = getattr(then, name) * (
                statistics.median(factors) if factors else 1.0
            )
        found[name] = rate
    source = now if now is not None and now.yards_per_target is not None else then
    position = (now or then).position  # type: ignore[union-attr]
    rates = _Rates(
        position=position,
        targets=0.0,
        carries=0.0,
        catch=found["catch"],
        yards_per_target=found["yards_per_target"],
        tds_per_target=found["tds_per_target"],
        yards_per_carry=found["yards_per_carry"],
        tds_per_carry=found["tds_per_carry"],
    )
    return rates, 0.0 if source is None else source.targets


def later_line(
    position: Position,
    *,
    named: int,
    last: ClubWeek,
    game: Mapping[int, Played],
    coming: ClubWeek,
) -> dict[int, float] | None:
    """The coming week's line ESPN can be expected to give `named`, whom it
    promoted for the club's last game, once it rules the starter out again:
    the club's tables from that game's lines, each listed player's share
    stepped toward his share of the game, on the club's totals and every
    player's rates as ESPN shows them for the coming week before the ruling.
    Nothing where `named` held no share last week, or the coming week shows no
    passer line."""
    last_targets = sum(line.stats.get(TARGETS, 0.0) for line in last.listed.values())
    target_table = {
        player: 100 * line.stats[TARGETS] / last_targets
        for player, line in last.listed.items()
        if line.stats.get(TARGETS, 0.0) > 0
    }
    rushes = designed_rushes(last.listed)
    last_passer = _passer(last.listed)
    carry_table = {
        player: 100 * line.stats[CARRIES] / rushes.base
        for player, line in last.listed.items()
        if line.stats.get(CARRIES, 0.0) > 0 and player != last_passer
    }
    passer_share = 100 - sum(carry_table.values())
    coming_passers = [
        p for p, line in coming.listed.items() if line.stats.get(ATTEMPTS, 0.0) > 0
    ]
    if (named not in target_table and named not in carry_table) or not coming_passers:
        return None

    game_targets = sum(played.targets for played in game.values())
    passers = {
        p
        for p, played in game.items()
        if played.attempts > 0
        and (p not in last.listed or last.listed[p].position is Position.QB)
    } | ({last_passer} if last_passer is not None else set())
    game_carries = sum(played.carries for p, played in game.items() if p not in passers)
    scale = sum(carry_table.values()) / 100
    targets_raw = {
        player: share
        + (
            TARGET_STEP * (100 * game[player].targets / game_targets - share)
            if player in game and game_targets > 0
            else 0.0
        )
        for player, share in target_table.items()
    }
    carries_raw = {
        player: share
        + (
            CARRY_STEP * (100 * game[player].carries / game_carries * scale - share)
            if player in game
            and game_carries > 0
            and last.listed[player].position is Position.RB
            else 0.0
        )
        for player, share in carry_table.items()
    }
    target_shares = _on_grid(targets_raw, 100.0, 1.0)
    carry_shares = _on_grid(carries_raw, 100 - passer_share, 0.5)

    defence = _defence_move(last, coming, game, (named,))
    found = {
        player: carried
        for player in {*target_shares, *carry_shares}
        if (carried := _carried(player, last, coming, defence)) is not None
    }
    if named not in found:
        return None
    target_base = sum(line.stats.get(TARGETS, 0.0) for line in coming.listed.values())
    _, completions, passing_yards, passing_tds = _passing(coming.listed)

    def volume(player: int) -> float:
        return target_shares.get(player, 0.0) / 100 * target_base

    caught = gained = scoring = 0.0
    for player, (rates, targets_then) in found.items():
        targets = volume(player)
        if targets <= 0:
            continue
        slope = YARDS_PER_TARGET_SLOPE.get(rates.position, 0.0)
        caught += targets * (rates.catch or 0.0)
        gained += targets * (
            (rates.yards_per_target or 0.0) + THETA * slope * (targets - targets_then)
        )
        scoring += targets * (rates.tds_per_target or 0.0)
    mine, mine_targets_then = found[named]
    targets = volume(named)
    per_target = (mine.yards_per_target or 0.0) + THETA * YARDS_PER_TARGET_SLOPE.get(
        mine.position, 0.0
    ) * (targets - mine_targets_then)
    receptions = (
        completions * targets * (mine.catch or 0.0) / caught if caught > 0 else 0.0
    )
    receiving_yards = (
        passing_yards * targets * per_target / gained if gained > 0 else 0.0
    )
    receiving_tds = (
        passing_tds * targets * (mine.tds_per_target or 0.0) / scoring
        if scoring > 0
        else 0.0
    )

    rush_base = designed_rushes(
        coming.listed, designed=_kept(last, coming, rushes)
    ).base
    coming_passer = max(coming_passers, key=lambda p: coming.listed[p].stats[ATTEMPTS])
    carries = carry_shares.get(named, 0.0) / 100 * rush_base
    rushing_yards = carries * (mine.yards_per_carry or 0.0)
    rushing_tds = sum(
        line.stats.get(RUSHING_TDS, 0.0) for line in coming.listed.values()
    )
    weighted = sum(
        share / 100 * rush_base * (found[player][0].tds_per_carry or 0.0)
        for player, share in carry_shares.items()
        if player in found
    )
    passer_line = coming.listed[coming_passer]
    passer_rates = _rates(passer_line)
    weighted += passer_line.stats.get(CARRIES, 0.0) * (
        passer_rates.tds_per_carry or 0.0
    )
    own_rushing_tds = (
        rushing_tds * carries * (mine.tds_per_carry or 0.0) / weighted
        if weighted > 0
        else 0.0
    )

    block = (coming.listed.get(named) or last.listed[named]).stats
    week = ClubWeek(listed={**last.listed, **coming.listed}, points_allowed=None)
    rebuilt = {
        TARGETS: targets,
        RECEPTIONS: receptions,
        RECEIVING_YARDS: receiving_yards,
        RECEIVING_TDS: receiving_tds,
        CARRIES: carries,
        RUSHING_YARDS: rushing_yards,
        RUSHING_TDS: own_rushing_tds,
        RUSHING_TWO_POINT: own_rushing_tds
        * _club_ratio(week, (named, *coming.listed), RUSHING_TWO_POINT, RUSHING_TDS),
        RECEIVING_TWO_POINT: receiving_tds
        * _club_ratio(
            week, (named, *coming.listed), RECEIVING_TWO_POINT, RECEIVING_TDS
        ),
    }
    rebuilt.update(_fumbles(block, mine.position, carries, receptions))
    rebuilt.update({stat: block[stat] for stat in UNMOVED if block.get(stat)})
    rebuilt[TWO_POINT] = (
        rebuilt.get(PASSING_TWO_POINT, 0.0)
        + rebuilt[RUSHING_TWO_POINT]
        + rebuilt[RECEIVING_TWO_POINT]
    )
    rebuilt[TURNOVERS] = rebuilt[FUMBLES_LOST] + rebuilt.get(INTERCEPTIONS, 0.0)
    if GAMES in block:
        rebuilt[GAMES] = block[GAMES]
    derive(rebuilt)
    return rebuilt
