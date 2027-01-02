"""Compare live win chances with what then happened, on replayed past weeks.

`run` asks every method the same questions at the same moments and stores one row
per question. `report` scores the stored rows, by situation.
"""

import argparse
import itertools
import math
import random
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from statistics import NormalDist
from zoneinfo import ZoneInfo

import numpy as np
from fantasy_engine.nfl_model import totals
from fantasy_engine.play_by_play import simulation
from fantasy_engine.win_chance import lineup_spread, projected_points, win_chance
from live_cases import (
    ADJUSTMENTS,
    CLOCK,
    GOAL_STATS,
    LATE,
    POINTS,
    POSITION,
    SEASONS,
    forecast,
    look,
    past_season,
    points,
    projection,
    use_fit,
)
from model import DST, QB, RB, TE, WR, K
from replay import TRAIN

EASTERN = ZoneInfo("America/New_York")
MOMENTS = (
    ("Sun 2:00 PM", 0, 14, 0),
    ("Sun 3:15 PM", 0, 15, 15),
    ("Sun 4:15 PM", 0, 16, 15),
    ("Sun 5:30 PM", 0, 17, 30),
    ("Sun 7:00 PM", 0, 19, 0),
    ("Sun 9:30 PM", 0, 21, 30),
    ("Sun 11:00 PM", 0, 23, 0),
    ("Mon 9:30 PM", 1, 21, 30),
    ("Mon 11:00 PM", 1, 23, 0),
)
POOL = {QB: 16, RB: 40, WR: 40, TE: 16, K: 16, DST: 16}
"""How many of each position, by projection, count as startable in a week."""

REFERENCES = {"line": "the line", "espn": "ESPN", "average": "the average"}
"""What a game's final score is set against at kickoff."""

SEATS = (QB, RB, RB, WR, WR, TE, 0, K, DST)
"""One lineup, 0 being a flex."""

NORMAL = NormalDist()


def espn_chance(sides, margin):
    """The chance ESPN's own matchup page works out. Its ceiling for a player is
    1.7 times his projection."""
    boom = [0.7 * sum(s.share_left * s.projection for s in side) for side in sides]
    spread = math.sqrt((boom[0] ** 2 + boom[1] ** 2) / 2)
    if not spread:
        return float(margin > 0)
    return min(0.99, max(0.01, NORMAL.cdf(margin / spread)))


def normal_crps(mean, spread, actual):
    if not spread:
        return abs(actual - mean)
    z = (actual - mean) / spread
    return spread * (
        z * (2 * NORMAL.cdf(z) - 1) + 2 * NORMAL.pdf(z) - 1 / math.sqrt(math.pi)
    )


def crps(draws, actual):
    """The continuous ranked probability score endless draws would have on average."""
    n = len(draws)
    ordered = np.sort(draws)
    gaps = (2 * np.arange(n) + 1 - n) @ ordered
    return float(np.abs(ordered - actual).mean() - gaps / (n * (n - 1)))


def chance_above(draws):
    """How often a draw is above zero, a tie counting as half."""
    return float(np.mean(draws > 0) + 0.5 * np.mean(draws == 0))


def score_centers(game):
    """The home margin and the total that each of `REFERENCES` expects."""
    home, away = game.projected_score
    return np.array([game.line, (home - away, home + away), (0.0, 0.0)])


def score_misses(job):
    """How far a season's final margins and totals landed from each reference."""
    directory, year = job
    rows = []
    for game in itertools.chain(*past_season(directory, year)[0].values()):
        home, away = game.score
        rows.append((home - away, home + away) - score_centers(game))
    return np.array(rows)


class Week:
    def __init__(self, games, year, week, runs, seed):
        self.id = 100 * year + week
        self.runs, self.seed = runs, seed
        self.games = games
        self.projected = {}
        # Which game each player is in, by its place in `games`.
        self.home = {}
        for i, game in enumerate(self.games):
            for side in game.sides:
                for pid, line in side.items():
                    if game.positions[pid] in POSITION and pid not in game.absent:
                        self.projected[pid] = projection(line)
                        self.home[pid] = i
        ranked = defaultdict(list)
        for pid in sorted(self.projected, key=lambda p: (-self.projected[p], p)):
            ranked[self.position(pid)].append(pid)
        self.pool = {k: ranked[k][:n] for k, n in POOL.items()}
        self.startable = {p for group in self.pool.values() for p in group}
        self.views = {}
        self.rows = {name: [] for name in COLUMNS}

    def position(self, pid):
        return self.games[self.home[pid]].positions[pid]

    def view(self, game, index):
        """`index` is a down's place, None at kickoff, and -1 when over."""
        if (game, index) not in self.views:
            self.views[game, index] = look(
                self.games[game], index, self.runs, self.seed
            )
        return self.views[game, index]

    def rng(self, purpose):
        return random.Random(f"{self.seed}/{purpose}/{self.id}")

    def matchup(self, label, sides, views):
        """One row: every method's chance for the first side, and who won."""
        drawn = np.zeros(self.runs)
        starters, truth, left = [], 0.0, 0
        for sign, side in zip((1, -1), sides):
            group = []
            for pid in side:
                view = views[self.home[pid]]
                drawn += sign * view.draws[pid]
                truth += sign * view.final[pid]
                left += view.left > 0
                group.append(view.starter(pid, self.projected[pid]))
            starters.append(group)
        drawn = drawn.round(6)
        side, other = map(projected_points, starters)
        ours = win_chance(*starters, side_points=side, opponent_points=other)
        chance = chance_above(drawn)
        self.rows["matchups"].append(
            (
                self.id,
                label,
                left,
                chance,
                ours.chance,
                espn_chance(starters, ours.margin),
                0.5 + 0.5 * np.sign(round(truth, 6)),
                float(drawn.mean()),
                ours.margin,
                ours.spread,
                truth,
            )
        )

    def lineups(self, rng, allowed, include=()):
        """Two disjoint lineups at random, each of `include` on one of them, or None
        where they cannot be filled."""
        free = {
            k: [p for p in v if p in allowed and p not in include]
            for k, v in self.pool.items()
        }
        queue = list(include)
        sides = []
        for _ in range(2):
            side = []
            for seat in SEATS:
                fits = (RB, WR, TE) if seat == 0 else (seat,)
                seated = next((p for p in queue if self.position(p) in fits), None)
                if seated is not None and rng.random() < 0.5 + 0.5 * bool(sides):
                    queue.remove(seated)
                    side.append(seated)
                    continue
                choices = [p for k in fits for p in free[k]]
                if not choices:
                    return None
                pick = rng.choice(choices)
                free[self.position(pick)].remove(pick)
                side.append(pick)
            sides.append(side)
        rng.shuffle(sides)
        return None if queue else sides

    def pairs(self, purpose, count):
        """Matchups of any startable players, asked again at each moment."""
        rng = self.rng(purpose)
        drawn = (self.lineups(rng, self.startable) for _ in range(count))
        return [sides for sides in drawn if sides]

    def together(self, count):
        """Every game at the same point."""
        pairs = self.pairs("together", count)
        for label in CLOCK:
            views = [
                self.view(i, None if label == "kickoff" else game.marks.get(label, -1))
                for i, game in enumerate(self.games)
            ]
            for sides in pairs:
                self.matchup("all games: " + label, sides, views)

    def sunday(self, count):
        """Each game wherever it was on the clock on the wall."""
        days = Counter(
            datetime.fromtimestamp(g.kickoff, EASTERN).date() for g in self.games
        )
        day = days.most_common(1)[0][0]
        if day.weekday() != 6:
            return
        pairs = self.pairs("sunday", count)
        for label, after, hour, minute in MOMENTS:
            moment = datetime(
                day.year, day.month, day.day, hour, minute, tzinfo=EASTERN
            ) + timedelta(days=after)
            at = [game.at(moment.timestamp()) for game in self.games]
            if after and all(i == -1 for i in at):
                continue
            views = [self.view(i, index) for i, index in enumerate(at)]
            for sides in pairs:
                self.matchup(label, sides, views)

    def closing(self, count):
        """One game left, with one to three starters in it, close enough for them
        to settle the matchup by ESPN's projection."""
        rng = self.rng("closing")
        over = [self.view(i, -1) for i in range(len(self.games))]
        for i, game in enumerate(self.games):
            here = [p for p in self.startable if self.home[p] == i]
            others = {p for p in self.startable if self.home[p] != i}
            for label, index in game.marks.items():
                views = over.copy()
                views[i] = self.view(i, index)
                made = 0
                for _ in range(20 * count):
                    chosen = rng.sample(sorted(here), min(len(here), rng.randint(1, 3)))
                    sides = self.lineups(rng, others, chosen) if chosen else None
                    if sides is None:
                        continue
                    margin = [
                        projected_points(
                            views[self.home[p]].starter(p, self.projected[p])
                            for p in side
                        )
                        for side in sides
                    ]
                    if abs(margin[0] - margin[1]) > 12:
                        continue
                    self.matchup("last game: " + label, sides, views)
                    made += 1
                    if made == count:
                        break

    def games_alone(self, live=True):
        """Each player and each club, by situation."""
        for i, game in enumerate(self.games):
            marks = game.marks if live else {}
            for label, index in (("kickoff", None), *marks.items()):
                view = self.view(i, index)
                for side in (0, 1):
                    ball = -1 if view.offense is None else int(view.offense == side)
                    td, scored, fg, kicked = view.remaining[side]
                    team = totals(game.sides[side])
                    self.rows["teams"].append(
                        (
                            self.id,
                            label,
                            ball,
                            td,
                            1 - math.exp(-view.left * (team[4] + team[25])),
                            scored,
                            fg,
                            1 - math.exp(-view.left * team[83]),
                            kicked,
                        )
                    )
                    for pid in game.sides[side]:
                        if pid in self.startable:
                            self.player(label, ball, view, pid)

    def final_scores(self, misses):
        """Each game's winner, margin, and total, by situation. `misses` holds past
        games' distances from each reference."""
        for game in self.games:
            late = (i for i, s in enumerate(game.states) if s[2].seconds <= 120)
            moments = {"kickoff": None, **game.marks, "2:00 left": next(late, None)}
            home, away = game.score
            actual = home - away, home + away
            for label, index in moments.items():
                if index is None and label != "kickoff":
                    continue
                drawn = forecast(game, index).scores(range(self.runs), self.seed)
                margin, total = drawn[:, 0] - drawn[:, 1], drawn.sum(1)
                row = [self.id, label, chance_above(margin)]
                for draws, real in zip((margin, total), actual):
                    low, high = np.quantile(draws, (0.1, 0.9))
                    row += draws.mean(), low, high, crps(draws, real), real
                row += (math.nan,) * 2 if index is None else game.chances[index]
                for i, center in enumerate(score_centers(game)):
                    if index is not None:
                        row += (math.nan,) * 3
                        continue
                    margins, sums = (center + misses[:, i]).T
                    row += (
                        chance_above(margins),
                        crps(margins, actual[0]),
                        crps(sums, actual[1]),
                    )
                self.rows["games"].append(row)

    def player(self, label, ball, view, pid):
        position = self.position(pid)
        projected = self.projected[pid]
        starter = view.starter(pid, projected)
        mean = projected_points([starter])
        spread = lineup_spread([starter])
        draws, actual = view.draws[pid], view.final[pid]
        low, high = np.quantile(draws, (0.1, 0.9))
        self.rows["players"].append(
            (
                self.id,
                label,
                ball,
                pid,
                position,
                projected,
                view.now[pid],
                float(draws.mean()),
                mean,
                actual,
                crps(draws, actual),
                normal_crps(mean, spread, actual),
                normal_crps(mean, 0.7 * view.left * projected, actual),
                float(low),
                float(high),
                float(draws.std()),
            )
        )


COLUMNS = {
    "matchups": "week label left model formula espn won model_margin margin spread "
    "actual",
    "players": "week label ball player position projected now model prorated "
    "actual crps formula_crps espn_crps low high spread",
    "teams": "week label ball td clock_td scored fg clock_fg kicked",
    "games": "week label chance margin margin_low margin_high margin_crps real_margin "
    "total total_low total_high total_crps real_total nflverse nflverse_line "
    + " ".join(f"{r}_chance {r}_margin_crps {r}_total_crps" for r in REFERENCES),
}


def replay(job):
    games, year, week, runs, setting, kinds, count, misses = job
    use_fit(*setting)
    one = Week(games, year, week, runs, seed=5)
    if "alone" in kinds or "pregame" in kinds:
        one.games_alone(live="alone" in kinds)
    if "together" in kinds:
        one.together(count)
    if "sunday" in kinds:
        one.sunday(count)
    if "closing" in kinds:
        one.closing(max(1, count // 10))
    if "scores" in kinds:
        one.final_scores(misses)
    return one.rows


COUNTS = (1000, 2000, 4000, 10000)
GRID, BINS = 0.02, 2**15
"""Points a bin of a margin spans, fine enough to hold every score exactly."""


def every_pairing(parts):
    """The chance a sum of independent parts is above zero, over every way of
    putting one run of each beside the others."""
    product = np.ones(BINS // 2 + 1, complex)
    for part in parts:
        bins = np.rint(part / GRID).astype(int) % BINS
        product *= np.fft.rfft(np.bincount(bins, minlength=BINS) / len(part))
    total = np.fft.irfft(product, BINS)
    # Bins wrap around, so the upper half holds the sums below zero.
    return total[1 : BINS // 2].sum() + total[0] / 2


def steadiness(job):
    """Each matchup's chance from one sample, by run count and method."""
    games, year, week, setting, repeat = job
    use_fit(*setting)
    one = Week(games, year, week, max(COUNTS), repeat)
    views = [
        one.view(i, game.marks.get("halftime", -1)) for i, game in enumerate(games)
    ]
    # Every sample is asked about the same matchups.
    one.seed = 0
    rows = []
    for first, second in one.pairs("steady", 60):
        parts = defaultdict(lambda: np.zeros(one.runs))
        for sign, side in ((1, first), (-1, second)):
            for pid in side:
                parts[one.home[pid]] += sign * views[one.home[pid]].draws[pid]
        parts = [parts[i] for i in sorted(parts)]
        halves = sum(parts[::2]), sum(parts[1::2])
        row = []
        for n in COUNTS:
            together = sum(parts)[:n].round(6)
            row.append(
                (
                    np.mean(together > 0) + np.mean(together == 0) / 2,
                    every_pairing([half[:n] for half in halves]),
                    every_pairing([part[:n] for part in parts]),
                )
            )
        rows.append(row)
    return np.array(rows)


def steady(args):
    weeks = ((2023, 6), (2024, 12), (2025, 4), (2026, 8))
    jobs = [
        (
            past_season(args.directory, year)[0][week],
            year,
            week,
            (year if args.fits else None, args.fits),
            repeat,
        )
        for year, week in weeks
        for repeat in range(args.repeats)
    ]
    with ProcessPoolExecutor(args.processes) as pool:
        samples = list(pool.map(steadiness, jobs))
    chances = np.concatenate(
        [
            np.stack(samples[i : i + args.repeats], 1)
            for i in range(0, len(samples), args.repeats)
        ]
    )
    even = abs(chances[:, :, -1, 2].mean(1) - 0.5) < 0.25
    spread = 100 * np.sqrt(chances[even].var(1, ddof=1).mean(0))
    print(
        f"Halftime, {even.sum()} matchups between 25% and 75%: percentage points,"
        " one standard deviation"
    )
    print(f"{'runs':>6} {'as drawn':>9} {'two parts':>10} {'every game':>11}")
    for n, row in zip(COUNTS, spread):
        print(f"{n:6} {row[0]:9.2f} {row[1]:10.2f} {row[2]:11.2f}")


def agreement(directory, year):
    """How often the rebuilt final points equal those of ESPN's final lines."""
    past, results, counts = past_season(directory, year)
    same = defaultdict(list)
    for week, played in past.items():
        official = {pid: line for pid, (_, line) in results[week].items()}
        for game in played:
            ours = points(game.final, game.positions)
            theirs = points((official,), game.positions)
            for side in game.sides:
                for pid, line in side.items():
                    if pid in theirs and projection(line) >= 5:
                        same[POSITION[game.positions[pid]].name].append(
                            abs(ours[pid] - theirs[pid])
                        )
    return (
        year,
        counts,
        {k: (len(v), np.mean(np.array(v) < 0.05), np.mean(v)) for k, v in same.items()},
    )


def run(args):
    years = args.year or [2022, 2023, 2024, 2025]
    kinds = args.kind or ["alone", "together", "sunday", "closing", "scores"]
    jobs = [
        (
            games,
            year,
            week,
            args.runs,
            (
                args.fit or (year if args.fits else None),
                args.fits,
                tuple(args.without or ()),
                args.firmer,
            ),
            kinds,
            args.matchups,
        )
        for year in years
        for week, games in sorted(past_season(args.directory, year)[0].items())
    ]
    tables = {name: [] for name in COLUMNS}
    with ProcessPoolExecutor(args.processes) as pool:
        misses = None
        if "scores" in kinds:
            seasons = pool.map(score_misses, [(args.directory, y) for y in TRAIN])
            misses = np.concatenate(list(seasons))
        for rows in pool.map(replay, ((*job, misses) for job in jobs)):
            for name, found in rows.items():
                tables[name] += found
    out = {}
    for name, rows in tables.items():
        for column, values in zip(COLUMNS[name].split(), zip(*rows)):
            out[f"{name}.{column}"] = np.array(values)
    np.savez_compressed(args.out, runs=args.runs, **out)
    print({k: len(v) for k, v in tables.items()}, "->", args.out)


def clustered(weeks, values):
    """A mean over the rows with its 95% half-width, whole weeks at a time."""
    mean = values.mean()
    _, index = np.unique(weeks, return_inverse=True)
    sums = np.bincount(index, values - mean)
    n = len(sums)
    if n < 2:
        return mean, math.nan
    return mean, 1.96 * math.sqrt(n / (n - 1) * (sums**2).sum()) / len(values)


def shown(pair, digits=4):
    return f"{pair[0]:+.{digits}f} ± {pair[1]:.{digits}f}"


class Stored:
    """The rows of one run."""

    def __init__(self, path, years=()):
        stored = np.load(path)
        self.runs = int(stored["runs"])
        self.tables = {
            name: {c: stored[f"{name}.{c}"] for c in columns.split()}
            for name, columns in COLUMNS.items()
            if f"{name}.week" in stored
        }
        for name, table in self.tables.items():
            if years:
                self.tables[name] = self.pick(
                    name, np.isin(table["week"] // 100, years)
                )

    def pick(self, name, keep):
        return {c: v[keep] for c, v in self.tables[name].items()}

    def brier(self, chance, happened):
        """The squared error a chance from endless runs would have on average."""
        return (chance - happened) ** 2 - chance * (1 - chance) / (self.runs - 1)


def matchup_line(name, stored, keep):
    rows = stored.pick("matchups", keep)
    if len(rows["won"]) < 50:
        return
    model = stored.brier(rows["model"], rows["won"])
    text = f"{name:48} {len(model):6} {model.mean():7.4f}"
    for rival in ("formula", "espn"):
        other = (rows[rival] - rows["won"]) ** 2
        text += f" | {other.mean():.4f} {shown(clustered(rows['week'], model - other))}"
    # What the formula would score around the model's expected margin.
    centered = [
        NORMAL.cdf(margin / spread) if spread else float(margin > 0)
        for margin, spread in zip(rows["model_margin"], rows["spread"])
    ]
    text += f" | {((np.array(centered) - rows['won']) ** 2).mean():.4f}"
    for margin in ("model_margin", "margin"):
        text += f" | {abs(rows[margin] - rows['actual']).mean():5.2f}"
    print(text)


def pooled(label):
    """Which rows belong to each way of asking about a matchup."""
    return {
        "all games at one point": np.char.startswith(label, "all"),
        "a real Sunday and Monday": np.char.startswith(label, "Sun")
        | np.char.startswith(label, "Mon"),
        "one game left": np.char.startswith(label, "last"),
    }


def matchup_report(stored, table):
    left = table["left"]
    print(
        "\nMATCHUPS. Brier score of the model; of our formula, and the model's less it;"
        " the same for ESPN's; our formula around the model's margin; mean error of the"
        " margin, model then formula"
    )
    for label in dict.fromkeys(table["label"]):
        matchup_line(label, stored, (table["label"] == label) & (left > 0))
    groups = pooled(table["label"])
    favorite = np.maximum(table["formula"], 1 - table["formula"])
    started = table["label"] != "all games: kickoff"
    for name, group in groups.items():
        for low, high in ((0.5, 0.65), (0.65, 0.85), (0.85, 0.97), (0.97, 1.01)):
            near = group & started & (favorite >= low) & (favorite < high) & (left > 0)
            matchup_line(f"{name}, formula's favorite {low:.0%}+", stored, near)
    for low, high in ((1, 1), (2, 2), (3, 3), (4, 6), (7, 18)):
        few = groups["a real Sunday and Monday"] & (left >= low) & (left <= high)
        matchup_line(f"Sunday and Monday, {low}-{high} starters left", stored, few)
    for rival in ("formula", "espn"):
        print(
            f"\nWHERE THE MODEL AND {rival.upper()} DIFFER, on the side the model likes more"
        )
        print(
            f"{'':28} {'apart by':>9} {'rows':>6} {'share':>6} {'model':>6} {rival:>7} {'won':>13}  model's Brier less its"
        )
        for name, group in groups.items():
            rows = stored.pick("matchups", group & (left > 0))
            gap = rows["model"] - rows[rival]
            for low, high in ((0, 0.05), (0.05, 0.1), (0.1, 0.2), (0.2, 1.1)):
                keep = (abs(gap) >= low) & (abs(gap) < high)
                if keep.sum() < 50:
                    continue
                flip = gap[keep] < 0
                a, b, y = (
                    np.where(flip, 1 - rows[k][keep], rows[k][keep])
                    for k in ("model", rival, "won")
                )
                week = rows["week"][keep]
                won = clustered(week, y)
                better = clustered(week, stored.brier(a, y) - (b - y) ** 2)
                print(
                    f"{name:28} {low:4.0%}+     {keep.sum():6} {keep.mean():6.1%} {a.mean():6.1%} {b.mean():7.1%}"
                    f" {won[0]:6.1%} ± {won[1]:4.1%}  {shown(better)}"
                )
    print("\nCALIBRATION. Favorites by stated chance: stated, won")
    for name, group in groups.items():
        rows = stored.pick("matchups", group & (left > 0))
        for method in ("model", "formula", "espn"):
            p = np.where(rows[method] < 0.5, 1 - rows[method], rows[method])
            y = np.where(rows[method] < 0.5, 1 - rows["won"], rows["won"])
            cells = []
            for low in (0.5, 0.6, 0.7, 0.8, 0.9, 0.97):
                high = {0.9: 0.97, 0.97: 1.01}.get(low, low + 0.1)
                keep = (p >= low) & (p < high)
                if keep.sum() >= 50:
                    won = clustered(rows["week"][keep], y[keep])
                    cells.append(f"{p[keep].mean():.1%} {won[0]:.1%}±{won[1]:.1%}")
            print(f"{name:28} {method:8} " + " | ".join(cells))


def team_report(stored, table):
    print(
        "\nDRIVES AND CLUBS. Chance of another touchdown, then field goal: model, prorated projection, happened"
    )
    for label in dict.fromkeys(table["label"]):
        for ball in (1, 0) if label != "kickoff" else (-1,):
            rows = stored.pick(
                "teams", (table["label"] == label) & (table["ball"] == ball)
            )
            if len(rows["td"]) < 20:
                continue
            text = f"{label:40} {({1: 'offense', 0: 'defense', -1: 'both'})[ball]:8} {len(rows['td']):5}"
            for chance, clock, event in (
                ("td", "clock_td", "scored"),
                ("fg", "clock_fg", "kicked"),
            ):
                y = rows[event].astype(float)
                real = clustered(rows["week"], y)
                gain = clustered(
                    rows["week"], stored.brier(rows[chance], y) - (rows[clock] - y) ** 2
                )
                text += f" | {rows[chance].mean():6.1%} {rows[clock].mean():6.1%} {real[0]:6.1%} ± {real[1]:4.1%}  Brier {shown(gain, digits=3)}"
            print(text)


def extreme_report(stored, table):
    """Whether what a club is all but given or denied late in a game holds up."""
    print("\nLAST FIVE MINUTES AND LATER, clubs by stated chance: stated, happened")
    late = np.isin(table["label"], [name for name in LATE if ", last" in name])
    for method, event in (
        ("td", "scored"),
        ("clock_td", "scored"),
        ("fg", "kicked"),
        ("clock_fg", "kicked"),
    ):
        cells = []
        for low, high in itertools.pairwise(
            (0, 0.01, 0.03, 0.1, 0.25, 0.5, 0.75, 1.01)
        ):
            rows = stored.pick(
                "teams", late & (table[method] >= low) & (table[method] < high)
            )
            if len(rows["week"]) >= 20:
                real = clustered(rows["week"], rows[event].astype(float))
                cells.append(
                    f"{rows[method].mean():.1%} {real[0]:.1%}±{real[1]:.1%} of {len(rows['week'])}"
                )
        print(f"{method:9}" + " | ".join(cells))


def player_report(stored, table):
    print(
        "\nPLAYERS. Points still to come: model, prorated, actual; CRPS: model, formula, ESPN; the model's less the formula's; in its middle 80%; its spread and that of its misses"
    )
    kinds = {
        "skill": (QB, RB, WR, TE),
        "not QB": (RB, WR, TE),
        "QB": (QB,),
        "RB": (RB,),
        "WR": (WR,),
        "TE": (TE,),
        "K": (K,),
        "DST": (DST,),
    }
    for label in dict.fromkeys(table["label"]):
        for ball in (1, 0) if label != "kickoff" else (-1,):
            for kind, positions in kinds.items():
                keep = (
                    (table["label"] == label)
                    & (table["ball"] == ball)
                    & np.isin(table["position"], positions)
                )
                rows = stored.pick("players", keep)
                if len(rows["model"]) < 40:
                    continue
                now = rows["now"]
                gap = clustered(rows["week"], rows["model"] - rows["actual"])
                inside = np.mean(
                    (rows["low"] <= rows["actual"]) & (rows["actual"] <= rows["high"])
                )
                print(
                    f"{label:36} {({1: 'offense', 0: 'defense', -1: 'both'})[ball]:8} {kind:6} {len(now):6}"
                    f" {np.mean(rows['model'] - now):6.2f} {np.mean(rows['prorated'] - now):6.2f} {np.mean(rows['actual'] - now):6.2f}"
                    f"  off {shown(gap, digits=2)} | {rows['crps'].mean():6.3f} {rows['formula_crps'].mean():6.3f} {rows['espn_crps'].mean():6.3f}"
                    f" {shown(clustered(rows['week'], rows['crps'] - rows['formula_crps']), digits=3)} | {inside:.0%}"
                    f" {np.sqrt(np.mean(rows['spread'] ** 2)):5.2f} {np.std(rows['actual'] - rows['model']):5.2f}"
                )


def level_report(stored, table):
    """Kickoff points by how high ESPN projects a player, season by season."""
    print(
        "\nLEVELS AT KICKOFF, QB RB WR TE: players, ESPN, model, actual, the model's error"
    )
    skill = (table["label"] == "kickoff") & (table["position"] < K)
    years = table["week"] // 100
    for low, high in ((19, 99), (16, 19), (13, 16), (10, 13)):
        band = skill & (table["projected"] >= low) & (table["projected"] < high)
        for year in (*np.unique(years), 0):
            rows = stored.pick("players", band & ((years == year) | (year == 0)))
            if len(rows["model"]) < 20:
                continue
            error = clustered(rows["week"], rows["model"] - rows["actual"])
            print(
                f"{low}+ {year or 'all'}  {len(rows['model']):5} {rows['projected'].mean():5.1f}"
                f" {rows['model'].mean():5.1f} {rows['actual'].mean():5.1f}  {shown(error, digits=2)}"
            )


def seasons(stored, keep):
    """A table of games' rows for each season, then for all of them."""
    years = stored.tables["games"]["week"] // 100
    for year in np.unique(years):
        yield year, stored.pick("games", keep & (years == year))
    if len(np.unique(years)) > 1:
        yield "all", stored.pick("games", keep)


def kickoff_score_report(stored, table):
    print(
        "\nFINAL SCORES AT KICKOFF. Brier score of the winner and CRPS of the home margin"
        " and the total: the model's, then the model's less that of "
        + ", ".join(REFERENCES.values())
    )
    kickoff = table["label"] == "kickoff"
    for year, rows in seasons(stored, kickoff):
        week, won = rows["week"], 0.5 + 0.5 * np.sign(rows["real_margin"])
        for name in ("winner", "margin", "total"):
            if name == "winner":
                loss = stored.brier(rows["chance"], won)
                others = [(rows[f"{r}_chance"] - won) ** 2 for r in REFERENCES]
            else:
                loss = rows[f"{name}_crps"]
                others = [rows[f"{r}_{name}_crps"] for r in REFERENCES]
            text = " | ".join(shown(clustered(week, loss - o)) for o in others)
            print(f"{year!s:5} {name:7} {len(won):5} {loss.mean():7.4f} | {text}")
    print(
        "\nAgainst the result: forecast, happened, and the forecast's mean error; points"
        " that went with one more point of forecast"
    )
    for year, rows in seasons(stored, kickoff):
        for name in ("margin", "total"):
            said, real = rows[name], rows[f"real_{name}"]
            slope = borne_out(rows["week"], said - said.mean(), real - real.mean())
            print(
                f"{year!s:5} {name:7} {said.mean():6.2f} {real.mean():6.2f}"
                f" {shown(clustered(rows['week'], said - real), digits=2)}"
                " | {:.2f} ({:.2f} to {:.2f})".format(*slope)
            )


def live_score_report(stored, table):
    print(
        "\nFINAL SCORES BY SITUATION. Brier score of the winner: the model's; nflverse's"
        " without the line, and the model's less it; the same with the line. For the home"
        " margin, then the total: CRPS, average miss, mean error, in its middle 80%"
    )
    for label in dict.fromkeys(table["label"]):
        groups = list(seasons(stored, table["label"] == label))
        # A late situation is too rare to split by season.
        for year, rows in groups[-1:] if label in LATE else groups:
            if len(rows["week"]) < 50:
                continue
            week, won = rows["week"], 0.5 + 0.5 * np.sign(rows["real_margin"])
            loss = stored.brier(rows["chance"], won)
            text = f"{label:36} {year!s:5} {len(won):5} {loss.mean():.4f}"
            for rival in ("nflverse", "nflverse_line") if label != "kickoff" else ():
                other = (rows[rival] - won) ** 2
                text += f" | {other.mean():.4f} {shown(clustered(week, loss - other))}"
            for name in ("margin", "total"):
                miss = rows[name] - rows[f"real_{name}"]
                inside = np.mean(
                    (rows[f"{name}_low"] <= rows[f"real_{name}"])
                    & (rows[f"real_{name}"] <= rows[f"{name}_high"])
                )
                text += (
                    f" | {rows[f'{name}_crps'].mean():6.3f} {abs(miss).mean():5.2f}"
                    f" {shown(clustered(week, miss), digits=2)} {inside:.0%}"
                )
            print(text)


def borne_out(weeks, moves, misses):
    """How much of each move the results went on to make, from nothing at 0 to all
    of it at 1, with a 95% interval from resampling weeks."""
    _, index = np.unique(weeks, return_inverse=True)
    top, bottom = np.bincount(index, moves * misses), np.bincount(index, moves**2)
    chosen = np.random.default_rng(0).integers(len(top), size=(1000, len(top)))
    drawn = top[chosen].sum(1) / bottom[chosen].sum(1)
    return top.sum() / bottom.sum(), *np.quantile(drawn, (0.025, 0.975))


def compare(args):
    """Two runs on the same questions: what the first says beyond the second."""
    one, two = (Stored(path) for path in (args.first, args.second))
    moment = args.moment
    a, b = (
        s.pick("players", s.tables["players"]["label"] == moment) for s in (one, two)
    )
    if not np.array_equal(a["player"], b["player"]):
        raise ValueError("the runs do not hold the same players")
    print(
        f"PLAYERS, {moment}, first less second: CRPS; error of each; share of its moves borne out"
    )
    skill = a["position"] < K
    groups = {
        "QB RB WR TE": skill,
        "projected 19+": skill & (a["projected"] >= 19),
        **{POSITION[p].name: a["position"] == p for p in POSITION},
    }
    against = {"second": b["model"], "ESPN": a["prorated"]}
    for name, keep in groups.items():
        week, actual = a["week"][keep], a["actual"][keep]
        text = f"{name:14} {keep.sum():6}  {shown(clustered(week, (a['crps'] - b['crps'])[keep]), digits=3)}"
        for rows in (a, b):
            text += (
                f" | {shown(clustered(week, rows['model'][keep] - actual), digits=2)}"
            )
        for rival, values in against.items():
            moves = a["model"][keep] - values[keep]
            if moves.any():
                text += " | from {} {:.2f} ({:.2f} to {:.2f})".format(
                    rival, *borne_out(week, moves, actual - values[keep])
                )
        print(text)
    if "matchups" not in one.tables or "matchups" not in two.tables:
        return
    print("\nMATCHUPS, Brier score, first less second")
    a, b = one.tables["matchups"], two.tables["matchups"]
    asked = [
        {label: t["label"] == label for label in dict.fromkeys(b["label"])}
        | pooled(t["label"])
        for t in (a, b)
    ]
    for name in asked[1]:
        x, y = (
            one.pick("matchups", asked[0][name] & (a["left"] > 0)),
            two.pick("matchups", asked[1][name] & (b["left"] > 0)),
        )
        if len(x["won"]) and np.array_equal(x["actual"], y["actual"]):
            gain = one.brier(x["model"], x["won"]) - two.brier(y["model"], y["won"])
            print(
                f"{name:48} {len(gain):6} {shown(clustered(x['week'], gain), digits=5)}"
            )


def club_totals(job):
    games, year, week, setting = job
    use_fit(*setting)
    worth = {
        i: POINTS[stat] for i, stat in enumerate(GOAL_STATS) if stat in (3, 4, 24, 25)
    }
    rows = []
    for past in games:
        game = forecast(past, None)
        drawn = np.mean(
            [
                simulation.metrics(
                    *game.paths(block, 5),
                    simulation.BLOCK,
                ).mean(0)
                for block in range(6)
            ],
            axis=0,
        )
        final = past.final
        for side in (0, 1):
            rows.append(
                (
                    100 * year + week,
                    *(
                        sum(v * club[GOAL_STATS[i]] for i, v in worth.items())
                        for club in (totals(past.sides[side]), totals(final[side]))
                    ),
                    *(
                        sum(v * club[i] for i, v in worth.items())
                        for club in (game.matchup.goals[side], drawn[side])
                    ),
                )
            )
    return rows


def clubs(args):
    jobs = [
        (
            games,
            year,
            week,
            (year if args.fits else None, args.fits, (), args.firmer),
        )
        for year in args.year or SEASONS
        for week, games in sorted(past_season(args.directory, year)[0].items())
    ]
    with ProcessPoolExecutor(args.processes) as pool:
        rows = np.array([row for found in pool.map(club_totals, jobs) for row in found])
    week, projected, real, aim, drawn = rows.T
    print(f"{len(rows)} clubs' passing and rushing points at kickoff")
    order = np.argsort(projected)
    seventh = len(rows) // 7
    for name, keep in (
        ("all", order),
        ("top seventh", order[-seventh:]),
        ("bottom seventh", order[:seventh]),
    ):
        happened = clustered(week[keep], real[keep])
        print(
            f"{name:15} ESPN {projected[keep].mean():.1f}, aim {aim[keep].mean():.1f}, drawn {drawn[keep].mean():.1f},"
            f" actual {happened[0]:.1f} ± {happened[1]:.1f}"
        )
    print(f"a point more of aim draws {np.polyfit(aim, drawn, 1)[0]:.2f} more")
    weeks = [np.flatnonzero(week == w) for w in np.unique(week)]
    rng = np.random.default_rng(0)
    for name, values in (("ESPN", projected), ("aim", aim), ("drawn", drawn)):
        slopes = [
            np.polyfit(values[k], real[k], 1)[0]
            for k in (
                np.concatenate(
                    [weeks[i] for i in rng.integers(len(weeks), size=len(weeks))]
                )
                for _ in range(500)
            )
        ]
        print(
            f"a point more of {name:5} went with {np.polyfit(values, real, 1)[0]:.2f} more scored"
            " ({:.2f} to {:.2f})".format(*np.quantile(slopes, (0.025, 0.975)))
        )


def report(args):
    stored = Stored(args.rows, args.year or ())
    for name, reports in (
        ("matchups", (matchup_report,)),
        ("teams", (team_report, extreme_report)),
        ("players", (player_report, level_report)),
        ("games", (kickoff_score_report, live_score_report)),
    ):
        for show in reports if name in stored.tables else ():
            show(stored, stored.tables[name])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    one = commands.add_parser("run", help="replay the weeks and store every answer")
    one.add_argument("directory", type=Path)
    one.add_argument("out", type=Path)
    one.add_argument("--year", type=int, action="append", choices=SEASONS)
    one.add_argument("--runs", type=int, default=1024)
    one.add_argument("--matchups", type=int, default=150, help="a week, at each moment")
    one.add_argument("--processes", type=int, default=8)
    one.add_argument("--fit", type=int, help="the fit to draw from, by year")
    one.add_argument("--fits", type=Path, help="a directory with a fit for each season")
    one.add_argument("--without", action="append", choices=ADJUSTMENTS)
    one.add_argument(
        "--firmer",
        type=float,
        default=1.0,
        help="divide the penalty that keeps the simulation short of its totals",
    )
    one.add_argument(
        "--kind",
        action="append",
        choices=("pregame", "alone", "together", "sunday", "closing", "scores"),
    )
    one.set_defaults(call=run)
    two = commands.add_parser("check", help="compare the replayed finals with ESPN's")
    two.add_argument("directory", type=Path)
    two.add_argument("--year", type=int, action="append", choices=SEASONS)
    two.set_defaults(
        call=lambda a: [print(*agreement(a.directory, y)) for y in a.year or SEASONS]
    )
    five = commands.add_parser("compare", help="set two runs side by side")
    five.add_argument("first", type=Path)
    five.add_argument("second", type=Path)
    five.add_argument("--moment", choices=(*CLOCK, *LATE), default="kickoff")
    five.set_defaults(call=compare)
    six = commands.add_parser("clubs", help="follow club totals from ESPN to the draws")
    six.add_argument("directory", type=Path)
    six.add_argument("--year", type=int, action="append", choices=SEASONS)
    six.add_argument("--fits", type=Path)
    six.add_argument("--firmer", type=float, default=1.0)
    six.add_argument("--processes", type=int, default=8)
    six.set_defaults(call=clubs)
    four = commands.add_parser("steady", help="how far separate samples disagree")
    four.add_argument("directory", type=Path)
    four.add_argument("--repeats", type=int, default=8)
    four.add_argument("--fits", type=Path)
    four.add_argument("--processes", type=int, default=8)
    four.set_defaults(call=steady)
    three = commands.add_parser("report", help="score stored rows")
    three.add_argument("rows", type=Path)
    three.add_argument("--year", type=int, action="append", choices=SEASONS)
    three.set_defaults(call=report)
    args = parser.parse_args()
    args.call(args)


if __name__ == "__main__":
    main()
