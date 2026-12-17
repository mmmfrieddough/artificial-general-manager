"""How ESPN can be expected to move its projections once it has taken in a
played week's games: each update step it has still to run, applied to the
model inputs read back from its current lines.

A club's game reaches its later-week lines in the steps `Pending` names. The
defences' yardage numbers are re-rated for the whole league at every rate
pass, their touchdown numbers carried to the league's scale at every pass
that takes games in, and every kicker's skill re-rated against the league's
kicks. A step already in the lines is never applied again: applying one twice
misses by more than leaving every step out.
"""

import copy
import math
import statistics
from collections import defaultdict
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from .projection_model import K_YD, L_TD, QB, RB, TE, WR, Inputs, Season, club_core
from .promoted_line import (
    ATTEMPTS,
    CARRIES,
    COMPLETIONS,
    FUMBLES,
    INTERCEPTIONS,
    PASSING_TDS,
    PASSING_YARDS,
    RECEIVING_TDS,
    RECEIVING_YARDS,
    RECEPTIONS,
    RUSHING_TDS,
    RUSHING_YARDS,
    TARGETS,
)

type Stats = Mapping[int, float]

# Fitted on one season's moves by ESPN, each where no exact rule for the input
# was recovered.
TYPED_LEVEL_STEP = 0.12259939879776306  # typed club TD level, per TD of surprise
DEFENCE_STEP = 0.1  # a defence's TD number, per TD it allowed above projection
TYPED_DEFENCE_STEP = 0.08336039808835846  # typed TDs allowed per game, before rounding
OWN_COMPLETIONS = 0.1  # the faced defence's completion number, per rate of surprise
OWN_CARRIES = 0.12662406218974068  # its yards-per-carry number, per yard of surprise
FACED_ATTEMPTS = 0.01254018760236159  # later opponents' attempts, per attempt
FACED_YARDS = 0.034951972136675426  # their passing yards, per yard
FACED_INTERCEPTIONS = 0.006835839963663694  # their interceptions, per interception
CLUB_ATTEMPTS = 0.10842594840782933  # the club's later attempts, per attempt
CLUB_YARDS = 0.06576989933027555  # its passing yards, per yard
CLUB_INTERCEPTIONS = 0.04435544758472238  # its interceptions per attempt, per surprise
YARDS_STEP = {
    WR: 0.0036886838726205074,
    TE: 0.00600691377857609,
    RB: 0.0085803047992541,
}
CARRY_STEP = 0.3  # of the gap between a carry share and the game's
RUSHING_TD_RATE = {QB: 0.05, RB: 0.1, WR: 0.05, TE: 0.0}
RECEIVING_TD_RATE = {RB: 0.05, WR: 0.05, TE: 0.05}
YARDS_PER_CARRY = {QB: 0.012, RB: 0.002129155557486948, WR: 0.0225, TE: 0.0325028}
# Whether a review leaves a club's field-goal level typed: logistic odds on a
# constant, its being typed before, and the rule's distance from the preseason
# level. A typed value blends the rule, the preseason level and the old value.
TYPED_FIELD_GOALS = (-2.633128350702413, 0.48385061682026675, 5.443837720403104)
TYPED_FIELD_GOAL_BLEND = (0.5, 0.3, 0.2)

# Recovered exactly, or clean, from ESPN's lines.
TARGET_STEP, TARGET_SCALE, TARGET_SHRINK = 1.0 / 3.0, 30.0, 12.0
CATCH_SCALE = {RB: 63.0, TE: 64.19622, WR: 65.93271}
CATCH_CAP = 50.0  # season targets past which the catch base follows the season rate
QUARTERBACK_CATCH = {WR: 0.2836318, TE: 0.2074387, RB: 0.0869517}
DROPBACK_CAP, DROPBACK_SCALE = 360.0, 400.0
PASS_SHARE_PRIOR, PASS_SHARE_GROWTH, PASS_SHARE_FLOOR = 8.5, 0.8, 0.45
PLAY_SLOPE = 0.25
PLAY_GRID = 61.354059  # typed play bases sit on this plus whole half plays
TRY_BLEND, TRY_GAMES = 0.7, 285.0
DEFENCE_GAMES, DEFENCE_WEIGHT = 152.0, 570.0
# The completion and yards-per-target numbers carry 7/8 of the re-rating the
# carry number does.
RERATING: Mapping[Literal["dR", "dC", "dY"], float] = {
    "dR": 1.0,
    "dC": 0.875,
    "dY": 0.875 * 7.1320757,
}
FUMBLE_DEFAULT = {RB: 0.008596493, WR: 0.018296964, TE: 0.012168233}
FUMBLE_CAP = 0.02
FIELD_GOAL_VENUE = 0.03  # a kicker's home attempts sit this far over his club's level
PRESEASON_FIELD_GOALS = 1.911635
KICK_VALUE = (0.4, -0.002904901991, 9.141131395e-05)  # per make, yard, square yard
KICK_WINDOW = 40  # own tries a kicker's skill weighs beside the league's mean


@dataclass(frozen=True, slots=True)
class Game:
    """One club's side of one game, counted as ESPN's model counts it."""

    week: int
    opponent: int
    over_at: float
    drives: int
    """Drives holding an offensive play or a field-goal try."""

    passing_tds: int
    rushing_tds: int
    other_tds: int
    two_point_tries: int
    attempts: int
    completions: int
    carries: int
    passing_yards: float
    rushing_yards: float
    interceptions: int
    scrimmage_plays: int
    field_goal_attempts: int
    field_goals: tuple["Kick", ...]
    """Each try whose kicker and distance are known."""


@dataclass(frozen=True, slots=True)
class Kick:
    kicker: int
    distance: int
    made: bool


@dataclass(frozen=True, slots=True)
class Passing:
    """A quarterback's counts in one game, with the plays another player
    snapped left out and the trick passes thrown on his snaps put in."""

    attempts: int
    completions: int
    dropbacks: int
    scrambles: int
    targets: int


@dataclass(frozen=True, slots=True)
class Pending:
    """The steps of a club's game ESPN has still to run."""

    shares: bool
    """Shares, volume, the club's free pass inputs, fumble rates and computed
    field-goal level."""

    rates: bool
    """Rates, and the game's part of the league's re-rating."""

    typed_level: bool
    """The club's touchdown and field-goal levels, where ESPN typed them."""

    typed_defence: bool
    """The touchdown number of the defence the club faced."""

    @property
    def to_come(self) -> bool:
        return self.shares or self.rates or self.typed_level or self.typed_defence


@dataclass(frozen=True, slots=True)
class Played:
    """The league's games and results as of `now`.

    `last_intake`, `last_rerating` and `last_kicker_rerating` are when the
    last pass that took games in, the last one that re-rated the defences and
    the last one that re-rated the kickers started: the league terms in the
    lines were set as of them."""

    week: int
    games: Mapping[int, Mapping[int, Game]]
    """By club, then week, every game so far."""

    passing: Mapping[tuple[int, int], Passing]
    """By quarterback and week."""

    results: Mapping[tuple[int, int], tuple[int, Stats]]
    """By player and week, his club and stat line, every week so far."""

    pregame: Mapping[int, tuple[int, Stats]]
    """By player, his club and his projection for the played week as it
    stood at kickoff."""

    fumble_history: Mapping[int, tuple[float, float]]
    """By player, his touches and fumbles over the seasons before this one
    that ESPN's fumble rate weighs, playoffs included."""

    last_intake: float
    last_rerating: float
    last_kicker_rerating: float
    now: float


def predicted_inputs(
    inputs: Inputs,
    season: Season,
    played: Played,
    pending: Mapping[int, Pending],
    held: Collection[int] = (),
) -> Inputs:
    """The inputs once ESPN has run, for each club with a game in the played
    week, the steps `pending` names, and the league steps every game over
    brings. `held` names defences whose completion number ESPN typed."""
    week = played.week
    pos = season.pos
    out = copy.deepcopy(inputs)
    skill = (QB, RB, WR, TE)

    projected: defaultdict[int, defaultdict[int, float]] = defaultdict(
        lambda: defaultdict(float)
    )
    for player, (club, stats) in played.pregame.items():
        if player > 0 and pos(player) in skill:
            for stat, value in stats.items():
                projected[club][stat] += value
    lines: defaultdict[int, dict[int, Stats]] = defaultdict(dict)
    earlier: defaultdict[int, list[Stats]] = defaultdict(list)
    for (player, w), (club, stats) in played.results.items():
        if w < week:
            earlier[player].append(stats)
        elif w == week and player > 0 and pos(player) in skill and stats:
            lines[club][player] = stats

    def season_sum(player: int, stat: int) -> float:
        return sum(stats.get(stat, 0.0) for stats in earlier[player])

    def kickoff_line(player: int) -> Stats | None:
        line = played.pregame.get(player)
        return None if line is None else line[1]

    clubs = sorted(club for club in pending if week in played.games.get(club, {}))
    histories = {
        club: [played.games[club][w] for w in sorted(played.games[club]) if w <= week]
        for club in clubs
    }
    units = {
        club: [
            u
            for u in inputs["units"]
            if u[0] == club and inputs["units"][u].get("weeks_fit")
        ]
        for club in clubs
    }
    surprises = {
        club: played.games[club][week].passing_tds
        + played.games[club][week].rushing_tds
        - (projected[club][PASSING_TDS] + projected[club][RUSHING_TDS])
        for club in clubs
    }
    for club in clubs:
        steps = pending[club]
        game = played.games[club][week]
        history = histories[club]
        n = len(history)
        total = n * (n + 1) / 2.0
        tds = game.passing_tds + game.rushing_tds
        sums = projected[club]
        surprise = surprises[club]
        faced = game.opponent
        played_lines = lines[club]
        for u in units[club]:
            unit, base = out["units"][u], inputs["units"][u]
            m0, a0 = unit.get("m"), unit.get("a")
            if (
                (steps.shares or steps.typed_level)
                and m0 is not None
                and a0 is not None
            ):
                held_m = _typed_multiplier(m0, [g.drives for g in history[:-1]])
                m1 = (
                    m0
                    if held_m or not steps.shares
                    else ((total - n) * m0 + n * game.drives / 10.0) / total
                )
                if _on_grid(a0, 0.1, 2e-6):
                    a1 = a0 + TYPED_LEVEL_STEP * surprise if steps.typed_level else a0
                elif steps.shares:
                    a1 = (
                        10.0
                        * m1
                        * ((total - n) * a0 / (10.0 * m0) + n * tds / game.drives)
                        / total
                    )
                else:
                    a1 = a0
                unit["m"], unit["a"] = m1, a1
            if steps.rates and tds > 0 and "s" in unit:
                k = PASS_SHARE_PRIOR + PASS_SHARE_GROWTH * sum(
                    g.passing_tds + g.rushing_tds for g in history[:-1]
                )
                unit["s"] = max(
                    (k * unit["s"] + game.passing_tds) / (k + tds), PASS_SHARE_FLOOR
                )
            if not steps.rates:
                continue
            scales = []
            for (c, _), cw in out["cw"].items():
                if c != club or cw["qb"] != u[1]:
                    continue
                d = out["defs"][cw["opp"]]
                t = {
                    p: share / 100.0 * base["tau"] * cw["att"]
                    for p, share in cw["tshare"].items()
                }
                spread = sum(
                    t[p]
                    * (
                        _yards_base(inputs, club, u[1], p)
                        + d.get("dY", 0.0)
                        + K_YD[pos(p)] * t[p]
                    )
                    for p in t
                )
                if spread > 0:
                    scales.append(cw["pass_yards"] / spread)
            scale = statistics.median(scales) if scales else None
            for (c, q, p), receiver in out["rec"].items():
                line, kicked = played_lines.get(p), kickoff_line(p)
                if c != club or q != u[1] or not line or not kicked:
                    continue
                if line.get(TARGETS, 0) <= 0 or kicked.get(TARGETS, 0) <= 0:
                    continue
                rate = kicked.get(RECEPTIONS, 0.0) / kicked[TARGETS]
                receiver["u"] += _catch_step(
                    CATCH_SCALE[pos(p)],
                    rate,
                    (season_sum(p, TARGETS), season_sum(p, RECEPTIONS)),
                    (line[TARGETS], line.get(RECEPTIONS, 0.0)),
                )
                if scale and receiver["y"] is not None:
                    expected = (
                        line[TARGETS]
                        * kicked.get(RECEIVING_YARDS, 0.0)
                        / kicked[TARGETS]
                    )
                    receiver["y"] += (
                        YARDS_STEP[pos(p)]
                        * (line.get(RECEIVING_YARDS, 0.0) - expected)
                        / scale
                    )
        if steps.rates:
            _touchdown_rates(inputs, out, club, played_lines, kickoff_line, pos)
            for p, line in played_lines.items():
                kicked = kickoff_line(p)
                if (
                    p in out["ypc"]
                    and line.get(CARRIES, 0) > 0
                    and kicked
                    and kicked.get(CARRIES, 0) > 0
                ):
                    expected = (
                        line[CARRIES] * kicked.get(RUSHING_YARDS, 0.0) / kicked[CARRIES]
                    )
                    out["ypc"][p] += YARDS_PER_CARRY.get(pos(p), 0.0) * (
                        line.get(RUSHING_YARDS, 0.0) - expected
                    )
        if steps.typed_defence and faced in out["defs"] and "D" in out["defs"][faced]:
            out["defs"][faced]["D"] += DEFENCE_STEP * surprise
        if (
            steps.rates
            and faced in out["defs"]
            and sums[ATTEMPTS] > 0
            and sums[CARRIES] > 0
            and game.attempts > 0
            and game.carries > 0
        ):
            d = out["defs"][faced]
            if "dC" in d and faced not in held:
                rate_gap = (
                    game.completions / game.attempts
                    - sums[COMPLETIONS] / sums[ATTEMPTS]
                )
                d["dC"] += RERATING["dC"] * OWN_COMPLETIONS * rate_gap
            if "dR" in d:
                d["dR"] += OWN_CARRIES * (
                    game.rushing_yards / game.carries
                    - sums[RUSHING_YARDS] / sums[CARRIES]
                )
            for cw in out["cw"].values():
                if cw["opp"] == faced:
                    cw["att"] = max(
                        cw["att"] + FACED_ATTEMPTS * (game.attempts - sums[ATTEMPTS]),
                        1.0,
                    )
                    cw["pass_yards"] += FACED_YARDS * (
                        game.passing_yards - sums[PASSING_YARDS]
                    )
                    cw["int"] = max(
                        cw["int"]
                        + FACED_INTERCEPTIONS
                        * (game.interceptions - sums[INTERCEPTIONS]),
                        0.0,
                    )
        if steps.shares:
            _shares(out, club, played_lines, game, sums, pos)
        if steps.shares or steps.typed_level:
            _field_goals(inputs, out, club, history, units[club], steps)

    _kicker_skill(inputs, out, played)
    then = _league_drives(played.games, played.last_intake)
    now = _league_drives(played.games, played.now)
    _carry_defences(inputs, out, played, then, now)
    _rerate_defences(inputs, out, played, held)
    league_try = _league_try(played)
    for club in clubs:
        steps = pending[club]
        game = played.games[club][week]
        history = histories[club]
        if steps.rates:
            for u in units[club]:
                _dropbacks(inputs, out, u, played, pos)
            tries = sum(g.two_point_tries for g in history)
            scored = sum(g.passing_tds + g.rushing_tds + g.other_tds for g in history)
            if league_try is not None and scored > 0:
                for u in units[club]:
                    out["units"][u]["try"] = (
                        league_try[0] * (1 - league_try[1])
                        + league_try[1] * tries / scored
                    )
        if steps.shares:
            for (player, w), (owner, line) in played.results.items():
                if (
                    w == week
                    and owner == club
                    and player in inputs["phi"]
                    and pos(player) in FUMBLE_DEFAULT
                ):
                    out["phi"][player] = inputs["phi"][player] + _fumble_change(
                        pos(player),
                        played.fumble_history.get(player, (0.0, 0.0)),
                        earlier[player],
                        line,
                    )
            plays = [g.scrimmage_plays + g.passing_tds + g.rushing_tds for g in history]
            if len(plays) >= 2:
                change = _wmean(plays) - _wmean(plays[:-1])
                for u in units[club]:
                    unit, base = out["units"][u], inputs["units"][u]
                    if "P" in unit and not _on_grid(base["P"] - PLAY_GRID, 0.5, 2e-6):
                        unit["P"] = base["P"] + PLAY_SLOPE * change
        if steps.typed_defence and then is not None and now is not None:
            after = out["defs"].get(game.opponent)
            before = inputs["defs"].get(game.opponent)
            if (
                after is not None
                and before is not None
                and "D" in after
                and "D" in before
            ):
                # A typed defence carries its TDs allowed per game on the tenths,
                # and a review moves it by whole tenths.
                typed = (before["D"] + then[1]) * then[0]
                if _on_grid(typed, 0.1, 1e-5):
                    surprise = surprises[club]
                    step = math.floor(TYPED_DEFENCE_STEP * surprise * 10 + 0.5) / 10
                    after["D"] = (round(typed, 1) + step) / now[0] - now[1]
    return out


def _field_goals(
    inputs: Inputs,
    out: Inputs,
    club: int,
    history: Sequence[Game],
    units: Sequence[tuple[int, int]],
    steps: Pending,
) -> None:
    """A club's kickers' attempts once its game is in: a computed field-goal
    level follows the rule over its games, a typed one holds, and at the
    review the level takes its expected value over whether the review leaves
    it typed."""
    rule = 10.0 * _wmean([g.field_goal_attempts / g.drives for g in history])
    multipliers = [m for u in units if (m := out["units"][u].get("m")) is not None]
    for (owner, kicker), kin in out["kickers"].items():
        base = inputs["kickers"][(owner, kicker)]
        home, away = base["home"], base["away"]
        if owner != club or home is None or away is None:
            continue
        multiplier = (home - away) / (2 * FIELD_GOAL_VENUE)
        if multiplier <= 0:
            continue
        level = (home + away) / (2 * multiplier)
        typed = _on_grid(level, 0.1, 2e-5) or abs(level - PRESEASON_FIELD_GOALS) < 2e-5
        if steps.typed_level:
            odds = (
                TYPED_FIELD_GOALS[0]
                + TYPED_FIELD_GOALS[1] * typed
                + TYPED_FIELD_GOALS[2] * abs(rule - PRESEASON_FIELD_GOALS)
            )
            kept = 1.0 / (1.0 + math.exp(-odds))
            value = round(
                TYPED_FIELD_GOAL_BLEND[0] * rule
                + TYPED_FIELD_GOAL_BLEND[1] * PRESEASON_FIELD_GOALS
                + TYPED_FIELD_GOAL_BLEND[2] * level,
                1,
            )
            level = kept * value + (1.0 - kept) * rule
        elif not typed:
            level = rule
        multiplier = multipliers[0] if multipliers else multiplier
        kin["home"] = multiplier * (level + FIELD_GOAL_VENUE)
        kin["away"] = multiplier * (level - FIELD_GOAL_VENUE)


def _kicker_skill(inputs: Inputs, out: Inputs, played: Played) -> None:
    """Every kicker's skill, re-rated from the kicks in the lines to every kick
    over by now. His skill times the window is the league's mean kick value for
    each of the window's tries he has not kicked, plus his own kicks' values and
    a constant of his own; past the window it weighs his own alone, an assumed
    form."""
    before = _kick_terms(played, played.last_kicker_rerating)
    after = _kick_terms(played, played.now)
    for (owner, kicker), kin in out["kickers"].items():
        kin["q"] = (
            inputs["kickers"][(owner, kicker)]["q"]
            + (after(kicker) - before(kicker)) / KICK_WINDOW
        )


def _kick_terms(played: Played, at: float) -> Callable[[int], float]:
    """A kicker's skill times the window, less his own constant, from the
    kicks of games over by `at`."""
    tries: defaultdict[int, list[float]] = defaultdict(list)
    for club in played.games:
        for game in _over(played, club, at):
            for kick in game.field_goals:
                tries[kick.kicker].append(
                    KICK_VALUE[0] * kick.made
                    + KICK_VALUE[1] * kick.distance
                    + KICK_VALUE[2] * kick.distance**2
                )
    values = [v for own in tries.values() for v in own]
    league = sum(values) / len(values) if values else 0.0

    def terms(kicker: int) -> float:
        own = tries.get(kicker, [])
        n = len(own)
        if n <= KICK_WINDOW:
            return (KICK_WINDOW - n) * league + sum(own)
        return KICK_WINDOW * sum(own) / n

    return terms


def _yards_base(inputs: Inputs, club: int, quarterback: int, player: int) -> float:
    """A receiver's yards base, 0 where the yards solve had no row for him."""
    base = inputs["rec"][(club, quarterback, player)]["y"]
    return 0.0 if base is None else base


def _typed_multiplier(value: float, earlier_drives: list[int]) -> bool:
    """Whether a club's drive multiplier is one ESPN typed rather than the
    weighted mean of its drives. A typed one sits on the hundredths, and so does
    a computed one now and then. ESPN's own drive counts differ from public ones
    by a drive in a few games, so only a value further from the public mean than
    one drive in one game moves it is typed."""
    if not earlier_drives or not _on_grid(value, 0.01, 2e-7):
        return False
    n = len(earlier_drives)
    one_drive = 0.1 * n / (n * (n + 1) / 2.0)
    return abs(value - _wmean(earlier_drives) / 10.0) > one_drive + 1e-6


def _wmean(values: Sequence[float]) -> float:
    """The mean weighted 1 to n, the latest heaviest."""
    n = len(values)
    return sum((i + 1) * v for i, v in enumerate(values)) / (n * (n + 1) / 2.0)


def _on_grid(value: float, step: float, tolerance: float) -> bool:
    return abs(value / step - round(value / step)) < tolerance / step


def _catch_step(
    scale: float, rate: float, before: tuple[float, float], game: tuple[float, float]
) -> float:
    """A receiver's catch base step from his targets and catches before the
    game and in it. Past the cap of season targets the base follows his season
    catch rate, and below it his catches above the rate he was projected."""
    targets0, catches0 = before
    targets1, catches1 = targets0 + game[0], catches0 + game[1]
    if targets1 <= CATCH_CAP:
        return (game[1] - game[0] * rate) / scale
    if targets0 >= CATCH_CAP:
        return CATCH_CAP / scale * (catches1 / targets1 - catches0 / targets0)
    return (
        CATCH_CAP / scale * catches1 / targets1
        - catches0 / scale
        - rate * (CATCH_CAP - targets0) / scale
    )


def _touchdown_rates(
    inputs: Inputs,
    out: Inputs,
    club: int,
    played_lines: Mapping[int, Stats],
    kickoff_line: Callable[[int], Stats | None],
    pos: Callable[[int], int],
) -> None:
    """Each receiver's TD base and carrier's TD weight, moved by the game's TDs
    above his projection in the club's TD units."""
    for u in [
        u
        for u in inputs["units"]
        if u[0] == club and inputs["units"][u].get("weeks_fit")
    ]:
        weeks = [
            w for (c, w), cw in inputs["cw"].items() if c == club and cw["qb"] == u[1]
        ]
        if not weeks:
            continue
        cw = inputs["cw"][(club, min(weeks))]
        core = club_core(inputs, club, min(weeks))
        t = {
            p: share / 100.0 * inputs["units"][u]["tau"] * cw["att"]
            for p, share in cw["tshare"].items()
        }
        receiving = sum(
            t[p] * (inputs["rec"][(club, u[1], p)]["a"] + L_TD[pos(p)] * core["ptd"])
            for p in t
        )
        rushing = sum(
            core["car"][p] * inputs["rw"].get((club, u[1], p), 0.0) for p in core["car"]
        )
        for p, line in played_lines.items():
            kicked = kickoff_line(p)
            if kicked is None:
                continue
            if t.get(p, 0) > 0 and core["ptd"] > 0 and pos(p) in RECEIVING_TD_RATE:
                gap = line.get(RECEIVING_TDS, 0.0) - kicked.get(RECEIVING_TDS, 0.0)
                out["rec"][(club, u[1], p)]["a"] += (
                    RECEIVING_TD_RATE[pos(p)] * gap * receiving / (core["ptd"] * t[p])
                )
            key = (club, u[1], p)
            if core["car"].get(p, 0) > 0 and core["rtd"] > 0 and key in out["rw"]:
                gap = line.get(RUSHING_TDS, 0.0) - kicked.get(RUSHING_TDS, 0.0)
                step = (
                    RUSHING_TD_RATE[pos(p)]
                    * gap
                    * rushing
                    / (core["rtd"] * core["car"][p])
                )
                out["rw"][key] = max(out["rw"][key] + step, 0.0)


def _shares(
    out: Inputs,
    club: int,
    played_lines: Mapping[int, Stats],
    game: Game,
    sums: Mapping[int, float],
    pos: Callable[[int], int],
) -> None:
    """Every later week's target and carry shares and free pass inputs moved
    toward the game's."""
    targets = sum(line.get(TARGETS, 0.0) for line in played_lines.values())
    carries = sum(
        line.get(CARRIES, 0.0) for p, line in played_lines.items() if pos(p) != QB
    )
    for (c, _), cw in out["cw"].items():
        if c != club:
            continue
        if targets > 0:
            moved = {}
            for p, share in cw["tshare"].items():
                if p not in played_lines:
                    moved[p] = share
                    continue
                gap = 100.0 * played_lines[p].get(TARGETS, 0.0) / targets - share
                shrink = min(1.0, TARGET_SHRINK / share) if share > 0 else 1.0
                moved[p] = (
                    share + shrink * TARGET_STEP / (1.0 + abs(gap) / TARGET_SCALE) * gap
                )
            total = sum(moved.values())
            cw["tshare"] = {p: v * 100.0 / total for p, v in moved.items()}
        if carries > 0 and cw["cshare"]:
            old = sum(cw["cshare"].values())
            moved = {
                p: share
                + CARRY_STEP
                * (old * played_lines[p].get(CARRIES, 0.0) / carries - share)
                if p in played_lines
                else share
                for p, share in cw["cshare"].items()
            }
            total = sum(moved.values())
            cw["cshare"] = {p: v * old / total for p, v in moved.items()}
        cw["att"] = max(
            cw["att"] + CLUB_ATTEMPTS * (game.attempts - sums[ATTEMPTS]), 1.0
        )
        cw["pass_yards"] = cw["pass_yards"] + CLUB_YARDS * (
            game.passing_yards - sums[PASSING_YARDS]
        )
        if sums[ATTEMPTS] > 0 and game.attempts > 0:
            rate_gap = (
                game.interceptions / game.attempts
                - sums[INTERCEPTIONS] / sums[ATTEMPTS]
            )
            cw["int"] = max(cw["int"] + CLUB_INTERCEPTIONS * rate_gap * cw["att"], 0.0)
        else:
            cw["int"] = max(
                cw["int"]
                + CLUB_INTERCEPTIONS * (game.interceptions - sums[INTERCEPTIONS]),
                0.0,
            )


def _over(played: Played, club: int, at: float) -> list[Game]:
    """The club's games over by `at`, in week order."""
    games = played.games.get(club, {})
    return [games[w] for w in sorted(games) if games[w].over_at <= at]


def _league_games(played: Played, at: float) -> int:
    return sum(len(_over(played, club, at)) for club in played.games) // 2


def _league_drives(
    games: Mapping[int, Mapping[int, Game]], at: float = math.inf
) -> tuple[float, float] | None:
    """The mean over defences of the drives one faces per game, over 10, and ten
    times the mean of the TDs each allowed per drive, over the games over by
    `at`, or nothing before any game is over."""
    per_game: list[float] = []
    per_drive: list[float] = []
    for weeks in games.values():
        faced = [games[g.opponent][g.week] for g in weeks.values() if g.over_at <= at]
        if faced:
            per_game.append(statistics.fmean(f.drives for f in faced) / 10.0)
            per_drive.append(
                sum(f.passing_tds + f.rushing_tds for f in faced)
                / sum(f.drives for f in faced)
            )
    if not per_game:
        return None
    return statistics.fmean(per_game), 10.0 * statistics.fmean(per_drive)


def _carry_defences(
    inputs: Inputs,
    out: Inputs,
    played: Played,
    then: tuple[float, float] | None,
    now: tuple[float, float] | None,
) -> None:
    """Every defence's TD number carried from the league's drives and TDs as of
    the last pass that took games in, `then`, to the games over now."""
    if _league_games(played, played.last_intake) == _league_games(played, played.now):
        return
    if then is None or now is None:
        return
    for defence, d in out["defs"].items():
        d0 = inputs["defs"].get(defence, {})
        if "D" in d and "D" in d0:
            d["D"] += (d0["D"] + then[1]) * then[0] / now[0] - now[1] - d0["D"]


_YARDAGE: Mapping[str, tuple[Callable[[Game], float], Callable[[Game], float]]] = {
    "dR": (lambda g: g.carries, lambda g: g.rushing_yards),
    "dC": (lambda g: g.attempts, lambda g: g.completions),
    "dY": (lambda g: g.attempts, lambda g: g.passing_yards),
}


def _faced_rates(played: Played, at: float) -> dict[tuple[int, str], float]:
    """Per defence and yardage number, the season rate of the clubs it faced,
    weighted 1 to n over its games and by what each game put against it."""
    terms: dict[tuple[int, str], float] = {}
    for key, (volume, value) in _YARDAGE.items():
        season_rate: dict[int, float] = {}
        for club in played.games:
            games = _over(played, club, at)
            total = sum(volume(g) for g in games)
            season_rate[club] = sum(value(g) for g in games) / total if total else 0.0
        for defence in played.games:
            games = _over(played, defence, at)
            faced = [played.games[g.opponent][g.week] for g in games]
            weights = range(1, len(games) + 1)
            weighted = sum(w * volume(f) for w, f in zip(weights, faced, strict=True))
            terms[(defence, key)] = (
                sum(
                    w * volume(f) * season_rate[g.opponent]
                    for w, f, g in zip(weights, faced, games, strict=True)
                )
                / weighted
                if weighted
                else 0.0
            )
    return terms


def _rerate_defences(
    inputs: Inputs, out: Inputs, played: Played, held: Collection[int]
) -> None:
    """Every defence's yardage numbers re-rated on what each club has done since
    the last rate pass."""
    over_then = _league_games(played, played.last_rerating)
    over_now = _league_games(played, played.now)
    if over_then in (0, over_now):
        return
    games_then, games_now = min(over_then, DEFENCE_GAMES), min(over_now, DEFENCE_GAMES)
    rates_then, rates_now = (
        _faced_rates(played, played.last_rerating),
        _faced_rates(played, played.now),
    )
    for defence, d in out["defs"].items():
        d0 = inputs["defs"].get(defence, {})
        for key, weight in RERATING.items():
            if key not in d or key not in d0 or (key == "dC" and defence in held):
                continue
            moved = rates_now[(defence, key)] - rates_then[(defence, key)]
            d[key] += (games_now / games_then - 1.0) * d0[
                key
            ] - weight * games_now / DEFENCE_WEIGHT * moved


def _league_try(played: Played) -> tuple[float, float] | None:
    """The league's 2-point tries per TD and the weight a club's own takes."""
    tries = scored = 0
    for club in played.games:
        for g in _over(played, club, played.now):
            tries += g.two_point_tries
            scored += g.passing_tds + g.rushing_tds + g.other_tds
    if not scored:
        return None
    return tries / scored, min(TRY_BLEND, _league_games(played, played.now) / TRY_GAMES)


def _dropbacks(
    inputs: Inputs,
    out: Inputs,
    unit_key: tuple[int, int],
    played: Played,
    pos: Callable[[int], int],
) -> None:
    """A quarterback's completion base, scramble rate and targets per attempt,
    each a blend of his prior and his season rate weighted by his dropbacks,
    and every receiver's catch base through his completions."""
    week = played.week
    counts = played.passing.get((unit_key[1], week))
    if counts is None or counts.attempts <= 0:
        return
    before = [
        played.passing[(unit_key[1], w)]
        for w in range(1, week)
        if (unit_key[1], w) in played.passing
    ]
    a0 = sum(c.attempts for c in before)
    c0 = sum(c.completions for c in before)
    d0 = sum(c.dropbacks for c in before)
    s0 = sum(c.scrambles for c in before)
    t0 = sum(c.targets for c in before)
    a1, c1, d1 = a0 + counts.attempts, c0 + counts.completions, d0 + counts.dropbacks
    s1, t1 = s0 + counts.scrambles, t0 + counts.targets
    w0, w1 = (
        min(d0, DROPBACK_CAP) / DROPBACK_SCALE,
        min(d1, DROPBACK_CAP) / DROPBACK_SCALE,
    )
    base, unit = inputs["units"][unit_key], out["units"][unit_key]
    completion = _blend(base["qbcp"], c0 / a0 if a0 else 0.0, c1 / a1, w0, w1)
    step = completion - base["qbcp"]
    unit["qbcp"] = base["qbcp"] + step
    unit["rho"] = _blend(base["rho"], s0 / d0 if d0 else 0.0, s1 / d1, w0, w1)
    unit["tau"] = _blend(base["tau"], t0 / a0 if a0 else 0.0, t1 / a1, w0, w1)
    for (c, q, p), receiver in out["rec"].items():
        if (c, q) == unit_key:
            receiver["u"] += (QUARTERBACK_CATCH[pos(p)] - receiver["z"]) * step


def _blend(old: float, before: float, after: float, w0: float, w1: float) -> float:
    """A rate that was (1 - w0) x prior + w0 x `before`, moved to `after` at the
    new weight w1, the prior read back from the old value."""
    prior = (old - w0 * before) / (1 - w0)
    return prior + w1 * (after - prior)


def _fumble_change(
    position: int, history: tuple[float, float], before: list[Stats], line: Stats
) -> float:
    """How far the game moves a player's fumbles per touch."""
    touches0 = sum(s.get(CARRIES, 0.0) + s.get(RECEPTIONS, 0.0) for s in before)
    fumbles0 = sum(s.get(FUMBLES, 0.0) for s in before)
    touches1 = touches0 + line.get(CARRIES, 0.0) + line.get(RECEPTIONS, 0.0)
    fumbles1 = fumbles0 + line.get(FUMBLES, 0.0)
    return _fumble_rate(position, history, (touches1, fumbles1)) - _fumble_rate(
        position, history, (touches0, fumbles0)
    )


def _fumble_rate(
    position: int, history: tuple[float, float], season: tuple[float, float]
) -> float:
    """ESPN's fumbles per touch: a blend of the player's own over earlier
    seasons, this season's and his position's default, weighted by how many
    touches he has."""
    touches, fumbles = history[0] + season[0], history[1] + season[1]
    if touches < 50:
        own, this_season, default = 0.0, 0.0, 1.0
    elif touches < 100:
        own, this_season, default = 0.2, 0.0, 0.8
    elif season[0] >= 50:
        own, this_season, default = 0.3, 0.2, 0.5
    elif touches >= 500:
        own, this_season, default = 0.6, 0.0, 0.4
    else:
        own, this_season, default = 0.3, 0.0, 0.7
    rate = default * FUMBLE_DEFAULT[position]
    if own:
        rate += own * fumbles / touches
    if this_season:
        rate += this_season * season[1] / season[0]
    return min(FUMBLE_CAP, rate)
