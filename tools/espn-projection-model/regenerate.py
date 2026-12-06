"""Regenerate whole snapshots of ESPN's weekly projections from their own
inputs and score every stat.

Each snapshot is a projection history's state at one moment: 90 seconds
after a full pass (a run of changes no more than ten minutes apart that
rewrites the later weeks of 30 or more kickers and 30 or more D/ST lines), or
a quiet moment (Sunday and Wednesday 04:00 AM EST, and the end of the log).
The inputs are recovered from the snapshot's weeks after the week in progress,
those weeks are rebuilt from them, and every rebuilt stat is set against the
published one. With --holdout the constants come from two of every three
later weeks and only the third is scored."""

import argparse
import bisect
import collections
import datetime
import json
import pathlib
import sqlite3
import statistics

import model
from model import ROUNDED3, est, r3

GAP = 600
"""Seconds between changes that still belong to one pass."""
FULL = 30
"""Kickers and D/ST lines a pass rewrites to be a whole-model rerun."""
AFTER = 90.0
"""Seconds after a full pass's last change at which its snapshot is taken."""
QUIET_HOUR = 4

# Read from the week being rebuilt: pass attempts, club passing yards,
# interceptions, sacks, stat 45, kick and punt return yards, stat 210.
INPUT_STATS = {0, 3, 20, 64, 45, 114, 115, 210}
# The one two-way player's defensive stats, which the model does not carry.
TWO_WAY = set(range(93, 114)) - {101, 102}
# D/ST stats whose rate or value is read from the week itself.
DST_READ = {109, 106, 113, 112, 97, 98, 93, 103, 104, 101, 102, 114, 115, 210}
# Receiving stats left unscored on a line whose bases rest on one fit line.
THIN = {42, 43, 44, 53, 56, 57, 60, 61, 62, 63, 67, 68, 71, 72, 73, 213}
THIN |= set(range(47, 52))
GROUPS = {
    "QB": "quarterback lines",
    "SK": "running back, wide receiver and tight end lines",
    "K": "kicker lines",
    "DST": "D/ST lines",
}


def read_log(path, season, until):
    """A projection history's weekly changes for the season, in the order it
    kept them: (player id, week, points, club, stats, seen at), with nothing
    for points and stats where ESPN published no line.

    A change is dated by the read that first saw it. Its club is the one kept
    with the player as of that read, or the first one kept where the history
    kept none yet. The history keeps stat lines rather than points, so points
    are scored from the line."""
    uri = pathlib.Path(path).resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    kept = collections.defaultdict(lambda: ([], []))
    for pid, attempt, club in connection.execute(
        "SELECT player_id, attempt_id, pro_team_id FROM players"
        " WHERE season = ? ORDER BY attempt_id",
        (season.year,),
    ):
        kept[pid][0].append(attempt)
        kept[pid][1].append(club)
    query = (
        "SELECT p.player_id, p.week, p.stats, p.attempt_id, a.finished_at"
        " FROM projections p JOIN attempts a ON a.id = p.attempt_id"
        " WHERE p.season = ? AND p.split = 'week'"
    )
    arguments = [season.year]
    if until is not None:
        query += " AND a.finished_at <= ?"
        arguments.append(until)
    scorers = {model.K: model.kicker_points, model.DST: model.dst_points}
    rows = []
    for pid, week, stats, attempt, at in connection.execute(
        query + " ORDER BY p.attempt_id, p.rowid", arguments
    ):
        attempts, clubs = kept[pid]
        club = clubs[max(bisect.bisect_right(attempts, attempt) - 1, 0)]
        line = points = None
        if stats is not None:
            line = {int(k): v for k, v in json.loads(stats).items()}
            points = scorers.get(season.pos(pid), model.skill_points)(line)
        rows.append((pid, week, points, club, line, at))
    connection.close()
    return rows


def full_passes(season, rows):
    """(first change, last change, week in progress) of every full pass.

    Only changes count: a player's first row for a week is not one, and
    neither is a row for the week in progress or an earlier one."""
    seen = set()
    events = []
    for pid, week, points, team, stats, at in rows:
        if (pid, week) not in seen:
            seen.add((pid, week))
            continue
        if week <= season.week_in_progress(at):
            continue
        events.append((at, pid, season.pos(pid)))
    events.sort()
    runs = []
    for event in events:
        if runs and event[0] - runs[-1][-1][0] <= GAP:
            runs[-1].append(event)
        else:
            runs.append([event])
    passes = []
    for run in runs:
        kickers = {pid for at, pid, pos in run if pos == model.K}
        defences = {pid for at, pid, pos in run if pos == model.DST}
        if len(kickers) >= FULL and len(defences) >= FULL:
            first, last = run[0][0], run[-1][0]
            passes.append((first, last, season.week_in_progress(first)))
    return passes


def moments(season, rows, kind, weeks):
    """(label, time) of every snapshot, in time order; time None is the end of
    the log."""
    found = []
    if kind == "full":
        count = collections.Counter()
        for first, last, week in full_passes(season, rows):
            count[week] += 1
            found.append((f"W{week}-F{count[week]}", last + AFTER, week))
    else:
        start = datetime.datetime.fromtimestamp(rows[0][5], model.EST).date()
        stop = datetime.datetime.fromtimestamp(rows[-1][5], model.EST).date()
        day = start
        while day <= stop:
            name = {6: "SUN", 2: "WED"}.get(day.weekday())
            if name:
                moment = datetime.datetime(
                    day.year, day.month, day.day, QUIET_HOUR, tzinfo=model.EST
                ).timestamp()
                if rows[0][5] < moment <= rows[-1][5]:
                    label = name + day.strftime("%m%d")
                    found.append((label, moment, season.week_in_progress(moment)))
            day += datetime.timedelta(days=1)
        found.append(("END", None, season.week_in_progress(rows[-1][5])))
    return [(label, t) for label, t, week in found if weeks is None or week in weeks]


def states(rows, wanted):
    """The live lines at each moment: {label: (time, state)}. A state is
    {(player id, week): (points, club, stats, seen at)}."""
    out = {}
    state = {}
    pending = sorted((t, label) for label, t in wanted if t is not None)
    i = 0
    for pid, week, points, club, stats, at in rows:
        while i < len(pending) and pending[i][0] < at:
            out[pending[i][1]] = (pending[i][0], dict(state))
            i += 1
        key = (pid, week)
        if stats is None:
            state.pop(key, None)
        else:
            state[key] = (points, club, stats, at)
    for t, label in pending[i:]:
        out[label] = (t, dict(state))
    for label, t in wanted:
        if t is None:
            out[label] = (rows[-1][5], dict(state))
    return out


def is_input(g, sid):
    return (sid in DST_READ) if g == "DST" else (sid in INPUT_STATS)


def served_rounded(sid, pred, act):
    """Whether the feed served act as pred at three significant digits."""
    return sid in ROUNDED3 and abs(r3(pred) - act) <= 1e-9 * max(1.0, abs(act))


class Cell:
    """Lines, within 1e-6, within 1e-6 or the feed's rounding, the largest
    error and where, and every error, of one (line kind, stat)."""

    def __init__(self):
        self.n = self.ok = self.ok_print = 0
        self.largest = 0.0
        self.where = None
        self.errors = []


class Tally:
    """A Cell per (line kind, stat)."""

    def __init__(self):
        self.d = collections.defaultdict(Cell)

    def add(self, key, pred, act, tag, absolute=False):
        if pred is None:
            pred = 0.0
        if act is None:
            act = 0.0
        if pred == 0 and act == 0:
            return
        e = abs(pred - act) if absolute else model.rel(pred, act)
        c = self.d[key]
        c.n += 1
        ok = e <= 1e-6
        c.ok += ok
        c.errors.append(e)
        c.ok_print += (
            ok or served_rounded(key[1], pred, act) or (absolute and e <= 1e-4)
        )
        if e > c.largest:
            c.largest = e
            c.where = tag

    def merge(self, other, label):
        """Pool another snapshot's tally, its label on where each largest error
        occurred."""
        for key, c in other.d.items():
            p = self.d[key]
            p.n += c.n
            p.ok += c.ok
            p.ok_print += c.ok_print
            p.errors += c.errors
            if c.largest > p.largest:
                p.largest = c.largest
                p.where = label + " " + str(c.where)


def regenerate(season, label, t, state, holdout=False):
    pos = season.pos
    weeks = season.later_weeks(min(t, season.kickoffs[season.last_week][0] - 1))
    fit = None
    if holdout:
        fit = {w for i, w in enumerate(weeks) if i % 3 != 1}
    score = [w for w in weeks if (not holdout) or w not in fit]
    # The TD fit needs a unit seen in three fit weeks.
    listed = {w for pid, w in state} & (fit or set(weeks))
    if not score or len(listed) < 3:
        print("=" * 132)
        print(
            f"{label}  {est(t)}  not regenerated: {len(listed)} later weeks with"
            f" lines to fit and {len(score)} to score"
        )
        return Tally()
    inp = model.invert(season, state, weeks, fit)
    if inp is None:
        print("=" * 132)
        print(
            f"{label}  {est(t)}  not regenerated: no unit is clean in three fit weeks"
        )
        return Tally()
    T = Tally()
    n_lines = collections.Counter()
    for w in score:
        out = model.project_week(season, inp, w)
        for c in season.clubs:
            r = inp["rows"].get((c, w))
            if r is None or (c, w) not in inp["cw"]:
                continue
            qb = r["qb"]
            thin_cw = any((c, qb, p) in inp["thin"] for p, st in r["recs"])
            for p, st, pts in r["lines"]:
                g = "K" if pos(p) == model.K else "QB" if p == qb else "SK"
                if p not in out:
                    continue
                if (
                    g == "SK"
                    and st.get(58, 0) > 0
                    and ((c, qb, p) in inp["thin"] or (holdout and thin_cw))
                ):
                    reason = (
                        "receiver lines not scored on receiving stats (a base"
                        " resting on fewer than two fit lines"
                        + (" in the club-week)" if holdout else ")")
                    )
                    n_lines[reason] += 1
                    thin = True
                else:
                    thin = False
                ms, mp = out[p]
                n_lines[g] += 1
                tag = f"{season.abbrev[c]} w{w} {season.name(p)}"
                for sid in set(ms) | set(st):
                    if thin and sid in THIN:
                        continue
                    if g == "SK" and sid in TWO_WAY:
                        continue
                    T.add((g, sid), ms.get(sid), st.get(sid), tag)
                if not thin and pts is not None:
                    # Points are scored from the stats as served: where the
                    # feed served a small stat at three digits, use that value.
                    ms2 = dict(ms)
                    for sid in ROUNDED3:
                        if (
                            sid in ms2
                            and sid in st
                            and served_rounded(sid, ms2[sid], st[sid])
                        ):
                            ms2[sid] = st[sid]
                    fn = model.kicker_points if g == "K" else model.skill_points
                    # The two-way player's defensive TDs, not modelled.
                    extra = (
                        6 * sum(st.get(k, 0.0) for k in (93, 103, 104))
                        if g == "SK"
                        else 0.0
                    )
                    T.add((g, "points"), mp, pts - extra, tag, absolute=True)
                    T.add(
                        (g, "points, small stats as served"),
                        fn(ms2),
                        pts - extra,
                        tag,
                        absolute=True,
                    )
            od = r["own_dst"]
            if od is not None and (model.DST_BASE - c) in out:
                ms, mp = out[model.DST_BASE - c]
                n_lines["DST"] += 1
                tag = f"{season.abbrev[c]} w{w} D/ST"
                for sid in set(ms) | set(od):
                    T.add(("DST", sid), ms.get(sid), od.get(sid), tag)
                if r["own_dst_pts"] is not None:
                    T.add(("DST", "points"), mp, r["own_dst_pts"], tag, absolute=True)
    _print_snapshot(label, t, inp, score, fit, holdout, n_lines)
    return T


def _print_snapshot(label, t, inp, score, fit, holdout, n_lines):
    print("=" * 132)
    constants = f" (constants from weeks {sorted(fit)})" if holdout else ""
    print(
        f"{label}  {est(t)}  weeks {score[0]} to {score[-1]}{constants}: lines"
        f" regenerated QB {n_lines['QB']}, other skill {n_lines['SK']},"
        f" K {n_lines['K']}, D/ST {n_lines['DST']}"
    )
    for k, v in sorted(inp["notes"].items()):
        print(f"  note: {k}: {v:d}")
    for k, v in n_lines.items():
        if k not in GROUPS:
            print(f"  note: {k}: {v:d}")
    for k, v in inp["resid"].items():
        if isinstance(v, float):
            text = f"{v:.1e}"
        else:
            text = ", ".join(f"{x:.1e}" for x in v)
        print(f"  fit: {k}: {text}")


def report(T, title):
    print("=" * 132)
    print(title)
    print(
        "  stat: lines, share within 1e-6 (relative, floor 1e-3; points: absolute),"
        " share also accepting the feed's 3-digit rounding, median and largest"
        " error [where]"
    )
    tot = [0, 0, 0]

    def order(item):
        g, sid = item[0]
        return (g, (999, str(sid)) if isinstance(sid, str) else (sid, ""))

    for g, kind in GROUPS.items():
        print(f"  -- {kind}")
        for (gg, sid), c in sorted(T.d.items(), key=order):
            if gg != g:
                continue
            marker = " (input)" if is_input(g, sid) else ""
            if not marker:
                tot[0] += c.n
                tot[1] += c.ok
                tot[2] += c.ok_print
            where = f"  [{c.where}]" if c.largest > 1e-6 else ""
            ok = 100.0 * c.ok / c.n
            ok_print = 100.0 * c.ok_print / c.n
            median = statistics.median(c.errors)
            print(
                f"     {sid!s:<30} n {c.n:6d}  ok {ok:7.3f}%  ok@print {ok_print:7.3f}%"
                f"  median {median:.1e}  max {c.largest:.1e}{marker}{where}"
            )
    n = max(tot[0], 1)
    print(
        f"  TOTAL computed values (inputs excluded): {tot[0]},"
        f" within 1e-6: {100.0 * tot[1] / n:.3f}%,"
        f" also accepting the 3-digit rounding: {100.0 * tot[2] / n:.3f}%"
    )


def weeks_arg(text):
    weeks = set()
    for part in text.split(","):
        first, _, last = part.partition("-")
        weeks.update(range(int(first), int(last or first) + 1))
    return weeks


def time_arg(text):
    try:
        return float(text)
    except ValueError:
        moment = datetime.datetime.fromisoformat(text)
        if moment.tzinfo is None:
            raise argparse.ArgumentTypeError("give the time with its offset") from None
        return moment.timestamp()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "database",
        help="a projection history, such as an installation's history.sqlite3",
    )
    parser.add_argument("season", help="the season file fetch.py writes")
    parser.add_argument(
        "--holdout",
        action="store_true",
        help="constants from two later weeks in three, the third scored",
    )
    parser.add_argument(
        "--moments",
        choices=("full", "quiet"),
        default="full",
        help="after each full pass (the default), or at the quiet moments",
    )
    parser.add_argument(
        "--weeks",
        type=weeks_arg,
        help="only moments while these weeks were in progress, as 5-7,9-12",
    )
    parser.add_argument(
        "--until",
        type=time_arg,
        help="read the log only through this time (ISO 8601 with offset, or Unix seconds)",
    )
    args = parser.parse_args()
    season = model.Season(args.season)
    rows = read_log(args.database, season, args.until)
    if not rows:
        parser.error(f"the database holds no weekly rows for {season.year}")
    wanted = moments(season, rows, args.moments, args.weeks)
    snapshots = states(rows, wanted)
    pooled = Tally()
    labels = [label for label, t in wanted]
    for label in labels:
        t, state = snapshots[label]
        T = regenerate(season, label, t, state, holdout=args.holdout)
        pooled.merge(T, label)
        computed = [c for (g, sid), c in T.d.items() if not is_input(g, sid)]
        n = sum(c.n for c in computed)
        ok = sum(c.ok_print for c in computed)
        print(
            f"  computed values {n}, reproduced (1e-6 or the feed's 3-digit"
            f" rounding) {100.0 * ok / max(n, 1):.3f}%"
        )
        if len(labels) <= 2:
            report(T, f"snapshot {label}")
    if args.holdout:
        how = ": constants from two later weeks in three, the third scored"
    else:
        how = ": every later week regenerated from the snapshot's own inputs"
    report(pooled, f"POOLED over {len(labels)} snapshots ({', '.join(labels)}){how}")


if __name__ == "__main__":
    main()
