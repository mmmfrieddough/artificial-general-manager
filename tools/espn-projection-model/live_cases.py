"""Past games as a live forecast would have met them, one down at a time, and the
play-by-play model's forecast from any of them."""

import csv
import gzip
import itertools
import math
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from functools import cache, cached_property, lru_cache
from pathlib import Path

import numpy as np
from fantasy_engine import play_by_play
from fantasy_engine.game_season import ScoredBatch, points_so_far
from fantasy_engine.nfl_draws import draw_nfl
from fantasy_engine.nfl_model import DEFENSE, Opportunity, Snapshot, defense, totals
from fantasy_engine.play_by_play import simulation
from fantasy_engine.play_by_play.passer import short_runs
from fantasy_engine.position import Position
from fantasy_engine.promoted_passer import LEAD_PASSER
from fantasy_engine.scoring import ScoringRule
from fantasy_engine.win_chance import Starter
from game_cases import ACTORS, player_ids
from games import nflverse_clubs
from model import DST, PA_PTS, QB, RB, TE, WR, YA_PTS, K, Season
from replay import credits, games, prepared, situations, usable
from scorecard import PPR

SEASONS = range(2022, 2027)
RESULT = ("home_score", "away_score", "spread_line", "total_line")
NFLVERSE = ("home_wp", "vegas_home_wp")
"""nflverse's chance that the home team wins, without and with the betting line."""

POSITION = {
    QB: Position.QB,
    RB: Position.RB,
    WR: Position.WR,
    TE: Position.TE,
    K: Position.K,
    DST: Position.DST,
}
EXTRA = (
    *(k for k in ACTORS if k != "receiver_player_id"),
    "posteam_score",
    "defteam_score",
    "td_team",
    "defteam",
    "safety",
    "yards_gained",
    "two_point_conv_result",
    "home_opening_kickoff",
    "time_of_day",
    "play_type",
    "qb_scramble",
    "qb_kneel",
    "out_of_bounds",
    "kickoff_attempt",
    "punt_attempt",
    "punt_blocked",
    "td_player_id",
    "fumbled_1_player_id",
    "defensive_two_point_conv",
    *RESULT,
    "location",
    *NFLVERSE,
)
POINTS = PPR | {
    **dict.fromkeys((19, 26, 44, 97, 98, 206), 2),
    **dict.fromkeys((63, 93, 101, 102, 103, 104), 6),
}
"""ESPN's PPR template, for the stats the game model draws."""

RULES = {stat: ScoringRule(value) for stat, value in (POINTS | PA_PTS | YA_PTS).items()}
# ESPN lists a block for the player who made it too, and pays him nothing.
RULES[97] = ScoringRule(0, {DST: 2})

GOAL_STATS = (0, 3, 4, 20, 64, 23, 24, 25)
"""The first columns of the club totals a draw aims at, and of `metrics`."""

ADJUSTMENTS = ("goals", "gaps", "calibration", "shares", "usage", "injuries", "limited")
"""What `--without` switches off: every change to ESPN's club totals, those to the
gap between the clubs alone, the simulation's own correction toward the totals, each
player's changed share of the work, what his use so far says of the rest, the
injuries to backs, receivers, and tight ends, and the limited roles of those in
doubt."""

CLOCK = ("kickoff", "Q2", "halftime", "Q4", "5:00 left")
LATE = (
    "needs a TD, last 2:00",
    "needs a TD, last 0:30, inside the 20",
    "needs a FG, last 2:00",
    "tied, last 2:00",
    "leads by 1-8, last 2:00",
    "trails by 9-16, last 5:00",
    "4th down, trails by 1-8, last 5:00",
    "17+ apart, Q4",
    "inside the 5",
    "quarterback replaced",
    "quarterback replaced, within 16",
)


def labels(state, quarter, replaced):
    """The situations a down belongs to, all of them known before its snap."""
    t, lead = state.seconds, state.margin
    if quarter == 2:
        yield "Q2"
    if quarter == 3:
        yield "halftime"
    if quarter == 4:
        yield "Q4"
        if abs(lead) >= 17:
            yield "17+ apart, Q4"
    if t <= 300:
        yield "5:00 left"
        if -16 <= lead <= -9:
            yield "trails by 9-16, last 5:00"
        if state.down == 4 and -8 <= lead <= -1:
            yield "4th down, trails by 1-8, last 5:00"
    if t <= 120:
        if -8 <= lead <= -4:
            yield "needs a TD, last 2:00"
            if t <= 30 and state.yardline <= 20:
                yield "needs a TD, last 0:30, inside the 20"
        elif -3 <= lead <= -1:
            yield "needs a FG, last 2:00"
        elif lead == 0:
            yield "tied, last 2:00"
        elif 1 <= lead <= 8:
            yield "leads by 1-8, last 2:00"
    if state.yardline <= 5:
        yield "inside the 5"
    if replaced:
        yield "quarterback replaced"
        if abs(lead) <= 16:
            yield "quarterback replaced, within 16"


def points(lines, positions):
    """Each player's points for both sides' stat lines."""
    return points_so_far(lines, positions, RULES)


def projection(line):
    """A projected line's points. ESPN projects the chance of each band."""
    return sum(v * line.get(k, 0) for k, v in (POINTS | PA_PTS | YA_PTS).items())


def special_teams(row, side, dsts, ids):
    """What kicks, blocks, tries, and safeties give beyond the kicker's own line.
    `side` has the ball, which on a kickoff is the side it is kicked to."""
    punt, kickoff = row["punt_attempt"] == "1", row["kickoff_attempt"] == "1"
    blocked = row["punt_blocked"] == "1" or "blocked" in (
        row["field_goal_result"],
        row["extra_point_result"],
    )
    to = side if kickoff else 1 - side
    if blocked:
        yield to, dsts[to], ((97, 1),)
    if row["defensive_two_point_conv"] == "1":
        yield 1 - side, dsts[1 - side], ((206, 1),)
    if row["safety"] == "1":
        yield 1 - side, dsts[1 - side], ((98, 1),)
    if not (punt or kickoff or blocked):
        return
    receiving = row["posteam"] if kickoff else row["defteam"]
    if row["td_team"] == receiving:
        stat = 93 if blocked else 101 if kickoff else 102
        yield to, dsts[to], ((stat, 1), (105, 1))
        yield 1 - to, dsts[1 - to], ((120, 6),)
        if not blocked:
            yield to, ids.get(row["td_player_id"], 0), ((stat, 1), (105, 1))
    if row["fumble_lost"] == "1" and row["fumbled_1_team"] == receiving:
        yield 1 - to, dsts[1 - to], ((96, 1),)
        yield to, ids.get(row["fumbled_1_player_id"], 0), ((68, 1), (72, 1))


def ledger(row, side, dsts, ids):
    """Who one play credits with what, as (side, player, stats)."""
    yield from special_teams(row, side, dsts, ids)
    for role, _, stats in credits(row):
        if role == DEFENSE:
            yield 1 - side, dsts[1 - side], stats
        else:
            yield side, ids.get(row[ACTORS[role]], 0), stats
    if row["two_point_conv_result"] == "success":
        if row["rush_attempt"] == "1":
            yield side, ids.get(row["rusher_player_id"], 0), ((26, 1),)
        else:
            yield side, ids.get(row["passer_player_id"], 0), ((19, 1),)
            yield side, ids.get(row["receiver_player_id"], 0), ((44, 1),)
    scrimmage = "1" in (row["pass_attempt"], row["rush_attempt"], row["sack"])
    against = []
    if scrimmage and row["two_point_attempt"] != "1":
        against.append((127, int(row["yards_gained"] or 0)))
        if row["td_team"] == row["posteam"]:
            against.append((120, 6))
            if "1" not in (row["pass_touchdown"], row["rush_touchdown"]):
                yield side, ids.get(row["td_player_id"], 0), ((63, 1),)
        elif row["td_team"] == row["defteam"]:
            if row["interception"] == "1":
                against.append((103, 1))
            elif row["fumble_lost"] == "1":
                against.append((104, 1))
    allowed = (
        3 * (row["field_goal_result"] == "made")
        + (row["extra_point_result"] == "good")
        + 2 * (row["two_point_conv_result"] == "success")
    )
    if allowed:
        against.append((120, allowed))
    if against:
        yield 1 - side, dsts[1 - side], tuple(against)


def opportunities(rows, plays):
    for i, (row, play) in enumerate(zip(rows, plays, strict=True)):
        players = {k: pid for _, pid, stats in play for k, _ in stats}
        if not players.keys() & {0, 23, 64}:
            continue
        yield (
            i,
            int(row["posteam"] == row["away_team"]),
            Opportunity(
                int(row["fixed_drive"] or 0),
                passer=players.get(0, 0),
                runner=players.get(23, 0),
                target=players.get(58, 0),
                sack=players.get(64, 0),
                distance=int(row["ydstogo"] or 0),
            ),
        )


@dataclass
class Past:
    """One finished game, ready to be read at any down. Pairs are home, then away."""

    key: str
    kickoff: float
    clubs: tuple
    sides: tuple
    """Each side's projected stat lines, by player."""

    positions: dict
    absent: frozenset
    receives_second: int
    plays: list
    states: list
    """(play index, quarter, state, offense, score, wall time, whether the clock
    runs up to the snap) of each down in regulation."""

    over: float
    """When its last play was run, overtime included."""

    downs: list
    """(play index, side, opportunity) for each offensive snap."""

    score: tuple = (0, 0)
    """The final score, overtime included."""

    line: tuple = (0.0, 0.0)
    """The closing spread, as the points the home team is favored by, and total."""

    neutral: bool = False
    chances: list = field(default_factory=list)
    """nflverse's two chances that the home team wins, at each of `states`."""

    prior_passers: dict = field(default_factory=dict)
    prior_carries: dict = field(default_factory=dict)
    short_runs: tuple = ((), ())
    questionable: frozenset = frozenset()

    @property
    def projected_score(self):
        """Both scores as ESPN projects them, in the points each defense allows."""
        home, away = (side[defense(side)][120] for side in self.sides)
        return away, home

    @property
    def final(self):
        return self.lines(len(self.plays))

    def lines(self, end):
        total = defaultdict(Counter), defaultdict(Counter)
        for side in (0, 1) if end else ():
            # Nothing allowed is a shutout, where a missing count would be no band.
            total[side][defense(self.sides[side])].update({120: 0, 127: 0})
        for play in self.plays[:end]:
            for side, pid, stats in play:
                for k, v in stats:
                    total[side][pid][k] += v
        return total

    def passers(self, end):
        thrown = [], []
        for play in self.plays[:end]:
            for side, pid, stats in play:
                if pid in self.sides[side] and any(k == 0 for k, _ in stats):
                    thrown[side].append(pid)
        return tuple(tuple(t[-3:]) for t in thrown)

    def snapshot(self, index):
        """The game before one of its downs, or before kickoff at None."""
        if index is None:
            state = offense = None
            end, score = 0, (0, 0)
        else:
            end, _, state, offense, score, *_ = self.states[index]
        history = [], []
        for i, side, snap in self.downs:
            if i >= end:
                break
            history[side].append(snap)
        return Snapshot(
            self.key,
            self.sides,
            self.positions,
            state,
            offense,
            score,
            self.lines(end),
            self.passers(end),
            opportunities=tuple(map(tuple, history)),
            prior_passers=self.prior_passers,
            prior_carries=self.prior_carries,
            short_runs=self.short_runs,
            questionable=self.questionable,
        )

    @cached_property
    def marks(self):
        """Where in `states` each situation first arises."""
        found = {}
        starters = [max(s, key=lambda p: s[p][0]) for s in self.sides]
        for index, (end, quarter, state, offense, *_) in enumerate(self.states):
            last = self.passers(end)[offense]
            replaced = (
                len(last) == 3 and len({*last}) == 1 and last[0] != starters[offense]
            )
            for label in labels(state, quarter, replaced):
                found.setdefault(label, index)
        return found

    def at(self, moment):
        """The down being played at a wall time, None before kickoff, and -1 once
        the game is over. Overtime counts as regulation's last down, the latest in
        `states`."""
        if moment < self.kickoff:
            return None
        if moment > self.over:
            return -1
        # A few late plays carry a stamp from much earlier, so what counts is the
        # first down stamped after the moment and not the last one before it.
        later = (i for i, s in enumerate(self.states) if s[5] > moment)
        return (
            next(later, len(self.states)) - 1 if self.states[0][5] <= moment else None
        )


def _moment(text):
    return datetime.fromisoformat(text).timestamp() if text else math.nan


def _paused(before, row):
    """Whether a timeout or the two-minute warning came between two downs of a
    drive. Neither has a row with a club in possession."""
    clubs = ("posteam_timeouts_remaining", "defteam_timeouts_remaining")
    warning = row["game_seconds_remaining"] in ("120", "1920")
    return any(before[k] != row[k] for k in clubs) or (
        warning and before["game_seconds_remaining"] != row["game_seconds_remaining"]
    )


def _still(row, late):
    """Whether the clock stops after a play, as far as the row says."""
    return (
        row["play_type"] not in ("run", "pass", "qb_kneel")
        or (
            row["pass_attempt"] == "1"
            and "1" not in (row["complete_pass"], row["sack"])
        )
        or (late and row["out_of_bounds"] == "1")
    )


@cache
def passer_lines(directory, year):
    path = directory / f"{year}.json.gz"
    if not path.exists():
        return []
    season = Season(path)
    return sorted(
        (week, pid, {int(k): v for k, v in stats.items()})
        for pid, week, source, _, _, stats in season.rows
        if source == 1
        and 1 <= week <= 18
        and season.pos(pid) == QB
        and stats.get("0", 0) >= LEAD_PASSER
    )


def prior_passers(directory, year):
    latest = {}
    for earlier in range(2018, year):
        for _, pid, line in passer_lines(directory, earlier):
            latest[pid] = line
    weeks = {}
    for week, rows in itertools.groupby(passer_lines(directory, year), lambda x: x[0]):
        weeks[week] = latest.copy()
        for _, pid, line in rows:
            latest[pid] = line
    return weeks


@cache
def in_doubt(directory, year):
    """Each week's players who were Questionable and short of a full last practice, or
    none for a season whose injury reports are not in the directory."""
    path = directory / f"injuries-{year}.csv.gz"
    found = defaultdict(set)
    if path.exists():
        ids = player_ids(directory / "players.csv")
        with gzip.open(path, "rt") as f:
            for r in csv.DictReader(f):
                if (
                    r["game_type"] == "REG"
                    and r["report_status"] == "Questionable"
                    and r["practice_status"].strip()[:1] in ("L", "D")
                    and r["gsis_id"] in ids
                ):
                    found[int(r["week"])].add(ids[r["gsis_id"]])
    return found


@cache
def past_season(directory, year):
    """Every week's games, ESPN's final lines, and how many games were left out."""
    ids = player_ids(directory / "players.csv")
    counts = Counter()
    season = Season(directory / f"{year}.json.gz")
    results = defaultdict(dict)
    for pid, week, source, _, club, raw in season.rows:
        # Beyond the team's result, any stat or a game played is an appearance.
        if source == 0 and {int(k) for k in raw} - {155, 156, 157}:
            results[week][pid] = club, Counter({int(k): v for k, v in raw.items()})
    lines = prepared(season)
    clubs = nflverse_clubs(season)
    history = prior_passers(directory, year)
    questionable = in_doubt(directory, year)
    past = defaultdict(list)
    carries = defaultdict(list)
    keepers = defaultdict(list)
    for key, sides, rows in games(directory, season, lines, EXTRA):
        counts["games"] += 1
        week = int(rows[0]["week"])
        if not all(map(usable, sides)):
            counts["left out: projections do not add up"] += 1
            continue
        home, away = (clubs[rows[0][f"{t}_team"]] for t in ("home", "away"))
        # ESPN lists everyone on a roster, projected or not.
        sides = tuple({p: Counter(line) for p, line in side.items()} for side in sides)
        for pid, (club, _) in results[week].items():
            listed = any(pid in side for side in sides)
            if club in (home, away) and not listed and season.pos(pid) != DST:
                sides[club == away][pid] = Counter()
        dsts = [defense(side) for side in sides]
        plays = [
            list(ledger(row, int(row["posteam"] == row["away_team"]), dsts, ids))
            for row in rows
        ]
        states = []
        chances = []
        # The first is the kickoff, which has no down.
        for game, sample in itertools.islice(situations(key, sides, rows), 1, None):
            row, before = rows[sample.start], rows[sample.start - 1]
            seconds = game.state.seconds
            # Going out of bounds stops the clock until the snap only in the last two
            # minutes of the first half and the last five of the second.
            late = seconds <= 300 or 1800 < seconds <= 1920
            running = (
                sample.start > 0
                and before["posteam"] == row["posteam"]
                and before["fixed_drive"] == row["fixed_drive"]
                and not _still(before, late)
                and not _paused(before, row)
            )
            score = int(row["posteam_score"]), int(row["defteam_score"])
            states.append(
                (
                    sample.start,
                    int(row["qtr"]),
                    game.state,
                    sample.first,
                    score[::-1] if sample.first else score,
                    _moment(row["time_of_day"]),
                    running,
                )
            )
            chances.append(tuple(float(row[k]) for k in NFLVERSE))
        downs = list(opportunities(rows, plays))
        dropbacks = Counter(), Counter()
        runners = [], []
        passed = {d.passer or d.sack for _, _, d in downs}
        for i, side, d in downs:
            if passer := d.passer or d.sack:
                dropbacks[side][passer] += 1
            if (
                d.runner
                and d.distance > 0
                and rows[i]["qb_kneel"] != "1"
                and rows[i]["qb_scramble"] != "1"
            ):
                if d.runner not in passed:
                    carries[week].append(((home, away)[side], d.runner, d.distance))
                if d.distance == 1 and rows[i]["down"] in ("3", "4"):
                    runners[side].append(d.runner)
        for side, club in enumerate((home, away)):
            keepers[week].append((club, short_runs(dropbacks[side], runners[side])))
        past[week].append(
            Past(
                key,
                season.game[home, week][2],
                (home, away),
                sides,
                {p: season.pos(p) for side in sides for p in side},
                frozenset(p for side in sides for p in side if p not in results[week]),
                # Set when the home team received the opening kickoff, so the away
                # side, 1, receives the next.
                int(rows[0]["home_opening_kickoff"] == "1"),
                plays,
                states,
                np.nanmax([_moment(row["time_of_day"]) for row in rows]),
                downs,
                tuple(int(rows[0][k]) for k in RESULT[:2]),
                tuple(float(rows[0][k]) for k in RESULT[2:]),
                rows[0]["location"] == "Neutral",
                chances,
                {
                    p: history[week][p]
                    for side in sides
                    for p in side
                    if p in history.get(week, {})
                },
                questionable=frozenset(questionable[week]),
            )
        )
    previous = defaultdict(list)
    earlier = defaultdict(list)
    for week in sorted(past):
        for game in past[week]:
            game.short_runs = tuple(tuple(earlier[club]) for club in game.clubs)
            game.prior_carries = {
                p: tuple(previous[club, p])
                for club, side in zip(game.clubs, game.sides, strict=True)
                for p in side
                if (club, p) in previous
            }
        for club, runs in keepers[week]:
            earlier[club].extend(runs)
        for club, pid, distance in carries[week]:
            previous[club, pid].append(distance)
    return dict(past), results, counts


def without(name, fit):
    """A fit with one of its adjustments switched off."""
    fit = dict(fit)
    if name == "shares":
        for k in ("run", "rec"):
            fit[k] = np.zeros_like(fit[k])
    elif name == "gaps":
        # Zeroing the coefficients instead would aim for two equal clubs.
        fit["gaps"] = np.zeros_like(fit["gaps"])
    elif name == "usage":
        fit["usage"] = np.zeros_like(fit["usage"])
        fit["silence"] = np.zeros_like(fit["silence"])
    elif name == "limited":
        fit["limited"] = np.array([1.0, 0, 0, 0, 0])
    elif name == "injuries":
        fit["hurt"] = np.zeros_like(fit["hurt"])
    return fit


def projected_goals(
    fit, team, defenses, passers, home, prepared=play_by_play.strengths
):
    """The club totals a draw aims at, taken as ESPN projects them."""
    goals, scores, tie = prepared(fit, team, defenses, passers, home)
    goals = goals.copy()
    goals[:, : len(GOAL_STATS)] = team[:, GOAL_STATS]
    return goals, scores, tie


def firmer(times, learn):
    """The simulation's correction with its penalty divided by `times`. Scaling
    the features up by the root is the same as scaling the penalty down."""
    root = math.sqrt(times)

    def correct(z, tied, target):
        beta, premium = learn(root * z, tied, target)
        return root * beta, premium

    return correct


@lru_cache(maxsize=1)
def use_fit(
    year=None,
    directory=None,
    off=(),
    firm=1.0,
    strengths=play_by_play.strengths,
    learn=simulation.learn,
):
    """Have this process draw from one fit, or from the package's choice of its own
    at None, with some of its adjustments switched off."""
    # The package exports a function under this module's name.
    fitted = sys.modules["fantasy_engine.play_by_play.parameters"]
    directory = directory or Path(play_by_play.__file__).parent
    # `parameters` reads its fits from beside its own file.
    fitted.__file__ = str(directory / "parameters.py")

    @cache
    def chosen(season_fit):
        fit, table = fitted.parameters.__wrapped__(year or season_fit)
        for name in off:
            fit = without(name, fit)
        return fit, table

    play_by_play.parameters = chosen
    # The defaults were bound at import, so no call builds on an earlier one's patch.
    play_by_play.strengths = projected_goals if "goals" in off else strengths
    simulation.learn = (
        (lambda z, tied, target: (np.zeros(z.shape[1]), 0.0))
        if "calibration" in off
        else firmer(firm, learn)
    )
    play_by_play._matchup.cache_clear()


@dataclass
class View:
    """What is known and forecast of one game at one moment."""

    past: Past
    left: float
    offense: int | None
    now: dict
    final: dict
    draws: dict
    remaining: tuple
    """Each side's (chance of another touchdown, whether one came, chance of another
    field goal, whether one came), or None once the game is over."""

    def starter(self, pid, projected):
        side = pid not in self.past.sides[0]
        return Starter(
            POSITION[self.past.positions[pid]],
            projected,
            self.now[pid],
            self.left,
            club=self.past.clubs[side],
            facing=self.past.clubs[1 - side],
        )


def forecast(past, index):
    """The model at a down, or at kickoff for None."""
    season, week, away, home = past.key.split("_")
    return play_by_play.Forecast(
        past.snapshot(index),
        season=int(season),
        week=int(week),
        clubs=(home, away),
        neutral=past.neutral,
        receives_second=past.receives_second,
        snap_running=index is not None and past.states[index][-1],
    )


def look(past, index, runs, seed):
    """Forecast from a down or from kickoff, at None, or read the final, at -1."""
    end = past.final
    final = points(end, past.positions)
    if index == -1:
        return View(past, 0.0, None, final, final, final, None)
    snapshot = past.snapshot(index)
    model = forecast(past, index)
    batch = draw_nfl(
        {model.week: [model]},
        runs=runs,
        seed=seed,
        sits={model.week: dict.fromkeys(past.absent, 1.0)},
    )
    ((game, draws),) = ScoredBatch(batch, RULES).points.items()
    now = snapshot.recorded
    remaining = []
    for side in (0, 1):
        # Points allowed count touchdowns by unlisted players too. Past the field
        # goals, six more take a touchdown.
        dst = defense(past.sides[1 - side])
        kicks = sum(
            game.stats[p].get(83, 0) - now[side][p][83] for p in past.sides[side]
        )
        allowed = game.stats[dst][120] - now[1 - side][dst][120]
        # They also count this side's kick returns, which its offense did not score.
        own = defense(past.sides[side])
        allowed = allowed - 6 * sum(
            game.stats[own].get(k, 0) - now[side][own][k] for k in (93, 101, 102)
        )
        happened = totals(end[side])
        happened.subtract(totals(now[side]))
        remaining.append(
            (
                float(np.mean(allowed - 3 * kicks >= 6)),
                happened[4] + happened[25] > 0,
                float(np.mean(kicks > 0)),
                happened[83] > 0,
            )
        )
    state = snapshot.state
    return View(
        past,
        state.seconds / 3600 if state else 1.0,
        snapshot.offense,
        points(now, past.positions),
        final,
        draws,
        remaining,
    )
