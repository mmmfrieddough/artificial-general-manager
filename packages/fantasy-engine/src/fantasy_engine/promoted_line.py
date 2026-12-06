"""ESPN's line for the club-mate it promotes once it rules out a running back,
receiver or tight end, rebuilt from the arithmetic of its projections: a ruling
moves the club's shares and leaves its totals and the promoted player's own
rates per touch where they were."""

import enum
import math
import statistics
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from .position import Position

ATTEMPTS, COMPLETIONS, PASSING_YARDS, PASSING_TDS, SACKS = 0, 1, 3, 4, 64
CARRIES, RUSHING_YARDS, RUSHING_TDS, RUSHING_TWO_POINT = 23, 24, 25, 26
TARGETS, RECEPTIONS, RECEIVING_YARDS, RECEIVING_TDS = 58, 53, 42, 43
RECEIVING_TWO_POINT, PASSING_TWO_POINT, TWO_POINT = 44, 19, 62
INTERCEPTIONS, TURNOVERS = 20, 73
DROPBACK_FUMBLES, RUSHING_FUMBLES, RECEIVING_FUMBLES, FUMBLES = 65, 66, 67, 68
DROPBACK_FUMBLES_LOST, RUSHING_FUMBLES_LOST, RECEIVING_FUMBLES_LOST = 69, 70, 71
FUMBLES_LOST, FUMBLE_TDS = 72, 63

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

# Bonus stats as polynomials in the line's yards or carries, and first downs
# as linear forms of it.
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

LOST_PER_DROPBACK_FUMBLE = 0.48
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
ESPN's promotions. A receiver's or tight end's carry share stays his own."""

TARGET_STEP, CARRY_STEP = 0.2, 0.4
"""How far ESPN moves a listed player's share of his club's targets, and a
running back's of its designed rushes, toward his share of the game just
played."""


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
    """A quarterback's alone: a back's or receiver's trick pass makes him no
    passer."""


class Unbuilt(enum.Enum):
    """Why a line cannot be rebuilt."""

    NO_PASSER_LINE = enum.auto()
    """The club's last game shows no passer line, without which its
    touchdowns cannot be split."""
    NO_SHARE = enum.auto()
    """The player held no share of the club's targets or carries in its last
    game's lines."""
    NO_STARTER_LINE = enum.auto()
    """ESPN shows the starting quarterback no passer line for the club's last
    game or the coming week."""


@dataclass(frozen=True, slots=True)
class _Rates:
    position: Position
    targets: float
    """The targets his yards per target were read at."""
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


def _per_target(rates: _Rates, targets: float) -> float:
    """His yards per target at `targets`: his rate moved by THETA times his
    position's slope for each target more than it was read at."""
    slope = YARDS_PER_TARGET_SLOPE.get(rates.position, 0.0)
    return (rates.yards_per_target or 0.0) + THETA * slope * (targets - rates.targets)


@dataclass(frozen=True, slots=True)
class Totals:
    """A club's week as its lines add up."""

    attempts: float
    completions: float
    passing_yards: float
    passing_tds: float
    sacks: float
    rushing_tds: float
    carries: float

    @property
    def tds(self) -> float:
        return self.passing_tds + self.rushing_tds

    @property
    def plays(self) -> float:
        return self.attempts + self.sacks + self.carries


def totals(listed: Mapping[int, Listed], *, quarterbacks: bool = False) -> Totals:
    """The club's week over every line that passes, or over its quarterbacks'
    alone, which is how the league and a replacement's history were counted
    when the quarterback stand-ins were fitted."""
    passers = [
        line.stats
        for line in listed.values()
        if (
            line.position is Position.QB
            if quarterbacks
            else line.stats.get(ATTEMPTS, 0.0) > 0
        )
    ]
    return Totals(
        attempts=sum(stats.get(ATTEMPTS, 0.0) for stats in passers),
        completions=sum(stats.get(COMPLETIONS, 0.0) for stats in passers),
        passing_yards=sum(stats.get(PASSING_YARDS, 0.0) for stats in passers),
        passing_tds=sum(stats.get(PASSING_TDS, 0.0) for stats in passers),
        sacks=sum(stats.get(SACKS, 0.0) for stats in passers),
        rushing_tds=sum(line.stats.get(RUSHING_TDS, 0.0) for line in listed.values()),
        carries=sum(line.stats.get(CARRIES, 0.0) for line in listed.values()),
    )


def lead_passer(listed: Mapping[int, Listed]) -> int | None:
    """The club's passer: the line with the most pass attempts."""
    passers = {
        player: line.stats[ATTEMPTS]
        for player, line in listed.items()
        if line.stats.get(ATTEMPTS, 0.0) > 0
    }
    return max(passers, key=lambda player: passers[player], default=None)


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
    lead = lead_passer(listed)
    passer = {} if lead is None else listed[lead].stats
    fallback = DesignedRushes(
        base=sum(others) / CARRY_BASE_FALLBACK, scrambles=None, designed=None
    )
    if len(others) < 2:
        return fallback
    dropbacks = passer.get(ATTEMPTS, 0.0) + passer.get(SACKS, 0.0)
    passer_carries = passer.get(CARRIES, 0.0)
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


def _kept(last: ClubWeek, coming: ClubWeek, rushes: DesignedRushes) -> float | None:
    """The passer's designed share from the last game's lines where the same
    passer leads the coming week's, which ESPN keeps unless it retypes it."""
    passer = lead_passer(last.listed)
    return (
        rushes.designed
        if passer is not None and passer == lead_passer(coming.listed)
        else None
    )


def _passing(last: ClubWeek, coming: ClubWeek) -> Totals:
    """The coming week's passing, or the last game's where the coming week
    shows no passer line."""
    passing = totals(coming.listed)
    return passing if passing.attempts > 0 else totals(last.listed)


def _this_week(named: int, last: ClubWeek, coming: ClubWeek) -> Mapping[int, float]:
    """His line for the coming week, or for the last game where ESPN does not
    project him this week."""
    for week in (coming, last):
        if named in week.listed:
            return week.listed[named].stats
    return {}


def _passers(named: int, coming: ClubWeek) -> dict[int, float]:
    """The coming week's carries of every club-mate who passes, which count
    as his own rather than as a share; a promoted player's own carries come
    from his share whatever else he does."""
    return {
        player: line.stats.get(CARRIES, 0.0)
        for player, line in coming.listed.items()
        if line.stats.get(ATTEMPTS, 0.0) > 0 and player != named
    }


LEFTOVER = -1
"""The part of the starter's share the promoted player does not take, which
goes to no one in particular."""


def _project(
    named: int,
    *,
    targets: Mapping[int, float],
    carries: Mapping[int, float],
    rates: Mapping[int, _Rates],
    passing: Totals,
    rushing_tds: float,
) -> dict[int, float]:
    """`named`'s receiving and rushing for the coming week: the club's passing
    split by every receiver's targets times his rates, and its rushing
    touchdowns by every carrier's carries times his weight."""
    caught = gained = scoring = 0.0
    for player, volume in targets.items():
        found = rates[player]
        caught += volume * (found.catch or 0.0)
        gained += volume * _per_target(found, volume)
        scoring += volume * (found.tds_per_target or 0.0)
    weighted = sum(
        volume * (rates[player].tds_per_carry or 0.0)
        for player, volume in carries.items()
    )
    mine = rates[named]
    own_targets, own_carries = targets.get(named, 0.0), carries.get(named, 0.0)
    return {
        TARGETS: own_targets,
        RECEPTIONS: passing.completions * own_targets * (mine.catch or 0.0) / caught
        if caught > 0
        else 0.0,
        RECEIVING_YARDS: passing.passing_yards
        * own_targets
        * _per_target(mine, own_targets)
        / gained
        if gained > 0
        else 0.0,
        RECEIVING_TDS: passing.passing_tds
        * own_targets
        * (mine.tds_per_target or 0.0)
        / scoring
        if scoring > 0
        else 0.0,
        CARRIES: own_carries,
        RUSHING_YARDS: own_carries * (mine.yards_per_carry or 0.0),
        RUSHING_TDS: rushing_tds * own_carries * (mine.tds_per_carry or 0.0) / weighted
        if weighted > 0
        else 0.0,
    }


def _complete(
    rebuilt: dict[int, float],
    *,
    named: int,
    position: Position,
    per_touch: Mapping[int, float],
    last: ClubWeek,
    coming: ClubWeek,
    ratios: Mapping[int, Listed],
    ratio_from: Sequence[int],
) -> dict[int, float]:
    """A skill player's line from his receiving and rushing: two-point
    conversions at the club's ratios, fumbles at his rates in `per_touch`,
    and what a ruling leaves as it was from his line this week."""
    this_week = _this_week(named, last, coming)
    rebuilt[RUSHING_TWO_POINT] = rebuilt[RUSHING_TDS] * club_ratio(
        ratios, ratio_from, RUSHING_TWO_POINT, RUSHING_TDS
    )
    rebuilt[RECEIVING_TWO_POINT] = rebuilt[RECEIVING_TDS] * club_ratio(
        ratios, ratio_from, RECEIVING_TWO_POINT, RECEIVING_TDS
    )
    rebuilt.update(_fumbles(per_touch, position, rebuilt[CARRIES], rebuilt[RECEPTIONS]))
    rebuilt.update({stat: this_week[stat] for stat in UNMOVED if this_week.get(stat)})
    games = coming.listed[named].stats.get(GAMES) if named in coming.listed else None
    return finish(rebuilt, games)


def finish(rebuilt: dict[int, float], games: float | None) -> dict[int, float]:
    """A rebuilt line with the totals ESPN sums on every line, his games, and
    the stats it derives from the line."""
    rebuilt[TWO_POINT] = (
        rebuilt.get(PASSING_TWO_POINT, 0.0)
        + rebuilt.get(RUSHING_TWO_POINT, 0.0)
        + rebuilt.get(RECEIVING_TWO_POINT, 0.0)
    )
    rebuilt[TURNOVERS] = rebuilt.get(FUMBLES_LOST, 0.0) + rebuilt.get(
        INTERCEPTIONS, 0.0
    )
    if games is not None:
        rebuilt[GAMES] = games
    derive(rebuilt)
    return rebuilt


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


def _tables(listed: Mapping[int, Listed]) -> tuple[dict[int, float], dict[int, float]]:
    """The club's target and carry shares from one week's lines, in percent:
    targets over every listed target, carries over the designed rushes for
    every carrier who does not pass."""
    listed_targets = sum(line.stats.get(TARGETS, 0.0) for line in listed.values())
    base = designed_rushes(listed).base
    return (
        {
            player: 100 * line.stats[TARGETS] / listed_targets
            for player, line in listed.items()
            if line.stats.get(TARGETS, 0.0) > 0
        },
        {
            player: 100 * line.stats[CARRIES] / base
            for player, line in listed.items()
            if line.stats.get(CARRIES, 0.0) > 0 and line.stats.get(ATTEMPTS, 0.0) <= 0
        },
    )


def promoted_line(
    position: Position,
    *,
    starter: int,
    named: int,
    last: ClubWeek,
    game: Mapping[int, Played],
    coming: ClubWeek,
) -> dict[int, float] | Unbuilt:
    """The coming week's line ESPN can be expected to give `named` once it
    rules out `starter`, a running back, receiver or tight end at `position`,
    from the club's lines for its last game, that game's box score and the
    club's lines for the coming week as ESPN shows them before the ruling."""
    last_passers = [
        player
        for player, line in last.listed.items()
        if line.stats.get(ATTEMPTS, 0.0) > 0
    ]
    if not last_passers:
        return Unbuilt.NO_PASSER_LINE
    targets_stand_in, carries_stand_in = STAND_INS[position]
    rates = {player: _rates(line) for player, line in last.listed.items()}
    target_shares, carry_shares = _tables(last.listed)
    target_base = sum(line.stats.get(TARGETS, 0.0) for line in coming.listed.values())
    rush_base = designed_rushes(
        coming.listed, designed=_kept(last, coming, designed_rushes(last.listed))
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
    own = rates.get(named)
    borrowed = _borrowed(rates, own_position, starter, named)
    mine = {
        name: borrowed[name]
        if own is None or getattr(own, name) is None
        else float(getattr(own, name))
        for name in _RATE_WEIGHTS
    }
    starter_position = rates[starter].position if starter in rates else own_position
    fellows = [
        found
        for player, found in rates.items()
        if found.position is starter_position and player != starter
    ]
    left = {
        name: mine[name] if (rate := _pooled(fellows, name)) is None else rate
        for name in _RATE_WEIGHTS
    }
    left_targets = target_shares.get(starter, 0.0) - (
        own_targets - target_shares.get(named, 0.0)
    )
    left_carries = carry_shares.get(starter, 0.0) - (
        own_carries - carry_shares.get(named, 0.0)
    )
    defence = _defence_move(last, coming, game, (named, starter))
    rates[named] = _Rates(
        position=own_position,
        targets=0.0 if own is None else own.targets,
        carries=0.0 if own is None else own.carries,
        catch=mine["catch"],
        yards_per_target=mine["yards_per_target"],
        tds_per_target=mine["tds_per_target"],
        yards_per_carry=mine["yards_per_carry"] + defence,
        tds_per_carry=mine["tds_per_carry"],
    )
    rates[LEFTOVER] = _Rates(
        position=starter_position,
        targets=left_targets / 100 * target_base,
        carries=0.0,
        catch=left["catch"],
        yards_per_target=left["yards_per_target"],
        tds_per_target=left["tds_per_target"],
        yards_per_carry=left["yards_per_carry"],
        tds_per_carry=left["tds_per_carry"],
    )
    coming_passers = _passers(named, coming)
    passer_weight = _pooled((rates[passer] for passer in last_passers), "tds_per_carry")
    for passer in coming_passers:
        if passer not in rates or rates[passer].tds_per_carry is None:
            rates[passer] = replace(
                rates.get(passer) or rates[LEFTOVER], tds_per_carry=passer_weight
            )

    shares = {
        player: share
        for player, share in target_shares.items()
        if player not in (named, starter)
    }
    shares.update({named: own_targets, LEFTOVER: left_targets})
    rushes = {
        player: share
        for player, share in carry_shares.items()
        if player not in (named, starter) and player not in coming_passers
    }
    rushes.update({named: own_carries, LEFTOVER: left_carries})
    passing = _passing(last, coming)
    rebuilt = _project(
        named,
        targets={player: share / 100 * target_base for player, share in shares.items()},
        carries={
            **{player: share / 100 * rush_base for player, share in rushes.items()},
            **coming_passers,
        },
        rates=rates,
        passing=passing,
        rushing_tds=_rushing_tds(last, coming, passing.passing_tds),
    )
    return _complete(
        rebuilt,
        named=named,
        position=own_position,
        per_touch=last.listed[named].stats if named in last.listed else {},
        last=last,
        coming=coming,
        ratios=last.listed,
        ratio_from=(starter, named),
    )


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
    then = totals(last.listed)
    if last.points_allowed is not None and coming.points_allowed is not None:
        moved = (coming.points_allowed - last.points_allowed) / POINTS_ALLOWED_PER_TD
        return max(then.tds + moved - passing_tds, 0.0)
    return (
        passing_tds * then.rushing_tds / then.passing_tds
        if then.passing_tds > 0
        else then.rushing_tds
    )


def club_ratio(
    listed: Mapping[int, Listed],
    players: Iterable[int],
    numerator: int,
    denominator: int,
) -> float:
    """One of the ratios ESPN holds once per club and week, such as two-point
    conversions per rushing touchdown, read off the first of `players` whose
    line carries it."""
    for player in players:
        line = listed.get(player)
        if line is not None and line.stats.get(denominator, 0.0) > 1e-9:
            return line.stats.get(numerator, 0.0) / line.stats[denominator]
    return 0.0


def fumbles(
    *,
    dropbacks: float,
    carries: float,
    receptions: float,
    per_dropback: float,
    per_carry: float,
    per_catch: float,
    tds_per_fumble: float,
) -> dict[int, float]:
    """Fumbles at his rates per dropback, carry and reception, the share of
    each kind ESPN has him lose, and the touchdowns it scores off them."""
    dropback = per_dropback * dropbacks
    rushing, receiving = per_carry * carries, per_catch * receptions
    line = {
        RUSHING_FUMBLES: rushing,
        RECEIVING_FUMBLES: receiving,
        RUSHING_FUMBLES_LOST: LOST_PER_RUSHING_FUMBLE * rushing,
        RECEIVING_FUMBLES_LOST: LOST_PER_RECEIVING_FUMBLE * receiving,
    }
    if dropbacks > 0:
        line[DROPBACK_FUMBLES] = dropback
        line[DROPBACK_FUMBLES_LOST] = LOST_PER_DROPBACK_FUMBLE * dropback
    line[FUMBLES] = dropback + rushing + receiving
    line[FUMBLES_LOST] = (
        LOST_PER_DROPBACK_FUMBLE * dropback
        + line[RUSHING_FUMBLES_LOST]
        + line[RECEIVING_FUMBLES_LOST]
    )
    line[FUMBLE_TDS] = tds_per_fumble * line[FUMBLES]
    return line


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
    return fumbles(
        dropbacks=0.0,
        carries=carries,
        receptions=receptions,
        per_dropback=0.0,
        per_carry=block.get(RUSHING_FUMBLES, 0.0) / rushes if rushes > 0 else default,
        per_catch=block.get(RECEIVING_FUMBLES, 0.0) / catches
        if catches > 0
        else default,
        tds_per_fumble=block.get(FUMBLE_TDS, 0.0) / block[FUMBLES]
        if block.get(FUMBLES, 0.0) > 0
        else FUMBLE_TDS_PER_FUMBLE,
    )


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


def _carried(player: int, last: ClubWeek, coming: ClubWeek, defence: float) -> _Rates:
    """His rates as the coming week stands, rate for rate: from his coming
    line where it shows the rate, or else from his last line, his yards per
    carry moved by `defence` and every other rate as his club-mates' moved."""
    now = _rates(coming.listed[player]) if player in coming.listed else None
    then = _rates(last.listed[player])
    pairs = [
        (_rates(line), _rates(coming.listed[mate]))
        for mate, line in last.listed.items()
        if mate in coming.listed and mate != player
    ]
    found: dict[str, float | None] = {}
    for name in _RATE_WEIGHTS:
        rate = None if now is None else getattr(now, name)
        earlier = getattr(then, name)
        if rate is None and earlier is not None:
            if name == "yards_per_carry":
                rate = earlier + defence
            else:
                factors = [
                    getattr(after, name) / getattr(before, name)
                    for before, after in pairs
                    if getattr(before, name) and getattr(after, name) is not None
                ]
                rate = earlier * (statistics.median(factors) if factors else 1.0)
        found[name] = rate
    read_at = now if now is not None and now.yards_per_target is not None else then
    return _Rates(
        position=then.position,
        targets=read_at.targets,
        carries=then.carries,
        catch=found["catch"],
        yards_per_target=found["yards_per_target"],
        tds_per_target=found["tds_per_target"],
        yards_per_carry=found["yards_per_carry"],
        tds_per_carry=found["tds_per_carry"],
    )


def later_line(
    *,
    named: int,
    last: ClubWeek,
    game: Mapping[int, Played],
    coming: ClubWeek,
) -> dict[int, float] | Unbuilt:
    """The coming week's line ESPN can be expected to give `named`, whom it
    promoted for the club's last game, once it rules the starter out again:
    the club's tables from that game's lines, each listed player's share
    stepped toward his share of the game, on the club's totals and every
    player's rates as ESPN shows them for the coming week before the ruling."""
    target_table, carry_table = _tables(last.listed)
    if named not in target_table and named not in carry_table:
        return Unbuilt.NO_SHARE
    game_targets = sum(played.targets for played in game.values())
    last_passer = lead_passer(last.listed)
    passers = {player for player, played in game.items() if played.attempts > 0}
    if last_passer is not None:
        passers.add(last_passer)
    game_carries = sum(
        played.carries for player, played in game.items() if player not in passers
    )
    listed_carries = sum(carry_table.values())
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
            CARRY_STEP
            * (100 * game[player].carries / game_carries * listed_carries / 100 - share)
            if player in game
            and game_carries > 0
            and last.listed[player].position is Position.RB
            else 0.0
        )
        for player, share in carry_table.items()
    }
    target_shares = _on_grid(targets_raw, 100.0, 1.0)
    carry_shares = _on_grid(carries_raw, listed_carries, 0.5)

    defence = _defence_move(last, coming, game, (named,))
    rates = {
        player: _carried(player, last, coming, defence)
        for player in {*target_shares, *carry_shares}
    }
    target_base = sum(line.stats.get(TARGETS, 0.0) for line in coming.listed.values())
    rush_base = designed_rushes(
        coming.listed, designed=_kept(last, coming, designed_rushes(last.listed))
    ).base
    coming_passers = _passers(named, coming)
    rates.update({player: _rates(coming.listed[player]) for player in coming_passers})
    rebuilt = _project(
        named,
        targets={
            player: share / 100 * target_base for player, share in target_shares.items()
        },
        carries={
            **{
                player: share / 100 * rush_base
                for player, share in carry_shares.items()
            },
            **coming_passers,
        },
        rates=rates,
        passing=_passing(last, coming),
        rushing_tds=totals(coming.listed).rushing_tds,
    )
    return _complete(
        rebuilt,
        named=named,
        position=rates[named].position,
        per_touch=_this_week(named, last, coming),
        last=last,
        coming=coming,
        ratios={**last.listed, **coming.listed},
        ratio_from=(named, *coming.listed),
    )
