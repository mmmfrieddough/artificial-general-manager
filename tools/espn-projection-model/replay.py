"""Replay historical games from kickoff or before a recorded down."""

import argparse
import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from itertools import groupby
from operator import itemgetter
from pathlib import Path
from statistics import mean
from time import perf_counter

from game_draw import (
    DEFENSE,
    KICKER,
    PASSER,
    RECEIVER,
    RUNNER,
    Forecast,
    Game,
    Library,
    Play,
    Sample,
    State,
    defense,
    draw_batch,
    reconcile,
    recover,
)
from games import Season, included, nflverse_clubs, placed_lines, shares, totals

TRAIN = range(2018, 2022)
TEST = range(2022, 2026)

STATE_FIELDS = (
    "game_seconds_remaining",
    "score_differential",
    "yardline_100",
    "down",
    "ydstogo",
    "posteam_timeouts_remaining",
    "defteam_timeouts_remaining",
)

FIELDS = [
    "qtr",
    "game_id",
    "week",
    "home_team",
    "away_team",
    "posteam",
    *STATE_FIELDS,
    "fixed_drive",
    "pass_attempt",
    "complete_pass",
    "receiver_player_id",
    "passing_yards",
    "pass_touchdown",
    "interception",
    "sack",
    "rush_attempt",
    "rushing_yards",
    "rush_touchdown",
    "fumble_lost",
    "fumbled_1_team",
    "field_goal_result",
    "kick_distance",
    "extra_point_result",
    "two_point_attempt",
]


def credits(row):
    if row["two_point_attempt"] == "1":
        return
    lost = row["fumble_lost"] == "1" and row["fumbled_1_team"] == row["posteam"]
    turnover = ((72, 1),) if lost else ()
    if row["sack"] == "1":
        yield PASSER, 0, ((64, 1),) + turnover
        yield DEFENSE, 99, ((99, 1),)
    elif row["pass_attempt"] == "1":
        passer = ((0, 1),)
        if row["complete_pass"] == "1":
            yards = int(row["passing_yards"])
            td = int(row["pass_touchdown"])
            passer += ((1, 1), (3, yards), (4, td))
            yield (
                RECEIVER,
                43 if td else 53,
                ((58, 1), (53, 1), (42, yards), (43, td)) + turnover,
            )
        else:
            if row["receiver_player_id"]:
                yield RECEIVER, 58, ((58, 1),)
            if row["interception"] == "1":
                passer += ((20, 1),)
                yield DEFENSE, 99, ((95, 1),)
        yield PASSER, 0, passer
    elif row["rush_attempt"] == "1":
        td = int(row["rush_touchdown"])
        yield (
            RUNNER,
            25 if td else 23,
            ((23, 1), (24, int(row["rushing_yards"])), (25, td)) + turnover,
        )
    elif row["field_goal_result"]:
        distance = int(row["kick_distance"])
        # Each ESPN distance bracket has consecutive make, attempt, and miss IDs.
        stat = 74 if distance >= 50 else 77 if distance >= 40 else 80
        made = int(row["field_goal_result"] == "made")
        yield (
            KICKER,
            84,
            (
                (84, 1),
                (83, made),
                (85, 1 - made),
                (stat + 1, 1),
                (stat, made),
                (stat + 2, 1 - made),
            ),
        )
        return
    elif row["extra_point_result"]:
        made = int(row["extra_point_result"] == "good")
        yield KICKER, 84, ((87, 1), (86, made), (88, 1 - made))
        return
    else:
        return
    if lost and (
        row["sack"] == "1" or row["complete_pass"] == "1" or row["rush_attempt"] == "1"
    ):
        yield DEFENSE, 99, ((96, 1),)


def read_plays(path, extra=()):
    with gzip.open(path, "rt", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        fields = [*FIELDS, *extra]
        pick = itemgetter(*(header.index(k) for k in fields))
        status = itemgetter(
            *(
                header.index(k)
                for k in ("season_type", "qtr", "play_deleted", "posteam")
            )
        )
        for values in reader:
            kind, qtr, deleted, team = status(values)
            if (
                kind == "REG"
                and qtr in ("1", "2", "3", "4", "5")
                and deleted != "1"
                and team
            ):
                yield dict(zip(fields, pick(values)))


def situations(key, sides, rows):
    # Each sample stores its starting offset into the same growing play list.
    # Yield only once every sample can see the rest of regulation.
    plays = []
    states = []
    seen_drives = set()
    for row in rows:
        if row["qtr"] == "5":
            break
        side = int(row["posteam"] == row["away_team"])
        if row["two_point_attempt"] != "1" and all(row[k] for k in STATE_FIELDS):
            state = State(*(int(row[k]) for k in STATE_FIELDS))
            # An untimed down before halftime shares the third quarter's opening
            # timestamp. Keep its credits, but never start a second-half replay there.
            if state.seconds > 0 and not (row["qtr"] == "2" and state.seconds == 1800):
                states.append(
                    (
                        Game(key, sides[::-1] if side else sides, state),
                        Sample(plays, len(plays), side),
                    )
                )
        drive = row["fixed_drive"]
        first = drive and drive not in seen_drives
        seen_drives.add(drive)
        plays.append(Play(side, bool(first), tuple(credits(row))))
    yield Game(key, sides), Sample(plays)
    yield from states


def prepared(season):
    clubs = defaultdict(dict)
    missing = defaultdict(dict)
    for pid, w, pos, c, points, raw in placed_lines(season):
        if not (raw.keys() - {210}) or not included(season.year, w, c):
            continue
        if not c:
            missing[w][pid] = Counter(raw)
        elif (c, w) in season.game:
            clubs[c, w][pid] = Counter(raw)
    restored = 0
    for w, lines in missing.items():
        teams = {c: clubs[c, w] for c in season.clubs if (c, w) in season.game}
        for pid, c in recover(teams, lines).items():
            clubs[c, w][pid] = lines[pid]
            restored += 1
    for key, lines in clubs.items():
        if usable(lines):
            clubs[key] = reconcile(lines)
    print(season.year, "receivers restored", restored, file=sys.stderr)
    return clubs


def usable(lines):
    t = totals(lines)
    dst = defense(lines)
    return (
        dst is not None
        and lines[dst][99] > 0
        and all(t[k] > 0 for k in (0, 23, 58, 84))
        and all(abs(t[a] - t[b]) <= 0.01 for a, b in ((1, 53), (3, 42), (4, 43)))
    )


def games(directory, season, lines, extra=()):
    year = season.year
    clubs = nflverse_clubs(season)
    stream = read_plays(directory / f"pbp-{year}.csv.gz", extra)
    for key, group in groupby(stream, itemgetter("game_id")):
        rows = list(group)
        first = rows[0]
        week = int(first["week"])
        sides = tuple(
            lines[clubs[first[f"{team}_team"]], week] for team in ("home", "away")
        )
        yield key, sides, rows


def distribution(sample):
    attempts = [0, 0]
    scored = False
    for side, play in sample.remaining():
        for _, _, items in play.credits:
            for k, v in items:
                if k == 0:
                    attempts[side] += v
                if side == 0 and k in (4, 25) and v:
                    scored = True
    a, b = attempts
    return a, b, a + b, a - b, int(scored)


def crps(values, actual):
    n = len(values)
    # In sorted order each value adds to i pairwise gaps and subtracts
    # from n - i - 1, giving the sum of absolute gaps over unordered pairs.
    spread = sum((2 * i + 1 - n) * v for i, v in enumerate(sorted(values)))
    return sum(abs(x - actual) for x in values) / n - spread / n**2


def measure(rows, actual):
    return [crps(xs, y) for xs, y in zip(zip(*rows), actual)]


def results(season):
    actual = defaultdict(dict)
    for pid, w, source, _, club, raw in season.rows:
        if source == 0:
            actual[club, w][pid] = Counter({int(k): v for k, v in raw.items()})
    return actual


def train(directory):
    library = Library()
    fit = defaultdict(Counter)
    for year in TRAIN:
        season = Season(directory / f"{year}.json.gz")
        lines = prepared(season)
        actual = results(season)
        for team, players in lines.items():
            if not usable(players):
                continue
            for stat in (23, 58):
                summary = shares(players, actual[team], stat)
                summary["extra"] = (summary["count"] - 1) * summary["binomial"]
                fit[stat].update(summary)
        for key, sides, rows in games(directory, season, lines):
            if all(map(usable, sides)):
                for game, sample in situations(key, sides, rows):
                    library.add(game, sample)
    # With Dirichlet shares, excess variance is binomial variance times
    # (count - 1) / (concentration + 1). Match the excess across clubs.
    strength = {
        k: t["extra"] / (t["squared"] - t["binomial"]) - 1 for k, t in fit.items()
    }
    return library, strength


def workload(forecast, actual, strength, report):
    for name, params in (("fixed", None), ("varying", strength)):
        draws = list(
            draw_batch(((i, forecast) for i in range(32)), concentration=params)
        )
        for side, team in enumerate(forecast.sides):
            for stat in (23, 58):
                pid = max(team.pids, key=lambda p: team.lines[p][stat])
                if pid in actual:
                    values = [d.lines[side][pid][stat] for d in draws]
                    report[stat, name].append(crps(values, actual[pid][stat]))


def checkpoint(state):
    if state is None:
        return "kickoff"
    if 1740 < state.seconds <= 1800:
        return "second half"
    if 240 < state.seconds <= 300:
        return "five minutes"
    if 10 <= state.seconds <= 20 and -8 <= state.margin < 0 and state.yardline <= 20:
        return "need TD" if state.margin <= -4 else "FG enough"
    return None


def clock_baseline(pool, bucket):
    # Both red zone groups use the same 10 to 20 seconds of the final minute.
    first = {}
    for game_id, seconds, _, sample in pool:
        if bucket != 0 or 10 <= seconds <= 20:
            first.setdefault(game_id, sample)
    return [distribution(s) for s in first.values()]


def evaluate(directory, library, strength):
    report = defaultdict(list)
    baselines = {}
    counts = Counter()
    player_scores = defaultdict(list)
    errors = defaultdict(list)
    for year in TEST:
        season = Season(directory / f"{year}.json.gz")
        projected = prepared(season)
        observed = results(season)
        weeks = defaultdict(dict)
        for (club, w), players in observed.items():
            weeks[w].update(players)
        for key, sides, rows in games(directory, season, projected):
            counts["games"] += 1
            if not all(map(usable, sides)):
                continue
            checked = set()
            for game, continuation in situations(key, sides, rows):
                state = game.state
                label = checkpoint(state)
                if label is None or label in checked:
                    continue
                checked.add(label)
                forecast = Forecast(library, game)
                # Weekly player totals include overtime. The draws end at regulation.
                if not state and rows[-1]["qtr"] != "5":
                    workload(
                        forecast, weeks[int(rows[0]["week"])], strength, player_scores
                    )
                actual = distribution(continuation)
                samples = [distribution(s) for s in forecast.samples]
                report[label, "similar"].append(measure(samples, actual))
                fraction = state.seconds / 3600 if state else 1
                scaled = totals(game.sides[0])[0] * fraction
                attempts = actual[0]
                errors[label].append(
                    (
                        (scaled - attempts) ** 2,
                        (mean(s[0] for s in samples) - attempts) ** 2,
                    )
                )
                bucket = library.bucket(state)
                if bucket not in baselines:
                    baselines[bucket] = clock_baseline(library.bins[bucket], bucket)
                report[label, "clock"].append(measure(baselines[bucket], actual))
                if label in ("need TD", "FG enough"):
                    counts[label, "actual"] += actual[-1]
                    counts[label, "predicted"] += mean(s[-1] for s in samples)
    for label, pairs in sorted(errors.items()):
        print(
            label,
            "attempt RMSE scaled and similar",
            *(round(mean(c) ** 0.5, 4) for c in zip(*pairs)),
        )
    print("concentrations", strength)
    for key, scores in player_scores.items():
        print(key, len(scores), mean(scores))
    print("fitting games", len(library.bins[None]), counts)
    for name, values in sorted(report.items()):
        print(name, len(values), *(round(mean(col), 4) for col in zip(*values)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--game", help="nflverse game id in the evaluation years")
    parser.add_argument(
        "--seconds", type=int, help="first down-bearing row at or below this clock"
    )
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument(
        "--benchmark",
        action="store_true",
        help="time the requested draws without printing them",
    )
    args = parser.parse_args()
    if args.runs < 1 or (
        (args.seconds is not None or args.benchmark) and not args.game
    ):
        parser.error("runs must be positive and a clock or benchmark requires a game")
    library, strength = train(args.directory)
    if not args.game:
        evaluate(args.directory, library, strength)
        return
    if args.game[:4] not in ("2022", "2023", "2024", "2025"):
        parser.error("select a game in 2022 through 2025")
    season = Season(args.directory / f"{args.game[:4]}.json.gz")
    for key, sides, rows in games(args.directory, season, prepared(season)):
        if key != args.game:
            continue
        for game, _ in situations(key, sides, rows):
            if args.seconds is not None and (
                not game.state or game.state.seconds > args.seconds
            ):
                continue
            if not all(map(usable, sides)):
                parser.error("incomplete or unbalanced projections")
            start = perf_counter()
            forecast = Forecast(library, game)
            ready = perf_counter()
            draws = draw_batch(
                ((run, forecast) for run in range(args.runs)), concentration=strength
            )
            for outcome in draws:
                if not args.benchmark:
                    print(
                        json.dumps({"lines": outcome.lines, "drives": outcome.drives})
                    )
            if args.benchmark:
                print(
                    "preparation and draw seconds",
                    ready - start,
                    perf_counter() - ready,
                )
            print(game.key, game.state, args.runs, file=sys.stderr)
            return
    parser.error("game or clock not found")


if __name__ == "__main__":
    main()
