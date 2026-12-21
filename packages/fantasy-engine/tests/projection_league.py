"""A synthetic league whose lines ESPN's arithmetic produced from known
inputs: eight clubs in a round robin over six weeks."""

import collections
import copy
from collections.abc import Iterable, Sequence

from fantasy_engine.projection_model import (
    DST_BASE,
    Inputs,
    Season,
    State,
    Team,
    project_week,
)
from fantasy_engine.projection_update import Game

OVER = 3.5 * 3600.0


def finish_games(season: Season) -> None:
    season.finals = {
        key: kickoff + OVER for key, (_, _, kickoff) in season.game.items()
    }


CLUBS = range(1, 9)
WEEKS = [1, 2, 3, 4, 5, 6]
FIT_WEEKS = WEEKS[:-1]
QB, RB1, RB2, WR1, WR2, WR3, TE, KICKER = range(1, 9)
POSITIONS = {QB: 1, RB1: 2, RB2: 2, WR1: 3, WR2: 3, WR3: 3, TE: 4, KICKER: 5}
# slot: (target share, catch base, TD base, yards base)
RECEIVERS = {
    WR1: (26.5, -0.04, 0.45, 3.0),
    WR2: (21.0, -0.07, 0.3, 2.0),
    WR3: (12.5, -0.1, 0.2, 1.0),
    TE: (18.0, 0.0, 0.35, 1.5),
    RB1: (22.0, 0.12, 0.1, -1.0),
}
# slot: (designed-rush share, yards per carry, rushing TD weight)
CARRIERS = {RB1: (55.0, 4.4, 1.0), RB2: (30.5, 4.1, 0.6), QB: (14.5, 5.2, 0.45)}


def player(club: int, slot: int) -> int:
    return 100 * club + slot


def schedule() -> dict[int, list[tuple[int, int]]]:
    """A round robin, {week: [(home, away)]}. Each game goes to the club that
    has hosted fewer, so every club has a home and an away fit week, which its
    kicker's venue values need."""
    rotating = list(CLUBS[1:])
    hosted: collections.Counter[int] = collections.Counter()
    games: dict[int, list[tuple[int, int]]] = {}
    for week in WEEKS:
        order = [CLUBS[0], *rotating]
        games[week] = []
        for i in range(len(order) // 2):
            a, b = order[i], order[-1 - i]
            home, away = (a, b) if hosted[a] <= hosted[b] else (b, a)
            hosted[home] += 1
            games[week].append((home, away))
        rotating = rotating[-1:] + rotating[:-1]
    return games


def league() -> tuple[Season, Inputs]:
    games = schedule()
    teams: dict[str, Team] = {
        str(c): {
            "abbrev": f"C{c}",
            "games": {
                str(week): [(1.8e12 + week * 6.048e8, home, away, False)]
                for week, pairs in games.items()
                for home, away in pairs
                if c in (home, away)
            },
        }
        for c in CLUBS
    }
    players = {
        str(player(c, slot)): (f"{c}-{slot}", position)
        for c in CLUBS
        for slot, position in POSITIONS.items()
    }
    season = Season({"season": 2026, "players": players, "rows": [], "teams": teams})
    finish_games(season)
    inputs: Inputs = {
        "units": {},
        "defs": {},
        "rec": {},
        "ypc": {},
        "rw": {},
        "phi": {},
        "kret": {},
        "pret": {},
        "kickers": {},
        "cw": {},
        "dst": {},
        "dst_line_rank": {},
    }
    for c in CLUBS:
        qb = player(c, QB)
        inputs["units"][(c, qb)] = {
            "weeks_fit": len(FIT_WEEKS),
            "a": 2.1 + 0.07 * (c * 5 % 8),
            "m": 0.8 + 0.04 * (c * 3 % 8),
            "s": 0.55 + 0.02 * c,
            "tau": 0.86 + 0.01 * (c % 3),
            "qbcp": 0.6 + 0.01 * (c * 3 % 5),
            "try": 0.07 + 0.01 * (c % 4),
            "rho": 0.03 + 0.003 * c,
            "P": 60.0 + c,
        }
        inputs["defs"][c] = {
            "D": (c * 37 % 11 - 5) / 20,
            "dC": (c * 5 % 7 - 3) / 100,
            "dY": (c * 3 % 7 - 3) / 4,
            "dR": (c * 2 % 5 - 2) / 10,
        }
        for slot, (_, catch, td, yards) in RECEIVERS.items():
            key = (c, qb, player(c, slot))
            inputs["rec"][key] = {"u": catch, "z": 1.0, "a": td, "y": yards}
        for slot, (_, ypc, weight) in CARRIERS.items():
            inputs["ypc"][player(c, slot)] = ypc + 0.05 * c
            inputs["rw"][(c, qb, player(c, slot))] = weight
        for slot in POSITIONS.keys() - {KICKER}:
            inputs["phi"][player(c, slot)] = 0.004 + 0.001 * slot
        inputs["kret"][player(c, WR3)] = 0.0015
        inputs["pret"][player(c, WR3)] = 0.004
        inputs["kickers"][(c, player(c, KICKER))] = {
            "q": 0.84 + 0.01 * (c % 4),
            "home": 1.9,
            "away": 1.6,
        }
    for week, pairs in games.items():
        for home, away in pairs:
            for c, o, h in ((home, away, 1), (away, home, -1)):
                inputs["cw"][(c, week)] = {
                    "qb": player(c, QB),
                    "opp": o,
                    "h": h,
                    "att": 30.0 + (c * 7 + week * 3) % 9,
                    "sacks": 1.4 + 0.2 * ((c + 2 * week) % 5),
                    "int": 0.6 + 0.05 * ((c + week) % 4),
                    "pass_yards": 215.0 + (c * 13 + week * 7) % 40,
                    "tshare": {player(c, s): v[0] for s, v in RECEIVERS.items()},
                    "cshare": {player(c, s): CARRIERS[s][0] for s in (RB1, RB2)},
                    "qshare": CARRIERS[QB][0],
                    "ret": {player(c, WR3): (40.0 + week, 10.0 + c)},
                    "s45": {},
                    "games": {player(c, slot): 1.0 for slot in POSITIONS},
                    "kicker": player(c, KICKER),
                    "twopt_blank": False,
                }
                inputs["dst"][(c, week)] = {
                    "t": 0.88,
                    "ff": 0.017,
                    "pd": 0.08,
                    "tfl": 0.075,
                    "blk": 0.0011,
                    "saf": 0.0007,
                    "s93": 0.0015,
                    "s103": 0.0008,
                    "s104": 0.0002,
                    "games": 1.0,
                    "unlisted_ret": [0.0, 0.0, 0.0, 0.0],
                }
    return season, inputs


def rerate(inputs: Inputs, clubs: Iterable[int] = CLUBS) -> None:
    """Move these clubs' defence yardage numbers and their kickers' skill, as a
    pass that re-rates the league does."""
    for club in clubs:
        inputs["defs"][club]["dR"] += 0.05
        inputs["kickers"][(club, player(club, KICKER))]["q"] += 0.002


def published(season: Season, inputs: Inputs) -> State:
    state: State = {}
    for week in WEEKS:
        for pid, (stats, points) in project_week(season, inputs, week).items():
            club = DST_BASE - pid if pid < DST_BASE else pid // 100
            state[(pid, week)] = (points, club, stats, 0.0)
    return state


TYPED = range(1, 5)
"""Clubs whose touchdown level and drive multiplier are typed; the rest are
computed by ESPN's rules."""


def drives(club: int, week: int) -> int:
    return 10 + (club + 2 * week) % 5


def touchdowns(club: int, week: int) -> int:
    return 1 + (club + week) % 4


def counted_games(season: Season) -> dict[int, dict[int, Game]]:
    """Every club's side of every game, with the drives and touchdowns
    `by_the_rules` counts."""
    found: dict[int, dict[int, Game]] = {}
    for week, pairs in schedule().items():
        for home, away in pairs:
            for club, opponent in ((home, away), (away, home)):
                found.setdefault(club, {})[week] = Game(
                    week=week,
                    opponent=opponent,
                    over_at=season.game[(club, week)][2] + OVER,
                    drives=drives(club, week),
                    passing_tds=touchdowns(club, week),
                    rushing_tds=0,
                    other_tds=0,
                    two_point_tries=0,
                    attempts=34,
                    completions=22,
                    carries=25,
                    passing_yards=240.0,
                    rushing_yards=105.0,
                    interceptions=1,
                    scrimmage_plays=63,
                    field_goal_attempts=2,
                    field_goals=(),
                )
    return found


def _weighted(values: Sequence[float]) -> float:
    n = len(values)
    return sum((i + 1) * v for i, v in enumerate(values)) / (n * (n + 1) / 2)


def by_the_rules(inputs: Inputs, through: int) -> Inputs:
    """The inputs with every typed club's level on tenths, and each computed
    club's multiplier and level as ESPN's rules give them from its games
    through `through`: the weighted drives over ten, and ten times that times
    the weighted touchdowns per drive."""
    stepped = copy.deepcopy(inputs)
    for (club, _), unit in stepped["units"].items():
        if club in TYPED:
            level = unit["a"]
            assert level is not None
            unit["a"] = round(level, 1)
            continue
        counts = [drives(club, week) for week in range(1, through + 1)]
        tds = [touchdowns(club, week) for week in range(1, through + 1)]
        m = _weighted(counts) / 10
        unit["m"] = m
        unit["a"] = (
            10 * m * _weighted([t / d for t, d in zip(tds, counts, strict=True)])
        )
    return stepped
