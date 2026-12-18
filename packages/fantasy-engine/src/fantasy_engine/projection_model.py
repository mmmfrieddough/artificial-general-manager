"""The arithmetic behind ESPN's weekly projections, and its inversion.

project_week turns the inputs into every player's stat line and points for one
week. invert recovers the inputs from a snapshot of the published lines: the
constants of each unit (a club with one quarterback), defence, player and
kicker, the typed target and carry shares, and the club-week values no formula
was found for (pass attempts, sacks, interceptions, club passing yards, return
yards, stat 45, stat 210, the D/ST's per-play rates).

The lines identify only the sums QBcp + dC, y + dY, ypc + dR and a + m x D.
By default, dC, dY and dR are reported with median 0, D is pinned so that the
most club levels land on one-decimal values, and the yards scale is left at 1,
which the rescaling to the club total hides.
"""

import collections
import itertools
import math
import operator
import statistics
import sys
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from math import floor
from typing import Any, Literal, NotRequired, Required, TypedDict, cast

# Constants recovered from one season's lines. Plays per TD, the 2-point shares
# and the kicker distance shares and make-rate offsets can change before any
# season, and a later season's stats built on one that changed miss until it
# is re-read.
HOME = 0.13  # home term of the TD build, in units of the defence number
K_PLAYS = 0.4905945  # plays per projected TD
L_TD = {3: 1.0, 4: 0.827701367, 2: 0.305820815}  # club pass TDs in a TD rate
K_YD = {3: 1.0, 4: 0.4649401, 2: 0.6901426}  # own targets in yards per target
FIELD_GOAL_VENUE = 0.03  # a kicker's home attempts sit this far over his club's level
P2_PASS, P2_RUSH = 0.3243, 0.1922  # 2-point conversions per try
LOST = {65: 0.48, 66: 0.46, 67: 0.56}  # fumbles lost per fumble, by kind
FUM_TD = 0.0044  # stat 63 per fumble
SACK_YARDS = 6.5
FR_PER_FF = 0.65  # fumbles recovered per forced fumble
P56 = (0.0006144058496, -4.172442101e-05, 1.9377817e-06, -1.156607727e-08)
R57 = 3.0 / 97.0
P17 = (0.001623190648, -1.585779208e-05, 5.173408199e-08)
R18 = 119.0 / 881.0
P15 = (0.004058196642, 9.209816477e-05, 2.933830576e-06)
R_LONG = 0.6535  # stat 16 / 15 and stat 46 / 45
P213 = (0.227932975, 0.027576078, 0.408915593, -0.067630011)
P211 = (0.26068828, 0.0234435, 0.4225055403, -0.2332760654)
P212 = (0.12188175, 0.06075319, 0.03376532, 0.74550182)
P35 = (0.001833905229, 0.000016962086)
R36 = 0.7
P37 = (-7.39552e-06, 4.38678583e-05)
R38 = 33.0 / 967.0
K_SHARE = (0.238, 0.272, 0.490)  # field-goal attempts: 50+, 40 to 49, under 40
K_DROP = (0.267, 0.156, 0.003)  # make rate = skill - drop
K_CAP_SHORT, K_CAP_XP = 0.99, 0.98
K_YARDS = (54.0, 45.0, 30.0)
PB = (89, 90, 91, 92, 121, 122, 123, 124, 125)  # points-allowed bands
YB = (128, 129, 130, 131, 132, 133, 134, 135, 136)  # yards-allowed bands
P_MID = (0.01, 0.045, 0.165, 0.16, 0.145, 0.22, 0.165, 0.08, 0.01)
P_STEP = (0.00055, 0.0025, 0.007, 0.004, 0.0, -0.0035, -0.0055, -0.0045, -0.00065)
Y_MID = (0.0, 0.025, 0.22, 0.215, 0.235, 0.17, 0.09, 0.035, 0.01)
Y_STEP = (0.0, 0.0015, 0.01, 0.0035, -0.002, -0.0055, -0.005, -0.002, -0.00065)
# The scoring of ESPN's PPR league template, whose lines these are.
PA_PTS = dict(zip(PB, (5, 4, 3, 1, 0, 0, -1, -3, -5)))
YA_PTS = dict(zip(YB, (5, 3, 2, 0, -1, -3, -5, -6, -7)))
# (stat, divisor) of the floor counters on passing, receiving and rushing yards.
PASS_FLOORS = ((5, 5), (6, 10), (7, 20), (8, 25), (9, 50), (10, 100))
REC_FLOORS = ((47, 5), (48, 10), (49, 20), (50, 25), (51, 50))
RUSH_FLOORS = ((27, 5), (28, 10), (29, 20), (30, 25), (31, 50))
TWO_POINT = (19, 26, 44, 62)  # passing, rushing, receiving, total

DST_BASE = -16000  # a D/ST's player id is this minus its club's id
QB, RB, WR, TE, K, DST = 1, 2, 3, 4, 5, 16

type Stats = dict[int, float]
"""A stat line, {stat id: value}."""

type State = dict[tuple[int, int], tuple[float, int | None, Stats, float]]
"""Every live line at one moment: {(player id, week): (points, club, stats,
seen at)}."""

type StoredLine = tuple[
    int, int, int | None, float | None, int | None, dict[str, float]
]
"""(player id, week, stat source, points, club, {stat id: value})."""


class Team(TypedDict):
    abbrev: str
    games: dict[str, list[tuple[float, int, int, bool]]]
    """{week: [(kickoff in milliseconds, home club, away club, at a neutral
    site)]}."""


class SeasonFile(TypedDict):
    """One season's players, stored weekly lines and clubs, keyed by id as
    text."""

    season: int
    players: dict[str, tuple[str, int]]  # (name, position id)
    rows: list[StoredLine]
    teams: dict[str, Team]


Unit = TypedDict(
    "Unit",
    {
        "weeks_fit": Required[int],
        "a": float | None,
        "m": float | None,
        "s": float,
        "tau": float,
        "qbcp": float,
        "try": float,
        "rho": float,
        "P": float,
        "carry_free": bool,
        "catch_res": float,
        "td_res": float,
        "yards_res": float,
    },
    total=False,
)
"""A club with one quarterback. a and m are None for a unit seen in one week,
whose club-weeks carry their TDs as td_free, and a unit with no fit week has
only weeks_fit."""


class Defence(TypedDict, total=False):
    D: float
    dC: float
    dY: float
    dR: float


class Receiver(TypedDict):
    """Catch base u and exemption z, TD base a, and yards base y, None where
    the yards solve had no row for him."""

    u: float
    z: float
    a: float
    y: float | None


class Kicker(TypedDict):
    """Skill q and field-goal attempts at home and away, None where no fit
    week showed the venue."""

    q: float
    home: float | None
    away: float | None


ClubWeek = TypedDict(
    "ClubWeek",
    {
        "qb": int,
        "opp": int,
        "h": int,
        "att": float,
        "sacks": float,
        "int": float,
        "pass_yards": float,
        "td_free": NotRequired[float],
        "td_adj": NotRequired[float],
        "tshare": dict[int, float],
        "P_week": NotRequired[float],
        "cshare": dict[int, float],
        "qshare": float,
        "ret": dict[int, tuple[float, float]],
        "s45": dict[int, float],
        "games": dict[int, float | None],
        "kicker": int | None,
        "fga_week": NotRequired[float],
        "twopt_blank": bool,
        "own_dst_td_line": NotRequired[float],
    },
)
"""One club-week's typed and unexplained inputs. Shares are in percent and
returns are {player: (kick return yards, punt return yards)}. td_free replaces
the TD form and P_week the unit's play base; kicker None leaves the kicker and
the opposing D/ST unbuilt."""


class DstRates(TypedDict):
    """A D/ST's rates per play of the opposing offence (ff, pd and tfl per
    tackle) and the return totals, stats 101, 102, 114 and 115, that no listed
    player carries."""

    t: float
    ff: float
    pd: float
    tfl: float
    blk: float
    saf: float
    s93: float
    s103: float
    s104: float
    games: NotRequired[float | None]
    unlisted_ret: list[float]


class Group(TypedDict):
    lines: list[tuple[int, Stats, float, float]]  # (player id, stats, seen, points)
    dst: tuple[Stats, float, float] | None  # (stats, seen, points)


class Attempt(TypedDict):
    qb: int
    q: Stats
    recs: list[tuple[int, Stats]]
    cars: list[tuple[int, Stats]]
    kicker: tuple[int, Stats] | None
    lines: list[tuple[int, Stats, float]]


Row = TypedDict(
    "Row",
    {
        "qb": int,
        "q": Stats,
        "recs": list[tuple[int, Stats]],
        "cars": list[tuple[int, Stats]],
        "kicker": tuple[int, Stats] | None,
        "lines": list[tuple[int, Stats, float]],
        "club": int,
        "week": int,
        "opp": int,
        "h": int,
        "own_dst": Stats | None,
        "own_dst_pts": float | None,
        "opp_dst": Stats | None,
        "att": float,
        "sacks": float,
        "int": float,
        "pass_yards": float,
        "ptd": float,
        "rtd": float,
        "td": float,
        "listed_plays": float,
    },
)
"""A clean club-week as its lines show it."""


class ClubCore(TypedDict):
    td: float
    ptd: float
    rtd: float
    car: dict[int, float]
    listed_plays: float


class ClubTotals(TypedDict):
    td: float
    pass_yards: float
    rush_yards: float
    sacks: float
    ints: float
    plays: float
    fg: float | None
    xp: float | None
    p2: float
    ret_td: float


class Inputs(TypedDict):
    """What project_week reads."""

    units: dict[tuple[int, int], Unit]  # (club, quarterback)
    defs: dict[int, Defence]
    rec: dict[tuple[int, int, int], Receiver]  # (club, quarterback, player)
    ypc: dict[int, float]  # yards per carry before the defence's dR
    rw: dict[tuple[int, int, int], float]  # rushing TD weight
    phi: dict[int, float]  # fumbles per touch
    kret: dict[int, float]  # TDs per kick return yard
    pret: dict[int, float]  # TDs per punt return yard
    kickers: dict[tuple[int, int], Kicker]  # (club, kicker)
    cw: dict[tuple[int, int], ClubWeek]  # (club, week)
    dst: dict[tuple[int, int], DstRates]  # (the D/ST's club, week)
    # {week: {club: (points allowed, yards allowed)}} as its D/ST line lists them
    dst_line_rank: dict[int, dict[int, tuple[float, float]]]


@dataclass(frozen=True, slots=True)
class TouchdownInputs:
    """Touchdown inputs read some other way than from the lines being
    inverted."""

    levels: Mapping[int, float]
    """By club, its touchdown level."""

    multipliers: Mapping[int, float]
    """By club, its drive multiplier."""

    numbers: Mapping[int, float]
    """By defence, its touchdown number."""


class Inversion(Inputs):
    rows: dict[tuple[int, int], Row]  # (club, week)
    # (club, quarterback, receiver) seen in fewer than two fit weeks, or in a unit
    # with fewer than three
    thin: set[tuple[int, int, int]]
    notes: collections.Counter[str]
    resid: dict[str, float | tuple[float, float, float]]


class Season:
    """Players and the schedule of one season."""

    def __init__(self, data: SeasonFile) -> None:
        self.year = data["season"]
        self.rows = data["rows"]
        players = {int(k): v for k, v in data["players"].items()}
        self.positions = {k: v[1] for k, v in players.items()}
        self.names = {k: v[0] for k, v in players.items()}
        self.abbrev = {int(k): v["abbrev"] for k, v in data["teams"].items()}
        # (club, week) -> (opponent, +1 home or -1 away by the schedule, kickoff)
        self.game: dict[tuple[int, int], tuple[int, int, float]] = {}
        self.neutral: set[tuple[int, int]] = set()
        for key, team in data["teams"].items():
            club = int(key)
            for week_key, games in team["games"].items():
                for kickoff, home, away, neutral in games:
                    opponent, side = (away, 1) if home == club else (home, -1)
                    self.game[(club, int(week_key))] = (
                        opponent,
                        side,
                        kickoff / 1000.0,
                    )
                    if neutral:
                        self.neutral.add((club, int(week_key)))
        self.clubs = sorted({club for club, week in self.game})
        self.kickoffs: dict[int, tuple[float, float]] = {}  # week -> (first, last)
        for (club, week), (opponent, side, kickoff) in self.game.items():
            first, last = self.kickoffs.get(week, (9e18, 0.0))
            self.kickoffs[week] = (min(first, kickoff), max(last, kickoff))
        self.last_week = max(self.kickoffs)

    def pos(self, pid: int) -> int:
        return DST if pid < DST_BASE else self.positions.get(pid, 0)

    def name(self, pid: int) -> str:
        if pid < DST_BASE:
            return self.abbrev.get(DST_BASE - pid, "?") + " D/ST"
        return self.names.get(pid, str(pid))

    def site(self, club: int, week: int) -> int:
        """+1 home, -1 away, 0 at a neutral site."""
        return 0 if (club, week) in self.neutral else self.game[(club, week)][1]

    def later_weeks(self, t: float) -> list[int]:
        """Weeks whose first kickoff is after t."""
        return [w for w in sorted(self.kickoffs) if self.kickoffs[w][0] > t]

    def week_in_progress(self, t: float) -> int:
        """The latest week whose first game had kicked off by t (0 before week 1)."""
        started = [w for w in self.kickoffs if self.kickoffs[w][0] <= t]
        return max(started, default=0)


def fl(x: float, d: float) -> float:
    return float(floor(x / d + 1e-9))


def ratio(numerator: float, denominator: float) -> float:
    """numerator / denominator, and 0 where the denominator is 0."""
    return numerator / denominator if denominator else 0.0


def poly(coefficients: Sequence[float], x: float) -> float:
    """Powers 1, 2, ... of x, with no constant term."""
    return sum(c * x ** (k + 1) for k, c in enumerate(coefficients))


# The model: one line at a time.
def receiving_derived(st: Stats, games: float | None) -> None:
    y, rec, td = st[42], st[53], st[43]
    st[60] = ratio(y, rec)
    if games is not None:
        st[61] = y / games
    st[213] = P213[0] * rec + P213[1] * y + P213[2] * td + P213[3]
    st[56] = poly(P56, y)
    st[57] = R57 * st[56]
    for k, d in REC_FLOORS:
        st[k] = fl(y, d)


def passing_derived(st: Stats, games: float | None) -> None:
    att, cmp_, y, td = st[0], st[1], st[3], st[4]
    st[2] = att - cmp_
    st[21] = cmp_ / att
    if games is not None:
        st[22] = y / games
    st[211] = P211[0] * cmp_ + P211[1] * y + P211[2] * td + P211[3]
    st[15] = P15[0] + P15[1] * y + P15[2] * y * y
    st[16] = R_LONG * st[15]
    st[17] = poly(P17, y)
    st[18] = R18 * st[17]
    for k, d in PASS_FLOORS:
        st[k] = fl(y, d)
    st[11] = fl(cmp_, 5)
    st[12] = fl(cmp_, 10)


def rushing_derived(st: Stats, games: float | None) -> None:
    c, y, td = st[23], st[24], st[25]
    for k, d in RUSH_FLOORS:
        st[k] = fl(y, d)
    st[33] = fl(c, 5)
    st[34] = fl(c, 10)
    st[35] = P35[0] * c + P35[1] * c * c
    st[36] = R36 * st[35]
    st[37] = P37[0] * y + P37[1] * y * y
    st[38] = R38 * st[37]
    st[39] = ratio(y, c)
    if games is not None:
        st[40] = y / games
    st[212] = P212[0] + P212[1] * c + P212[2] * y + P212[3] * td


def fumbles(st: Stats, phi: float) -> None:
    f65 = phi * (st.get(0, 0.0) + st.get(64, 0.0)) if 0 in st else None
    f66 = phi * st[23] if 23 in st else None
    f67 = phi * st[53] if 53 in st else None
    tot = lost = 0.0
    for k, v in ((65, f65), (66, f66), (67, f67)):
        if v is None:
            continue
        st[k] = v
        st[k + 4] = LOST[k] * v
        tot += v
        lost += LOST[k] * v
    st[68] = tot
    st[72] = lost
    st[73] = lost + st.get(20, 0.0)
    st[63] = FUM_TD * tot


def kicker_line(fga: float, q: float, xpa: float) -> Stats:
    s: Stats = {}
    rates = (q - K_DROP[0], q - K_DROP[1], min(q - K_DROP[2], K_CAP_SHORT))
    distances = ((74, 75, 76), (77, 78, 79), (80, 81, 82))
    for (m, a, x), share, r in zip(distances, K_SHARE, rates):
        s[a] = share * fga
        s[m] = s[a] * r
        s[x] = s[a] - s[m]
    s[83] = s[74] + s[77] + s[80]
    s[84] = fga
    s[85] = fga - s[83]
    s[87] = xpa
    s[86] = xpa * min(q, K_CAP_XP)
    s[88] = s[87] - s[86]
    s[198], s[199], s[200] = s[74], s[75], s[76]
    s[214] = K_YARDS[0] * s[74] + K_YARDS[1] * s[77] + K_YARDS[2] * s[80]
    s[215] = K_YARDS[0] * s[76] + K_YARDS[1] * s[79] + K_YARDS[2] * s[82]
    s[216] = s[214] + s[215]
    return s


def rank_row(p: int) -> int:
    return p - 16 if p <= 16 else p - 17  # ranks 16 and 17 share the middle row


def band_row(mid: Sequence[float], step: Sequence[float], k: int) -> list[float]:
    raw = [a + k * b for a, b in zip(mid, step)]
    s = sum(raw)
    return [v / s for v in raw]


def skill_points(st: Mapping[int, float]) -> float:
    g = st.get
    return (
        0.04 * g(3, 0)
        + 4 * g(4, 0)
        - 2 * g(20, 0)
        + 2 * g(19, 0)
        + 0.1 * g(24, 0)
        + 6 * g(25, 0)
        + 2 * g(26, 0)
        + 0.1 * g(42, 0)
        + 6 * g(43, 0)
        + 2 * g(44, 0)
        + g(53, 0)
        - 2 * g(72, 0)
        + 6 * (g(63, 0) + g(93, 0) + g(101, 0) + g(102, 0) + g(103, 0) + g(104, 0))
    )


def kicker_points(st: Mapping[int, float]) -> float:
    g = st.get
    return 5 * g(74, 0) + 4 * g(77, 0) + 3 * g(80, 0) + g(86, 0) - g(85, 0)


def dst_points(st: Mapping[int, float]) -> float:
    g = st.get
    return (
        g(99, 0)
        + 2 * (g(95, 0) + g(96, 0) + g(97, 0) + g(98, 0))
        + 6 * g(105, 0)
        + sum(v * g(k, 0) for k, v in PA_PTS.items())
        + sum(v * g(k, 0) for k, v in YA_PTS.items())
    )


# The model: one week.
def club_volume(u: Unit, D: float, cw: ClubWeek) -> tuple[float, float, float]:
    """A club-week's TDs (taken as given, or the TD form a + m (D + HOME h)
    with any game-level edit), its scrambles and its designed rushes."""
    if "td_free" in cw:
        td = cw["td_free"]
    else:
        assert u["a"] is not None and u["m"] is not None
        td = u["a"] + u["m"] * (D + HOME * cw["h"]) + cw.get("td_adj", 0.0)
    att, sk = cw["att"], cw["sacks"]
    scr = u["rho"] / (1.0 - u["rho"]) * (att + sk)  # rho scrambles per dropback
    return td, scr, cw.get("P_week", u["P"]) + K_PLAYS * td - att - sk - scr


def club_core(inp: Inputs, c: int, w: int) -> ClubCore:
    """Volume and scoring of one club-week."""
    cw = inp["cw"][(c, w)]
    u = inp["units"][(c, cw["qb"])]
    td, scr, base = club_volume(u, inp["defs"][cw["opp"]]["D"], cw)
    ptd = u["s"] * td
    rtd = td - ptd
    car = {p: sh / 100.0 * base for p, sh in cw["cshare"].items()}
    car[cw["qb"]] = cw["qshare"] / 100.0 * base + scr
    listed = cw["att"] + cw["sacks"] + sum(car.values())
    return {"td": td, "ptd": ptd, "rtd": rtd, "car": car, "listed_plays": listed}


def return_totals(
    inp: Inputs, returns: Mapping[int, tuple[float, float]]
) -> list[float]:
    """Stats 101, 102, 114 and 115 of a club from {player: (kick return yards,
    punt return yards)}."""
    ret = [0.0, 0.0, 0.0, 0.0]
    for p, (kr, pr) in returns.items():
        ret[0] += inp["kret"].get(p, 0.0) * kr
        ret[1] += inp["pret"].get(p, 0.0) * pr
        ret[2] += kr
        ret[3] += pr
    return ret


def venue_attempts(kin: Kicker, h: int) -> float | None:
    """A kicker's field-goal attempts at home, away, or at a neutral site the
    mean of the two; None where a value it needs is unseen."""
    if h > 0:
        return kin["home"]
    if h < 0:
        return kin["away"]
    if kin["home"] is None or kin["away"] is None:
        return None
    return 0.5 * (kin["home"] + kin["away"])


def project_week(
    season: Season, inp: Inputs, week: int
) -> dict[int, tuple[Stats, float]]:
    """Every line of one week: {player id: (stats, points)}."""
    pos = season.pos
    cws = {c: inp["cw"][(c, week)] for c in season.clubs if (c, week) in inp["cw"]}
    core = {c: club_core(inp, c, week) for c in cws}
    out: dict[int, tuple[Stats, float]] = {}
    tot: dict[int, ClubTotals] = {}
    # A club's own D/ST TDs: defensive ones scale with the opponent's plays,
    # return ones come from the club's returners.
    dtd: dict[int, float] = {}
    dret: dict[int, list[float]] = {}
    for c, cw in cws.items():
        dd = inp["dst"].get((c, week))
        o = cw["opp"]
        ret = return_totals(inp, cw["ret"])
        if dd is not None:
            ret = [a + b for a, b in zip(ret, dd["unlisted_ret"])]
        dret[c] = ret
        if dd is not None and o in core:
            rate = dd["s93"] + dd["s103"] + dd["s104"]
            dtd[c] = rate * core[o]["listed_plays"] + ret[0] + ret[1]
        else:
            # No D/ST inputs, or the opponent is not modelled: read from the line.
            dtd[c] = cw.get("own_dst_td_line", 0.0)
    for c, cw in cws.items():
        k = core[c]
        u = inp["units"][(c, cw["qb"])]
        d = inp["defs"][cw["opp"]]
        qb = cw["qb"]
        att, sk = cw["att"], cw["sacks"]
        tries = u["try"] * (k["td"] + dtd[c])
        p2, r2 = P2_PASS * tries, P2_RUSH * tries
        lines: collections.defaultdict[int, Stats] = collections.defaultdict(dict)
        # Passing game.
        rate = u["qbcp"] + d["dC"]
        comp = att * rate
        T = {p: sh / 100.0 * u["tau"] * att for p, sh in cw["tshare"].items()}
        R = {p: inp["rec"][(c, qb, p)] for p in T}
        raw = {p: T[p] * (R[p]["u"] + R[p]["z"] * rate) for p in T}
        sr = sum(raw.values())
        ry: dict[int, float] = {}
        for p, targets in T.items():
            y = R[p]["y"]
            assert y is not None
            ry[p] = targets * (y + d["dY"] + K_YD[pos(p)] * targets)
        sy = sum(ry.values())
        wt = {p: T[p] * (R[p]["a"] + L_TD[pos(p)] * k["ptd"]) for p in T}
        sw = sum(wt.values())
        for p, targets in T.items():
            st = lines[p]
            st[58] = targets
            st[53] = raw[p] * comp / sr
            st[42] = cw["pass_yards"] * ry[p] / sy
            st[43] = ratio(k["ptd"] * wt[p], sw)
            st[44] = ratio(p2 * st[43], k["ptd"])
            receiving_derived(st, cw["games"].get(p))
            if p in cw["s45"]:
                st[45] = cw["s45"][p]
                st[46] = R_LONG * st[45]
        q = lines[qb]
        q[0] = att
        q[1] = sum(lines[p][53] for p in T)
        q[3] = sum(lines[p][42] for p in T)
        q[4] = sum(lines[p][43] for p in T)
        q[20] = cw["int"]
        q[64] = sk
        q[19] = p2
        passing_derived(q, cw["games"].get(qb))
        # Running game.
        car = k["car"]
        weight = inp["rw"]
        wsum = sum(car[p] * weight.get((c, qb, p), 0.0) for p in car)
        for p in car:
            st = lines[p]
            st[23] = car[p]
            st[24] = car[p] * (inp["ypc"][p] + d["dR"])
            st[25] = ratio(k["rtd"] * car[p] * weight.get((c, qb, p), 0.0), wsum)
            st[26] = ratio(r2 * st[25], k["rtd"])
            rushing_derived(st, cw["games"].get(p))
        # Returns, fumbles, the 2-point total, points.
        for p, (kr, pr) in cw["ret"].items():
            st = lines[p]
            if kr:
                st[114] = kr
                st[101] = inp["kret"].get(p, 0.0) * kr
                st[116] = fl(kr, 10)
                st[117] = fl(kr, 25)
            if pr:
                st[115] = pr
                st[102] = inp["pret"].get(p, 0.0) * pr
                st[118] = fl(pr, 10)
                st[119] = fl(pr, 25)
        for p, st in lines.items():
            if p in inp["phi"] and (23 in st or 53 in st or 0 in st):
                fumbles(st, inp["phi"][p])
            if 19 in st or 26 in st or 44 in st:
                st[62] = st.get(19, 0.0) + st.get(26, 0.0) + st.get(44, 0.0)
            if cw["twopt_blank"]:
                for sid in TWO_POINT:
                    st.pop(sid, None)
            games = cw["games"].get(p)
            if games is not None:
                st[210] = games
            out[p] = (st, skill_points(st))
        # Kicker.
        kk = cw["kicker"]
        if kk is not None:
            kin = inp["kickers"][(c, kk)]
            fga = cw.get("fga_week")
            if fga is None:
                fga = venue_attempts(kin, cw["h"])
            assert fga is not None
            ks = kicker_line(fga, kin["q"], (1.0 - u["try"]) * (k["td"] + dtd[c]))
            games = cw["games"].get(kk)
            if games is not None:
                ks[210] = games
            out[kk] = (ks, kicker_points(ks))
        tot[c] = {
            "td": k["td"],
            "pass_yards": q[3],
            "rush_yards": sum(lines[p][24] for p in car),
            "sacks": sk,
            "ints": cw["int"],
            "plays": k["listed_plays"],
            "fg": out[kk][0][83] if kk is not None else None,
            "xp": out[kk][0][86] if kk is not None else None,
            "p2": p2 + r2,
            "ret_td": dret[c][0] + dret[c][1],
        }
    # D/ST lines: identities of the opposing offence, then the rank table.
    dl: dict[int, Stats] = {}
    for c, cw in cws.items():
        dd = inp["dst"].get((c, week))
        o = cw["opp"]
        if dd is None or o not in tot:
            continue
        t = tot[o]
        if t["fg"] is None or t["xp"] is None:
            continue
        s: Stats = {}
        s[99] = t["sacks"]
        s[100] = 2 * t["sacks"]
        s[95] = t["ints"]
        s[127] = t["pass_yards"] + t["rush_yards"] - SACK_YARDS * t["sacks"]
        s[137] = s[127]
        s[120] = 6 * (t["td"] + t["ret_td"]) + 3 * t["fg"] + t["xp"] + 2 * t["p2"]
        s[126] = s[120]
        tk = dd["t"] * t["plays"]
        s[109] = tk
        s[110] = fl(tk, 3)
        s[111] = fl(tk, 5)
        s[106] = dd["ff"] * tk
        s[96] = FR_PER_FF * s[106]
        s[113] = dd["pd"] * tk
        s[112] = dd["tfl"] * tk - t["sacks"]
        rated: tuple[tuple[int, Literal["blk", "saf", "s93", "s103", "s104"]], ...]
        rated = ((97, "blk"), (98, "saf"), (93, "s93"), (103, "s103"), (104, "s104"))
        for sid, key in rated:
            s[sid] = dd[key] * t["plays"]
        s[94] = s[103] + s[104]
        r = dret[c]
        s[101], s[102], s[114], s[115] = r
        s[105] = s[93] + s[101] + s[102] + s[103] + s[104]
        s[116] = fl(r[2], 10)
        s[117] = fl(r[2], 25)
        s[118] = fl(r[3], 10)
        s[119] = fl(r[3], 25)
        games = dd.get("games")
        if games is not None:
            s[210] = games
        dl[c] = s
    # Rank among the defences that play this week; one whose opponent is not
    # modelled keeps its published values.
    pa = {c: s[120] for c, s in dl.items()}
    ya = {c: s[127] for c, s in dl.items()}
    for c, v in inp["dst_line_rank"].get(week, {}).items():
        if c not in pa:
            pa[c], ya[c] = v
    rp = {c: i + 1 for i, c in enumerate(sorted(pa, key=lambda c: -pa[c]))}
    rank_y = {c: i + 1 for i, c in enumerate(sorted(ya, key=lambda c: -ya[c]))}
    for c, s in dl.items():
        s.update(zip(PB, band_row(P_MID, P_STEP, rank_row(rp[c]))))
        s.update(zip(YB, band_row(Y_MID, Y_STEP, rank_row(rank_y[c]))))
        out[DST_BASE - c] = (s, dst_points(s))
    return out


# Reading a snapshot: club-weeks, the clean screen, stale lines.
def group(state: State, weeks: Collection[int]) -> dict[tuple[int, int], Group]:
    cw: dict[tuple[int, int], Group] = {}
    for (pid, w), (pts, club, st, seen) in state.items():
        if w not in weeks:
            continue
        if pid < DST_BASE:
            entry = cw.setdefault((DST_BASE - pid, w), {"lines": [], "dst": None})
            entry["dst"] = (st, seen, pts)
        elif club:
            entry = cw.setdefault((club, w), {"lines": [], "dst": None})
            entry["lines"].append((pid, st, seen, pts))
    return cw


def rel(a: float, b: float) -> float:
    return abs(a - b) / max(abs(b), 1e-3)


def _attempt(
    season: Season,
    lines: list[tuple[int, Stats, float, float]],
    od: Stats | None,
    with_kicker: bool,
) -> Attempt | None:
    pos = season.pos
    qbs = [(p, st) for p, st, seen, pts in lines if pos(p) == QB and st.get(0, 0) > 0]
    if len(qbs) != 1:
        return None
    q = qbs[0][1]
    recs = [
        (p, st)
        for p, st, seen, pts in lines
        if st.get(58, 0) > 0 and pos(p) in (2, 3, 4)
    ]
    if any(st.get(58, 0) > 0 and pos(p) not in (2, 3, 4) for p, st, seen, pts in lines):
        return None
    if not recs:
        return None
    for stat, total in ((53, 1), (42, 3), (43, 4)):
        if rel(sum(st.get(stat, 0) for p, st in recs), q.get(total, 0)) > 1e-6:
            return None
    cars = [(p, st) for p, st, seen, pts in lines if st.get(23, 0) > 0 and pos(p) != K]
    ks = [
        (p, st) for p, st, seen, pts in lines if pos(p) == K and st.get(84) is not None
    ]
    if with_kicker and len(ks) != 1:
        return None
    if od is not None and 127 in od:
        rush = sum(st.get(24, 0) for p, st in cars)
        allowed = q.get(3, 0) + rush - SACK_YARDS * q.get(64, 0)
        if rel(allowed, od[127]) > 1e-6:
            return None
    return {
        "qb": qbs[0][0],
        "q": q,
        "recs": recs,
        "cars": cars,
        "kicker": ks[0] if len(ks) == 1 else None,
        "lines": [
            (p, st, pts) for p, st, seen, pts in lines if pos(p) in (1, 2, 3, 4, 5)
        ],
    }


def _repaired(
    season: Season,
    lines: list[tuple[int, Stats, float, float]],
    od: Stats | None,
    with_kicker: bool,
) -> Attempt | None:
    """`lines` read whole, or failing that with the lines written ten minutes
    or more before the latest set aside as stale, or failing that with any one
    or two lines set aside."""
    row = _attempt(season, lines, od, with_kicker)
    if row is not None:
        return row
    cutoff = max(x[2] for x in lines) - 600
    fresh = [x for x in lines if x[2] > cutoff]
    if len(fresh) < len(lines):
        row = _attempt(season, fresh, od, with_kicker)
        if row is not None:
            return row
    sk = [i for i, x in enumerate(lines) if season.pos(x[0]) in (1, 2, 3, 4, 5)]
    for drop in itertools.chain(
        itertools.combinations(sk, 1), itertools.combinations(sk, 2)
    ):
        kept = [x for i, x in enumerate(lines) if i not in drop]
        row = _attempt(season, kept, od, with_kicker)
        if row is not None:
            return row
    return None


def clean_rows(
    season: Season, state: State, weeks: Iterable[int]
) -> tuple[dict[tuple[int, int], Row], list[tuple[int, int]], int, int]:
    """Clean club-weeks: one passer, receivers summing to that passer
    (receptions, yards, TDs), one kicker, and the opposing D/ST's yards allowed
    equal to the listed passing + rushing yards - SACK_YARDS x sacks. When a
    club-week fails, the lines written ten minutes or more before its latest
    write are set aside as stale, then, failing that, any one or two lines, and
    the repair is kept only if every identity then holds. Only where no repair
    holds is a club-week without one kicker line read, the same way, with no
    kicker. Returns (rows, club-weeks set aside, stale lines set aside, fresh
    lines set aside)."""
    pos = season.pos
    cw = group(state, set(weeks))
    rows: dict[tuple[int, int], Row] = {}
    bad: list[tuple[int, int]] = []
    nstale = nfresh = 0
    for (c, w), r in sorted(cw.items()):
        if (c, w) not in season.game or not r["lines"]:
            continue
        o = season.game[(c, w)][0]
        opp_entry = cw[(o, w)]["dst"] if (o, w) in cw else None
        od = opp_entry[0] if opp_entry else None
        lines = r["lines"]
        row = _repaired(season, lines, od, True) or _repaired(season, lines, od, False)
        if row is not None:
            cutoff = max(x[2] for x in lines) - 600
            kept_players = {p for p, st, pts in row["lines"]}
            for p, st, seen, pts in lines:
                if pos(p) in (1, 2, 3, 4, 5) and p not in kept_players:
                    if seen > cutoff:
                        nfresh += 1
                    else:
                        nstale += 1
        if row is None:
            bad.append((c, w))
            continue
        own = r["dst"]
        row = cast(Row, row)  # completed by the assignments below
        row.update(
            {
                "club": c,
                "week": w,
                "opp": o,
                "h": season.site(c, w),
                "own_dst": own[0] if own else None,
                "own_dst_pts": own[2] if own else None,
                "opp_dst": od,
            }
        )
        q = row["q"]
        row["att"] = q[0]
        row["sacks"] = q.get(64, 0.0)
        row["int"] = q.get(20, 0.0)
        row["pass_yards"] = q.get(3, 0.0)
        row["ptd"] = q.get(4, 0.0)
        row["rtd"] = sum(st.get(25, 0.0) for p, st in row["cars"])
        row["td"] = row["ptd"] + row["rtd"]
        carries = sum(st[23] for p, st in row["cars"])
        row["listed_plays"] = row["att"] + row["sacks"] + carries
        rows[(c, w)] = row
    return rows, bad, nstale, nfresh


# Least squares. Several systems here are rank deficient by construction (a
# defence number and a club level, or a week term and a player base, trade off
# one for one); the recovered constants were read from minimum-norm solutions,
# so these return those.
class LeastSquares:
    """Minimum-norm least-squares solutions of A x = b for one A and any b, by
    Householder QR with column pivoting. A column whose remaining norm falls
    under numpy's default cutoff (eps x max(m, n) of the largest) is taken as
    dependent, and the solution is projected off the null space this leaves."""

    def __init__(self, rows: Sequence[Sequence[float]]) -> None:
        m, n = len(rows), len(rows[0])
        cols = [[row[j] for row in rows] for j in range(n)]
        perm = list(range(n))
        reflectors: list[tuple[int, list[float], float]] = []
        top = None
        for k in range(min(m, n)):
            norms = [sum(x * x for x in cols[j][k:]) for j in range(k, n)]
            p = k + max(range(n - k), key=norms.__getitem__)
            cols[k], cols[p] = cols[p], cols[k]
            perm[k], perm[p] = perm[p], perm[k]
            norm = math.sqrt(norms[p - k])
            if top is None:
                top = norm
            if norm == 0.0 or norm <= sys.float_info.epsilon * max(m, n) * top:
                break
            x0 = cols[k][k]
            alpha = -norm if x0 >= 0 else norm
            v = cols[k][k:]
            v[0] -= alpha
            beta = 1.0 / (norm * (norm + abs(x0)))
            for j in range(k + 1, n):
                col = cols[j]
                s = beta * sum(map(operator.mul, v, col[k:]))
                if s:
                    col[k:] = [a - s * b for a, b in zip(col[k:], v)]
            cols[k][k:] = [alpha] + [0.0] * (m - k - 1)
            reflectors.append((k, v, beta))
        self.n = n
        self.rank = r = len(reflectors)
        self.perm = perm
        self.reflectors = reflectors
        self.R = [[cols[j][i] for j in range(n)] for i in range(r)]
        # Null space of the dependent columns, in pivoted order: [-R11^-1 R12; I].
        self.null: list[list[float]] = []
        for f in range(r, n):
            z = self._back([self.R[i][f] for i in range(r)])
            vector = [-x for x in z] + [0.0] * (n - r)
            vector[f] = 1.0
            self.null.append(vector)

    def _back(self, c: Sequence[float]) -> list[float]:
        r = self.rank
        y = [0.0] * r
        for i in reversed(range(r)):
            row = self.R[i]
            y[i] = (c[i] - sum(row[j] * y[j] for j in range(i + 1, r))) / row[i]
        return y

    def solve(self, b: Sequence[float]) -> list[float]:
        qb = list(b)
        for k, v, beta in self.reflectors:
            s = beta * sum(map(operator.mul, v, qb[k:]))
            qb[k:] = [a - s * c for a, c in zip(qb[k:], v)]
        y = self._back(qb[: self.rank]) + [0.0] * (self.n - self.rank)
        if self.null:
            y = _project_out(y, self.null)
        x = [0.0] * self.n
        for j, value in zip(self.perm, y):
            x[j] = value
        return x


def _project_out(y: list[float], null: list[list[float]]) -> list[float]:
    """y less its component in the span of the null vectors."""
    gram = [[sum(map(operator.mul, a, b)) for b in null] for a in null]
    rhs = [sum(map(operator.mul, a, y)) for a in null]
    coef = _solve_square(gram, rhs)
    for c, vector in zip(coef, null):
        y = [a - c * b for a, b in zip(y, vector)]
    return y


def _solve_square(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting."""
    n = len(rhs)
    a = [row[:] + [value] for row, value in zip(matrix, rhs)]
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(a[i][k]))
        a[k], a[p] = a[p], a[k]
        for i in range(k + 1, n):
            f = a[i][k] / a[k][k]
            if f:
                a[i] = [x - f * y for x, y in zip(a[i], a[k])]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (a[i][n] - sum(a[i][j] * x[j] for j in range(i + 1, n))) / a[i][i]
    return x


class Fit:
    """Least squares with each column scaled to a largest magnitude of 1."""

    def __init__(self, rows: list[list[float]]) -> None:
        n = len(rows[0])
        scale = [max(abs(row[j]) for row in rows) for j in range(n)]
        self.scale = [s if s != 0 else 1.0 for s in scale]
        self.rows = rows
        scaled = [[a / s for a, s in zip(row, self.scale)] for row in rows]
        self.solver = LeastSquares(scaled)

    def solve(self, b: Sequence[float]) -> tuple[list[float], list[float]]:
        """(solution, residuals A x - b)."""
        x = [v / s for v, s in zip(self.solver.solve(b), self.scale)]
        res = [sum(map(operator.mul, row, x)) - v for row, v in zip(self.rows, b)]
        return x, res


def lsq(rows: list[list[float]], b: Sequence[float]) -> tuple[list[float], list[float]]:
    return Fit(rows).solve(b)


def additive[RowKey, ColumnKey](
    obs: Iterable[tuple[RowKey, ColumnKey, float]], trim: int = 0, tol: float = 1e-7
) -> tuple[dict[RowKey, float], dict[ColumnKey, float], list[float], list[bool]]:
    """y = r[row] + c[col], columns centred on their median. obs: (row key, col
    key, y). With trim > 0 the worst rows are set aside one at a time while the
    largest residual exceeds tol. Returns (rows, cols, residuals, kept flags)."""
    obs = list(obs)
    keep = [True] * len(obs)
    if not obs:
        return {}, {}, [], keep
    rk = sorted({o[0] for o in obs}, key=repr)
    ck = sorted({o[1] for o in obs}, key=repr)
    ri = {k: i for i, k in enumerate(rk)}
    ci = {k: i for i, k in enumerate(ck)}
    rows = [ri[o[0]] for o in obs]
    cols = [ci[o[1]] for o in obs]
    y = [o[2] for o in obs]
    for it in range(trim + 1):
        r, c = _two_way(rows, cols, y, keep, len(rk), len(ck))
        res = [r[i] + c[j] - v for i, j, v in zip(rows, cols, y)]
        masked = [abs(e) if k else 0.0 for e, k in zip(res, keep)]
        j = max(range(len(masked)), key=masked.__getitem__)
        if abs(res[j]) <= tol or it == trim:
            break
        keep[j] = False
    med = statistics.median(c)
    return (
        {k: r[ri[k]] + med for k in rk},
        {k: c[ci[k]] - med for k in ck},
        res,
        keep,
    )


def _two_way(
    rows: list[int],
    cols: list[int],
    y: list[float],
    keep: list[bool],
    nr: int,
    nc: int,
) -> tuple[list[float], list[float]]:
    """Minimum-norm least-squares r, c for y = r[row] + c[col] over the kept
    observations, solved per connected component through its normal equations
    with one side eliminated, then refined. A key with no kept observation is
    0, as in numpy's minimum-norm answer."""
    parent = list(range(nr + nc))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    kept = [i for i, k in enumerate(keep) if k]
    for i in kept:
        a, b = find(rows[i]), find(nr + cols[i])
        if a != b:
            parent[a] = b
    members: collections.defaultdict[int, list[int]] = collections.defaultdict(list)
    for i in kept:
        members[find(rows[i])].append(i)
    r = [0.0] * nr
    c = [0.0] * nc
    for idx in members.values():
        sub_r = sorted({rows[i] for i in idx})
        sub_c = sorted({cols[i] for i in idx})
        if len(sub_c) <= len(sub_r):
            fixed, free = _component(
                [rows[i] for i in idx], [cols[i] for i in idx], [y[i] for i in idx]
            )
        else:
            free, fixed = _component(
                [cols[i] for i in idx], [rows[i] for i in idx], [y[i] for i in idx]
            )
        # The null direction adds t to every r and takes it from every c.
        t = (sum(free.values()) - sum(fixed.values())) / (len(fixed) + len(free))
        for key, value in fixed.items():
            r[key] = value + t
        for key, value in free.items():
            c[key] = value - t
    return r, c


def _component(
    a_keys: list[int], b_keys: list[int], y: list[float]
) -> tuple[dict[int, float], dict[int, float]]:
    """Least squares for y = u[a] + v[b] on one connected component, with the
    first b pinned to 0: u eliminated, the b system solved by Cholesky, then two
    rounds of refinement on the residuals."""
    a_list = sorted(set(a_keys))
    b_list = sorted(set(b_keys))
    bi = {k: i for i, k in enumerate(b_list)}
    na = collections.Counter(a_keys)
    nb = collections.Counter(b_keys)
    pairs: collections.defaultdict[int, collections.Counter[int]]
    pairs = collections.defaultdict(collections.Counter)
    for a, b in zip(a_keys, b_keys):
        pairs[a][b] += 1
    size = len(b_list) - 1
    schur = [[0.0] * size for _ in range(size)]
    for i in range(size):
        schur[i][i] = float(nb[b_list[i + 1]])
    for a, counts in pairs.items():
        items = [(bi[b] - 1, n) for b, n in counts.items() if bi[b] > 0]
        for i, ni in items:
            for j, nj in items:
                schur[i][j] -= ni * nj / na[a]
    factor = _cholesky(schur)
    u = dict.fromkeys(a_list, 0.0)
    v = dict.fromkeys(b_list, 0.0)
    for _ in range(3):
        resid = [yy - u[a] - v[b] for a, b, yy in zip(a_keys, b_keys, y)]
        sa: collections.defaultdict[int, float] = collections.defaultdict(float)
        sb: collections.defaultdict[int, float] = collections.defaultdict(float)
        for a, b, e in zip(a_keys, b_keys, resid):
            sa[a] += e
            sb[b] += e
        rhs = [sb[b_list[i + 1]] for i in range(size)]
        for a, counts in pairs.items():
            mean = sa[a] / na[a]
            for b, n in counts.items():
                if bi[b] > 0:
                    rhs[bi[b] - 1] -= n * mean
        dv = [0.0] + _cholesky_solve(factor, rhs)
        for b, d in zip(b_list, dv):
            v[b] += d
        for a, counts in pairs.items():
            shift = sum(n * dv[bi[b]] for b, n in counts.items())
            u[a] += (sa[a] - shift) / na[a]
    return u, v


def _cholesky(matrix: list[list[float]]) -> list[list[float]]:
    n = len(matrix)
    lower = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = matrix[i][j] - sum(lower[i][k] * lower[j][k] for k in range(j))
            lower[i][j] = math.sqrt(s) if i == j else s / lower[j][j]
    return lower


def _cholesky_solve(lower: list[list[float]], rhs: list[float]) -> list[float]:
    n = len(rhs)
    z = [0.0] * n
    for i in range(n):
        z[i] = (rhs[i] - sum(lower[i][k] * z[k] for k in range(i))) / lower[i][i]
    x = [0.0] * n
    for i in reversed(range(n)):
        s = sum(lower[k][i] * x[k] for k in range(i + 1, n))
        x[i] = (z[i] - s) / lower[i][i]
    return x


def td_fit(
    rows: Iterable[Row], max_drop: int = 16, tol: float = 1e-7
) -> tuple[
    dict[tuple[int, int], float],
    dict[tuple[int, int], float],
    dict[int, float],
    float,
    list[Row],
]:
    """TD = a_u + m_u (D_o + HOME h), solved as the linear system
    alpha_u TD - beta_u - D_o = HOME h (alpha = 1 / m, beta = a / m). Rows
    outside the form (game-level edits) are set aside one at a time. The gauge
    is left to the caller."""
    use = list(rows)
    dropped: list[Row] = []
    while True:
        units = sorted({(r["club"], r["qb"]) for r in use})
        defs = sorted({r["opp"] for r in use})
        ui = {u: i for i, u in enumerate(units)}
        oi = {o: i for i, o in enumerate(defs)}
        nu = len(units)
        A: list[list[float]] = []
        b: list[float] = []
        for r in use:
            row = [0.0] * (2 * nu + len(defs))
            i = ui[(r["club"], r["qb"])]
            row[i] = r["td"]
            row[nu + i] = -1.0
            row[2 * nu + oi[r["opp"]]] = -1.0
            A.append(row)
            b.append(HOME * r["h"])
        x, res = lsq(A, b)
        j = max(range(len(res)), key=lambda i: abs(res[i]))
        if abs(res[j]) <= tol or len(dropped) >= max_drop:
            break
        dropped.append(use.pop(j))
    m = {u: 1.0 / x[ui[u]] for u in units}
    a = {u: x[nu + ui[u]] / x[ui[u]] for u in units}
    D = {o: x[2 * nu + oi[o]] for o in defs}
    return a, m, D, max(abs(e) for e in res), dropped


def _round_like_numpy(x: float, decimals: int) -> float:
    """numpy.round: scale, round half to even, scale back."""
    scale = 10.0**decimals
    return round(x * scale) / scale


def pin_gauge(
    a: Mapping[tuple[int, int], float],
    m: Mapping[tuple[int, int], float],
    D: Mapping[int, float],
    tol: float = 2e-6,
) -> tuple[float, int]:
    """Shift D by k (and a by -m k) so that the most club levels sit on
    one-decimal values; returns (k, levels on the grid). The search starts from
    the gauge where the median defence number is 0 and looks 1.6 TD either
    way."""
    k0 = -statistics.median(D.values())
    best = (0, k0)
    for u in a:
        start = _round_like_numpy(a[u] - m[u] * k0, 1)
        for step in range(-16, 17):
            g = start + 0.1 * step
            k = (a[u] - g) / m[u]
            n = sum(
                abs((a[v] - m[v] * k) * 10 - round((a[v] - m[v] * k) * 10)) < tol * 10
                for v in a
            )
            if n > best[0] or (n == best[0] and abs(k - k0) < abs(best[1] - k0)):
                best = (n, k)
    return best[1], best[0]


# Invert: lines -> inputs.
def invert(
    season: Season,
    state: State,
    weeks: Collection[int],
    fit_weeks: Collection[int] | None = None,
    *,
    touchdowns: TouchdownInputs | None = None,
    previous: Inversion | None = None,
) -> Inversion | None:
    """Recover the model inputs from the lines of `weeks`. Constants (unit,
    defence, player, kicker) come from `fit_weeks` only (default: all of
    `weeks`); the typed and unexplained per-week inputs are read from every
    week. Returns the inputs project_week takes, with 'notes' on what was set
    aside, or None when no unit is clean in three fit weeks, the least the TD
    form needs.

    With too few weeks to fit the TD form, `touchdowns` supplies it, and then
    nothing is returned only without a clean row. `previous`, the inversion
    of a moment before, pins the floating constant of each linked group of
    the additive fits to where it had them, and gives a unit seen in one week
    its receivers' yards bases."""
    pos = season.pos
    fit_weeks = set(fit_weeks or weeks)
    rows, bad, nstale, nfresh = clean_rows(season, state, weeks)
    if touchdowns is not None and not rows:
        return None
    notes: collections.Counter[str] = collections.Counter()
    notes["club-weeks set aside as not clean"] = len(bad)
    notes["stale lines set aside"] = nstale
    notes["fresh lines set aside"] = nfresh
    inp: Inversion = {
        "units": {},
        "defs": collections.defaultdict(Defence),
        "rec": {},
        "ypc": {},
        "rw": {},
        "phi": {},
        "kret": {},
        "pret": {},
        "kickers": {},
        "cw": {},
        "dst": {},
        "dst_line_rank": collections.defaultdict(dict),
        "rows": rows,
        "thin": set(),
        "notes": notes,
        "resid": {},
    }
    resid = inp["resid"]
    F = [r for r in rows.values() if r["week"] in fit_weeks]
    by_unit: collections.defaultdict[tuple[int, int], list[Row]]
    by_unit = collections.defaultdict(list)
    for r in F:
        by_unit[(r["club"], r["qb"])].append(r)
    all_units = {(r["club"], r["qb"]) for r in rows.values()}
    # Touchdowns: a and m per unit, D per defence.
    if touchdowns is None:
        big = [r for r in F if len(by_unit[(r["club"], r["qb"])]) >= 3]
        if not big:
            return None
        a, m, D, largest, dropped = td_fit(big)
        k, ngrid = pin_gauge(a, m, D)
        a = {u: a[u] - m[u] * k for u in a}
        D = {o: v + k for o, v in D.items()}
        resid["TD form, largest residual in units of the defence number"] = largest
        notes["club levels on the one-decimal grid after the gauge pin"] = ngrid
        notes[
            "club-weeks outside the TD form (game-level edits), set aside from the fit"
        ] = len(dropped)
    else:
        a = {u: touchdowns.levels[u[0]] for u in all_units if u[0] in touchdowns.levels}
        m = {
            u: touchdowns.multipliers[u[0]]
            for u in all_units
            if u[0] in touchdowns.multipliers
        }
        D = {
            r["opp"]: touchdowns.numbers[r["opp"]]
            for r in F
            if r["opp"] in touchdowns.numbers
        }
    for o, v in D.items():
        inp["defs"][o]["D"] = v
    # Completions: QBcp per unit + dC per defence.
    completions = [((r["club"], r["qb"]), r["opp"], r["q"][1] / r["att"]) for r in F]
    qc, dC, res, keep = additive(completions)
    resid["completions / attempts = QBcp + dC, largest abs residual"] = max(
        abs(e) for e in res
    )
    if previous is not None:
        _pin(
            qc,
            dC,
            [(u, o) for (u, o, _), kept in zip(completions, keep) if kept],
            previous["defs"],
            "dC",
            {u: U["qbcp"] for u, U in previous["units"].items() if "qbcp" in U},
        )
    for o, v in dC.items():
        inp["defs"][o]["dC"] = v
    # Yards per carry: player + dR per defence.
    per_carry = [(p, r["opp"], st[24] / st[23]) for r in F for p, st in r["cars"]]
    ypc, dR, res, keep = additive(per_carry, trim=12, tol=1e-6)
    if previous is not None:
        _pin(
            ypc,
            dR,
            [(p, o) for (p, o, _), kept in zip(per_carry, keep) if kept],
            previous["defs"],
            "dR",
            previous["ypc"],
        )
    inp["ypc"] = ypc
    kept_res = [abs(e) for e, kk in zip(res, keep) if kk]
    resid["yards per carry = player + dR, largest abs residual (rows kept)"] = (
        max(kept_res) if res else float("nan")
    )
    notes["carrier lines outside the yards-per-carry form"] = keep.count(False)
    for o, v in dR.items():
        inp["defs"][o]["dR"] = v
    # Per unit: volume, shares, receivers.
    stage1: list[tuple[tuple[int, int], int, float]] = []
    unit_y: dict[
        tuple[int, int], tuple[list[Row], dict[int, dict[int, Stats]], list[int]]
    ] = {}
    for u in sorted(all_units):
        R = sorted(by_unit.get(u, []), key=lambda r: r["week"])
        U: Unit = {"weeks_fit": len(R)}
        inp["units"][u] = U
        if not R:
            notes["units with no fit week (their weeks are not regenerated)"] += 1
            continue
        _unit_scoring(U, u, R, a, m, D)
        _unit_volume(U, u, R, qc, notes)
        _unit_receivers(
            season, inp, U, u, R, stage1, unit_y, 3 if touchdowns is None else 2
        )
        # Rushing TD weights: log(TD / carry) = week + player.
        ob = [
            (j, p, math.log(st[25] / st[23]))
            for j, r in enumerate(R)
            for p, st in r["cars"]
            if st.get(25, 0) > 0
        ]
        if ob:
            _, pl, _, _ = additive(ob)
            for p, v in pl.items():
                inp["rw"][(u[0], u[1], p)] = math.exp(v)
    # A unit seen in one week: its week term from the earlier read's yards
    # bases, which also give it a yards scale.
    scales: dict[tuple[int, int], float] = {}
    if previous is not None:
        for u, (R, obs, pids) in unit_y.items():
            if len(R) != 1:
                continue
            rows_y: list[list[float]] = []
            rhs: list[float] = []
            for p in pids:
                receiver = previous["rec"].get((u[0], u[1], p))
                y0 = None if receiver is None else receiver.get("y")
                st = obs[p][0]
                if y0 is not None:
                    rows_y.append([st.get(42, 0.0) / st[58], -1.0])
                    rhs.append(y0 + K_YD[pos(p)] * st[58])
            if len(rows_y) >= 2:
                (scale, term), _ = lsq(rows_y, rhs)
                stage1.append((u, R[0]["opp"], term))
                scales[u] = scale
    # Yards: dY per defence from the units' free week terms (D_w = dY_o - k_u),
    # then y per player with dY fixed.
    unit_terms, dY, res, keep = additive(stage1, trim=12, tol=1e-6)
    if previous is not None:
        _pin(
            unit_terms,
            dY,
            [(u, o) for (u, o, _), kept in zip(stage1, keep) if kept],
            previous["defs"],
            "dY",
        )
    kept_res = [abs(e) for e, kk in zip(res, keep) if kk]
    label = "yards-per-target week terms = dY(defence) - k(unit)"
    resid[label + ", largest abs residual (rows kept)"] = (
        max(kept_res) if stage1 else float("nan")
    )
    notes["unit-weeks outside the one-number-per-defence form for yards per target"] = (
        keep.count(False)
    )
    for o, v in dY.items():
        inp["defs"][o]["dY"] = v
    worst = 0.0
    for u, (R, obs, pids) in unit_y.items():
        W, N = len(R), len(pids)
        pi = {p: i for i, p in enumerate(pids)}
        if u in scales and R[0]["opp"] in dY:
            for p in pids:
                st = obs[p][0]
                inp["rec"][(u[0], u[1], p)]["y"] = (
                    scales[u] * st.get(42, 0.0) / st[58]
                    - dY[R[0]["opp"]]
                    - K_YD[pos(p)] * st[58]
                )
            continue
        Ay: list[list[float]] = []
        by: list[float] = []
        for p in pids:
            for j, st in obs[p].items():
                if R[j]["opp"] not in dY:
                    continue
                xx = [0.0] * (W + N)
                xx[j] = st.get(42, 0.0) / st[58]
                xx[W + pi[p]] = -1.0
                Ay.append(xx)
                by.append(dY[R[j]["opp"]] + K_YD[pos(p)] * st[58])
        if not Ay:
            continue
        xy, ry = lsq(Ay, by)
        inp["units"][u]["yards_res"] = max(abs(e) for e in ry)
        worst = max(worst, inp["units"][u]["yards_res"])
        for p in pids:
            # A receiver with no row here has an empty column, solved as 0.
            if any(R[j]["opp"] in dY for j in obs[p]):
                inp["rec"][(u[0], u[1], p)]["y"] = xy[W + pi[p]]
    units = inp["units"].values()
    resid["receiver solves per unit, largest abs residual: catch, TD, yards"] = (
        max((U.get("catch_res", 0.0) for U in units), default=0.0),
        max((U.get("td_res", 0.0) for U in units), default=0.0),
        worst,
    )
    _player_rates(season, inp, F)
    if touchdowns is not None:
        # A kicker seen at one venue: the other from his club's multiplier, his
        # attempts being m (f + FIELD_GOAL_VENUE h).
        for (c, _), kicker in inp["kickers"].items():
            gap = 2 * FIELD_GOAL_VENUE * touchdowns.multipliers.get(c, 0.0)
            home, away = kicker["home"], kicker["away"]
            if gap and home is not None and away is None:
                kicker["away"] = home - gap
            elif gap and away is not None and home is None:
                kicker["home"] = away + gap
    _club_week_inputs(season, inp, rows, fit_weeks, notes)
    _dst_rates(season, inp, rows)
    # Every D/ST line's published values, which rank the defences whose
    # opponent is not modelled.
    for (pid, w), (pts, club, st, seen) in state.items():
        if pid < DST_BASE and w in weeks and (DST_BASE - pid, w) in season.game:
            values = (st.get(120, 0.0), st.get(127, 0.0))
            inp["dst_line_rank"][w][DST_BASE - pid] = values
    return inp


def linked_groups[R: tuple[Any, ...]](rows: Iterable[R]) -> list[list[R]]:
    """The groups of rows their first and second keys link, each in the order
    given."""
    parent: dict[tuple[int, object], tuple[int, object]] = {}

    def find(x: tuple[int, object]) -> tuple[int, object]:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    listed = list(rows)
    for r in listed:
        a, b = find((0, r[0])), find((1, r[1]))
        if a != b:
            parent[a] = b
    groups: dict[tuple[int, object], list[R]] = collections.defaultdict(list)
    for r in listed:
        groups[find((0, r[0]))].append(r)
    return list(groups.values())


def _pin[R](
    rows: dict[R, float],
    columns: dict[int, float],
    pairs: Iterable[tuple[R, int]],
    previous: Mapping[int, Defence],
    key: Literal["dC", "dR", "dY"],
    previous_rows: Mapping[R, float] | None = None,
) -> None:
    """Fix each linked group's floating constant in an additive fit of row
    effects plus defence numbers: the shift that leaves the most of its
    defences' numbers and row effects where `previous` had them (a re-rating
    moves every defence, a rate step only the players of clubs taken in), or
    the median change of its defences where none stays. The row effects take
    the opposite shift."""
    for group in linked_groups(pairs):
        group_rows = list(dict.fromkeys(r for r, _ in group))
        group_columns = list(dict.fromkeys(o for _, o in group))
        by_column = [
            columns[o] - previous[o][key]
            for o in group_columns
            if key in previous.get(o, {})
        ]
        by_row = [
            previous_rows[r] - rows[r]
            for r in group_rows
            if previous_rows is not None and r in previous_rows
        ]
        cands = by_column + by_row
        if not cands:
            continue
        base = statistics.median(by_column or by_row)

        def held(d: float, cands: list[float] = cands) -> int:
            return sum(abs(x - d) < 1e-7 for x in cands)

        best = max(cands, key=lambda d: (held(d), -abs(d - base)))
        shift = best if held(best) > max(held(base), 1) else base
        for o in group_columns:
            columns[o] -= shift
        for r in group_rows:
            rows[r] += shift


def _unit_scoring(
    U: Unit,
    u: tuple[int, int],
    R: list[Row],
    a: Mapping[tuple[int, int], float],
    m: Mapping[tuple[int, int], float],
    D: Mapping[int, float],
) -> None:
    if u in a:
        U["a"], U["m"] = a[u], m[u]
    elif (
        len(R) == 2
        and all(r["opp"] in D for r in R)
        and abs(
            (D[R[0]["opp"]] + HOME * R[0]["h"]) - (D[R[1]["opp"]] + HOME * R[1]["h"])
        )
        > 1e-9
    ):
        x0, x1 = (D[r["opp"]] + HOME * r["h"] for r in R)
        slope = (R[0]["td"] - R[1]["td"]) / (x0 - x1)
        U["m"] = slope
        U["a"] = R[0]["td"] - slope * x0
    else:
        # One week: the level cannot be separated from the multiplier.
        U["a"] = U["m"] = None
    U["s"] = statistics.median([r["ptd"] / r["td"] for r in R])


def _unit_volume(
    U: Unit,
    u: tuple[int, int],
    R: list[Row],
    qc: Mapping[tuple[int, int], float],
    notes: collections.Counter[str],
) -> None:
    ct = [sum(st[58] for p, st in r["recs"]) / r["att"] for r in R]
    tau = statistics.mode(_round_like_numpy(x, 9) for x in ct)
    U["tau"] = max(x for x in ct if abs(x - tau) < 1e-8)
    U["qbcp"] = qc[u]
    tr: list[float] = []
    for r in R:
        if r["own_dst"] is None:
            continue
        scores = r["td"] + r["own_dst"].get(105, 0.0)
        if r["kicker"] is not None:
            tr.append(1.0 - r["kicker"][1][87] / scores)
        elif 19 in r["q"]:
            # Without the kicker's extra-point tries, the passer's 2-point
            # conversions give the share of scores followed by a 2-point try.
            tr.append(r["q"][19] / (P2_PASS * scores))
    U["try"] = statistics.median(tr) if tr else 0.0
    # Carries: the scramble rate from the quarterback's carries against the
    # lead rusher's, then the play base.
    qb = u[1]
    sets: collections.defaultdict[
        tuple[tuple[int, float], ...], list[tuple[Row, list[tuple[int, float]]]]
    ] = collections.defaultdict(list)
    for r in R:
        non = sorted(
            ((p, st[23]) for p, st in r["cars"] if p != qb), key=lambda x: -x[1]
        )
        if non:
            key = tuple(sorted((p, round(cc / non[0][1], 6)) for p, cc in non))
            sets[key].append((r, non))
    S = max(sets.values(), key=len) if sets else []

    def qcar(r: Row) -> float:
        return dict(r["cars"]).get(qb, {}).get(23, 0.0)

    kk: float | None
    if len(S) >= 2:
        X = [[non[0][1], r["att"] + r["sacks"]] for r, non in S]
        (_, kk), _ = lsq(X, [qcar(r) for r, non in S])
    else:
        kk = None
    if (kk is None or not (0 <= kk < 0.25)) and sets:
        # One share set seen once: find the quarterback's designed share that
        # puts every rusher on the half-percent grid.
        kk = None
        r, non = S[0]
        tot_non = sum(cc for p, cc in non)
        for q2 in range(61):
            b0 = tot_non / (1.0 - q2 / 200.0)
            scr0 = qcar(r) - q2 / 200.0 * b0
            if scr0 >= -1e-9 and all(
                abs(200.0 * cc / b0 - round(200.0 * cc / b0)) < 2e-4 for p, cc in non
            ):
                kk = max(scr0, 0.0) / (r["att"] + r["sacks"])
                notes[
                    "units with one share set seen once (scramble rate from the share grid)"
                ] += 1
                break
    if kk is None or not (0 <= kk < 0.25):
        notes[
            "units whose scramble rate could not be solved (carries taken as given)"
        ] += 1
        kk = 0.0
        U["carry_free"] = True
    U["rho"] = kk / (1.0 + kk)
    if S:
        xs = [r["listed_plays"] - K_PLAYS * r["td"] for r, non in S]
    else:
        xs = [r["listed_plays"] - K_PLAYS * r["td"] for r in R]
    U["P"] = statistics.median(xs)
    if S and max(xs) - min(xs) > 1e-6 and len(S) >= 3:
        # Listed shares that do not sum to 100:
        # plays_listed - K_PLAYS TD = P + (1 - 100 / share total) x listed designed
        # rushes
        ld = [
            sum(cc for p, cc in non) + qcar(r) - kk * (r["att"] + r["sacks"])
            for r, non in S
        ]
        (P0, _), rs = lsq([[1.0, v] for v in ld], xs)
        if max(abs(e) for e in rs) < 1e-6:
            U["P"] = P0
            notes["units whose listed carry shares do not sum to 100"] += 1


def _unit_receivers(
    season: Season,
    inp: Inversion,
    U: Unit,
    u: tuple[int, int],
    R: list[Row],
    stage1: list[tuple[tuple[int, int], int, float]],
    unit_y: dict[
        tuple[int, int], tuple[list[Row], dict[int, dict[int, Stats]], list[int]]
    ],
    yards_weeks: int,
) -> None:
    """Catch base u and exemption z, TD base a, and, for a unit with at least
    `yards_weeks` weeks, the stage-1 yards terms."""
    pos = season.pos
    obs: collections.defaultdict[int, dict[int, Stats]] = collections.defaultdict(dict)
    for j, r in enumerate(R):
        for p, st in r["recs"]:
            obs[p][j] = st
    pids = sorted(obs)
    pi = {p: i for i, p in enumerate(pids)}
    W, N = len(R), len(pids)
    rate = [r["q"][1] / r["att"] for r in R]
    A: list[list[float]] = []
    zr: list[float] = []
    who: list[int] = []
    At: list[list[float]] = []
    bt: list[float] = []
    for p in pids:
        for j, st in obs[p].items():
            x = [0.0] * (W + N)
            x[j] = st.get(53, 0.0) / st[58]
            x[W + pi[p]] = -1.0
            A.append(x)
            zr.append(rate[j])
            who.append(pi[p])
            x = [0.0] * (W + N)
            x[j] = st.get(43, 0.0) / st[58]
            x[W + pi[p]] = -1.0
            At.append(x)
            bt.append(L_TD[pos(p)] * R[j]["ptd"])
    catch = Fit(A)
    best: tuple[float, tuple[int, ...], list[float]] | None = None
    exemptions: list[tuple[int, ...]] = (
        [()] + [(i,) for i in range(N)] + list(itertools.combinations(range(N), 2))
    )
    for ex in exemptions:
        if len(ex) == 2 and best is not None and best[0] < 5e-7:
            break
        z = [1.0] * N
        for i in ex:
            z[i] = 0.0
        x, rs = catch.solve([v * z[i] for v, i in zip(zr, who)])
        e = max(abs(v) for v in rs)
        if best is None or e < best[0] - 1e-12:
            best = (e, ex, x)
        if not ex and e < 2e-8:
            break
    assert best is not None
    e, ex, x = best
    U["catch_res"] = e
    xt, rt = lsq(At, bt)
    U["td_res"] = max(abs(v) for v in rt)
    for p in pids:
        inp["rec"][(u[0], u[1], p)] = {
            "u": x[W + pi[p]],
            "z": 0.0 if pi[p] in ex else 1.0,
            "a": xt[W + pi[p]],
            "y": None,
        }
        if len(obs[p]) < 2 or W < 3:
            inp["thin"].add((u[0], u[1], p))
    # Yards, stage 1 (units with enough lines): ypt / M_w - y_i - D_w = K T,
    # with D_w free per week.
    if W >= yards_weeks and sum(len(v) for v in obs.values()) >= 2 * W + N + 3:
        Ay: list[list[float]] = []
        by: list[float] = []
        for p in pids:
            for j, st in obs[p].items():
                xx = [0.0] * (2 * W + N)
                xx[j] = st.get(42, 0.0) / st[58]
                xx[W + j] = -1.0
                xx[2 * W + pi[p]] = -1.0
                Ay.append(xx)
                by.append(K_YD[pos(p)] * st[58])
        xy, ry = lsq(Ay, by)
        if max(abs(v) for v in ry) < 1e-6:
            for j, r in enumerate(R):
                stage1.append((u, r["opp"], xy[W + j]))
    unit_y[u] = (R, obs, pids)


def _player_rates(season: Season, inp: Inversion, F: list[Row]) -> None:
    """Fumble rate, return TD rates, and each kicker's skill and attempts."""
    pos = season.pos
    ph: collections.defaultdict[int, list[float]] = collections.defaultdict(list)
    kr: collections.defaultdict[int, list[float]] = collections.defaultdict(list)
    pr: collections.defaultdict[int, list[float]] = collections.defaultdict(list)
    kq: collections.defaultdict[tuple[int, int], list[float]]
    kq = collections.defaultdict(list)
    kf: collections.defaultdict[
        tuple[int, int], collections.defaultdict[int, list[float]]
    ] = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in F:
        for p, st, pts in r["lines"]:
            if pos(p) == K:
                continue
            den = st.get(23, 0.0) + st.get(53, 0.0) + st.get(0, 0.0) + st.get(64, 0.0)
            if den > 0 and 68 in st:
                ph[p].append(st[68] / den)
            if st.get(114, 0) > 0:
                kr[p].append(st.get(101, 0.0) / st[114])
            if st.get(115, 0) > 0:
                pr[p].append(st.get(102, 0.0) / st[115])
        if r["kicker"] is None:
            continue
        kp, ks = r["kicker"]
        if ks.get(78, 0) > 0:
            kq[(r["club"], kp)].append(ks[77] / ks[78] + K_DROP[1])
        if r["h"] != 0:
            kf[(r["club"], kp)][r["h"]].append(round(ks[84], 7))
    inp["phi"] = {p: statistics.median(v) for p, v in ph.items()}
    inp["kret"] = {p: statistics.median(v) for p, v in kr.items()}
    inp["pret"] = {p: statistics.median(v) for p, v in pr.items()}
    for key, v in kq.items():
        d = kf[key]
        hv = statistics.mode(d[1]) if d[1] else None
        av = statistics.mode(d[-1]) if d[-1] else None
        inp["kickers"][key] = {"q": statistics.median(v), "home": hv, "away": av}


def _carry_shares(r: Row, scr: float, base: float) -> dict[int, float]:
    """Each listed carrier's percent of the designed-rush base, the
    quarterback's scrambles left out."""
    return {
        p: 100.0 * (st[23] - (scr if p == r["qb"] else 0.0)) / base
        for p, st in r["cars"]
    }


def _club_week_inputs(
    season: Season,
    inp: Inversion,
    rows: Mapping[tuple[int, int], Row],
    fit_weeks: Collection[int],
    notes: collections.Counter[str],
) -> None:
    """The typed and unexplained per-week inputs of every clean club-week of a
    unit with constants."""
    pos = season.pos
    defs = inp["defs"]
    for (c, w), r in rows.items():
        u = (c, r["qb"])
        U = inp["units"][u]
        if (
            not U.get("weeks_fit")
            or r["opp"] not in defs
            or any(k not in defs[r["opp"]] for k in ("D", "dC", "dY", "dR"))
        ):
            notes["club-weeks without constants (not regenerated)"] += 1
            continue
        if (
            any(
                (c, r["qb"], p) not in inp["rec"]
                or inp["rec"][(c, r["qb"], p)]["y"] is None
                for p, st in r["recs"]
            )
            or any(p not in inp["ypc"] for p, st in r["cars"])
            or any(
                st.get(25, 0) > 0 and (c, r["qb"], p) not in inp["rw"]
                for p, st in r["cars"]
            )
            or any(
                p not in inp["phi"]
                for p, st, pts in r["lines"]
                if pos(p) != K and 68 in st
            )
        ):
            notes[
                "club-weeks with a listed player who has no constants from the fit weeks (not regenerated)"
            ] += 1
            continue
        if w not in fit_weeks and (U["a"] is None or U.get("carry_free")):
            # Taken as given, the TD total or carries would come from the
            # held-out week's own lines and score as predictions.
            notes[
                "held-out club-weeks whose TD total or carries would be taken as given (not regenerated)"
            ] += 1
            continue
        # Completed by the assignments below.
        cw = cast(
            ClubWeek,
            {
                "qb": r["qb"],
                "opp": r["opp"],
                "h": r["h"],
                "att": r["att"],
                "sacks": r["sacks"],
                "int": r["int"],
                "pass_yards": r["pass_yards"],
            },
        )
        D = defs[r["opp"]]["D"]
        if U["a"] is None:
            cw["td_free"] = r["td"]
            notes["club-weeks of a one-week unit (TD total taken as given)"] += 1
        elif w in fit_weeks:
            edit = r["td"] - club_volume(U, D, cw)[0]
            if abs(edit) > 1e-6 * r["td"]:
                cw["td_adj"] = edit  # a game-level edit
        ct = U["tau"] * r["att"]
        cw["tshare"] = {p: round(200.0 * st[58] / ct) / 2.0 for p, st in r["recs"]}
        td_, scr, base = club_volume(U, D, cw)
        sh = _carry_shares(r, scr, base)
        off_grid = any(abs(2 * v - round(2 * v)) > 2e-4 for v in sh.values())
        if (base <= 0 or off_grid) and w in fit_weeks:
            # This week's play base is off the unit's, or the fit weeks hold
            # another share set: take the listed total.
            base = sum(st[23] for p, st in r["cars"]) - scr
            cw["P_week"] = base + r["att"] + r["sacks"] + scr - K_PLAYS * td_
            sh = _carry_shares(r, scr, base)
            notes["fit club-weeks with their own play base"] += 1
        if U.get("carry_free"):
            base = sum(st[23] for p, st in r["cars"])
            cw["P_week"] = base + r["att"] + r["sacks"] - K_PLAYS * td_
            cw["cshare"] = {
                p: 100.0 * st[23] / base for p, st in r["cars"] if p != r["qb"]
            }
            qcar = dict(r["cars"]).get(r["qb"], {}).get(23, 0.0)
            cw["qshare"] = 100.0 * qcar / base
        else:
            cw["cshare"] = {
                p: round(2.0 * v) / 2.0 for p, v in sh.items() if p != r["qb"]
            }
            cw["qshare"] = round(2.0 * sh.get(r["qb"], 0.0)) / 2.0
        cw["ret"] = {
            p: (st.get(114, 0.0), st.get(115, 0.0))
            for p, st, pts in r["lines"]
            if pos(p) != K and (st.get(114, 0) or st.get(115, 0))
        }
        cw["s45"] = {p: st[45] for p, st in r["recs"] if 45 in st}
        cw["games"] = {p: st.get(210) for p, st, pts in r["lines"]}
        if r["kicker"] is None:
            cw["kicker"] = None
            notes[
                "club-weeks without one kicker line (kicker and opposing D/ST not regenerated)"
            ] += 1
        else:
            kp, ks = r["kicker"]
            cw["kicker"] = kp
            kin = inp["kickers"].get((c, kp))
            exp = venue_attempts(kin, r["h"]) if kin else None
            if exp is None:
                if w in fit_weeks and kin:
                    # A neutral site with one venue value unseen.
                    cw["fga_week"] = ks[84]
                else:
                    cw["kicker"] = None
                    notes[
                        "club-weeks whose kicker or venue value has no fit week (kicker and opposing D/ST not regenerated)"
                    ] += 1
            elif w in fit_weeks and abs(ks[84] - exp) > 1e-6:
                cw["fga_week"] = ks[84]
                notes[
                    "fit club-weeks with their own field-goal attempts (a game-level edit)"
                ] += 1
        cw["twopt_blank"] = r["td"] > 0 and not any(
            k in st for p, st, pts in r["lines"] for k in TWO_POINT
        )
        if cw["twopt_blank"]:
            notes["club-weeks with no 2-point stat on any line"] += 1
        cw["own_dst_td_line"] = r["own_dst"].get(105, 0.0) if r["own_dst"] else 0.0
        inp["cw"][(c, w)] = cw


def _dst_rates(
    season: Season, inp: Inversion, rows: Mapping[tuple[int, int], Row]
) -> None:
    """The D/ST's per-week rates (inputs)."""
    pos = season.pos
    for (c, w), r in rows.items():
        od = r["opp_dst"]
        o = r["opp"]
        if od is None:
            continue
        pl = r["listed_plays"]
        tk = od.get(109, 0.0)
        if not tk:
            continue
        # Completed by the assignment below.
        d = cast(
            DstRates,
            {
                "t": tk / pl,
                "ff": od.get(106, 0.0) / tk,
                "pd": od.get(113, 0.0) / tk,
                "tfl": (od.get(112, 0.0) + od.get(99, 0.0)) / tk,
                "blk": od.get(97, 0.0) / pl,
                "saf": od.get(98, 0.0) / pl,
                "s93": od.get(93, 0.0) / pl,
                "s103": od.get(103, 0.0) / pl,
                "s104": od.get(104, 0.0) / pl,
                "games": od.get(210),
            },
        )
        orow = rows.get((o, w))
        if orow is None:
            d["unlisted_ret"] = [od.get(sid, 0.0) for sid in (101, 102, 114, 115)]
        else:
            listed = {
                p: (st.get(114, 0.0), st.get(115, 0.0))
                for p, st, pts in orow["lines"]
                if pos(p) != K
            }
            ret = return_totals(inp, listed)
            unlisted = []
            for i, sid in enumerate((101, 102, 114, 115)):
                x, v = od.get(sid, 0.0) - ret[i], od.get(sid, 0.0)
                unlisted.append(x if abs(x) > 1e-6 * max(abs(v), 1e-3) else 0.0)
            d["unlisted_ret"] = unlisted
        inp["dst"][(o, w)] = d
