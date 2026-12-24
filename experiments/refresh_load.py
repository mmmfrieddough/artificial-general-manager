"""Map recorded projection and injury tag changes to unstarted NFL games."""

import argparse
import json
import sqlite3
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

EAST = ZoneInfo("America/New_York")
FROM = datetime(2026, 10, 11, tzinfo=EAST).timestamp()
TO = datetime(2026, 12, 20, tzinfo=EAST).timestamp()


def arrivals(db):
    # Use the recorded schedule as a retrospective index. It includes changes
    # to kickoff times that may have been unknown to the original poll.
    games = {}
    for (raw,) in db.execute(
        "SELECT record FROM nfl_schedule JOIN attempts ON attempts.id=attempt_id WHERE kind='game' AND nfl_schedule.season=2026 AND finished_at<1797975000 ORDER BY attempt_id"
    ):
        event = json.loads(raw)
        week = event["scoringPeriodId"]
        for club in (event["homeProTeamId"], event["awayProTeamId"]):
            games[club, week] = (event["date"] / 1000, event["id"])
    details = defaultdict(list)
    for attempt, p, club, status in db.execute(
        "SELECT attempt_id,player_id,pro_team_id,injury_status FROM players WHERE season=2026"
    ):
        details[attempt].append((p, club, status))
    lines = defaultdict(list)
    for attempt, p, week, exists in db.execute(
        "SELECT attempt_id,player_id,week,stats IS NOT NULL FROM projections WHERE season=2026 AND split='week' AND week<=17"
    ):
        lines[attempt].append((p, week, exists))
    clubs = {}
    statuses = {}
    active = defaultdict(set)
    unresolved = total = 0
    for attempt, at, source in db.execute(
        "SELECT id,finished_at,source FROM attempts WHERE season=2026 AND source IN ('capture','template') AND finished_at<? ORDER BY finished_at,id",
        (TO,),
    ):
        changed = set()
        tags = set()
        for p, club, status in details[attempt]:
            old = clubs.get(p)
            if club is not None:
                clubs[p] = club
            if status != statuses.get(p) or old != clubs.get(p):
                tags.update((c, w) for c in (old, clubs.get(p)) for w in active[p])
            statuses[p] = status
        for p, w, exists in lines[attempt]:
            if exists:
                active[p].add(w)
            else:
                active[p].discard(w)
            if at >= FROM:
                total += 1
                club = clubs.get(p)
                if not club:
                    unresolved += 1
                changed.add((club, w))
        if source == "template" and at >= FROM:

            def future(keys, at=at):
                return {games[k][1] for k in keys if k in games and games[k][0] > at}

            yield at, future(changed), future(tags)
    print("unmapped club", unresolved, "of", total)


def stale_seconds(events, cost, end):
    """Time without a current common prefix of 10k and of 100k draws.

    Process the first 10k of each game before any remaining work. A new
    version discards unfinished work for its game at the time it arrives.
    """
    pending = {}
    missing = busy = 0.0
    now = 0.0
    for at, keys in [*events, (end, ())]:
        while pending and now < at:
            game = min(pending, key=pending.get)
            progress = pending[game]
            target = cost / 10 if progress < cost / 10 else cost
            work = min(target - progress, at - now)
            if target == cost / 10:
                missing += work
            busy += work
            now += work
            if work == target - progress and target == cost:
                del pending[game]
            else:
                pending[game] = target if work == target - progress else progress + work
        pending.update(dict.fromkeys(sorted(keys), 0.0))
        now = at
    return missing, busy


def backlog(events, seconds):
    ready = 0
    waits = []
    for at, keys in events:
        if keys:
            ready = max(at, ready) + len(keys) * seconds
            waits.append(ready - at)
    return np.percentile(waits, [50, 95, 100])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history", type=Path)
    args = parser.parse_args()
    with sqlite3.connect(args.history.resolve().as_uri() + "?mode=ro", uri=True) as db:
        rows = list(arrivals(db))
    print("polls", len(rows), "max gap", max(np.diff([r[0] for r in rows])))
    for name, events in [
        ("projections", [(t, p) for t, p, _ in rows]),
        ("with tags", [(t, p | s) for t, p, s in rows]),
    ]:
        sizes = [len(keys) for _, keys in events if keys]
        print(
            name,
            "polls",
            len(sizes),
            "games",
            sum(sizes),
            "batch",
            np.percentile(sizes, [50, 95, 100]),
        )
        daily = defaultdict(int)
        for at, keys in events:
            daily[datetime.fromtimestamp(at, EAST).date()] += len(keys)
        print(
            "days",
            len(daily),
            "per day",
            np.percentile(list(daily.values()), [50, 95, 100]),
        )
        for cost in (6, 30, 60):
            waits = backlog(events, cost)
            stale = np.array(stale_seconds(events, cost, TO))
            print(
                cost,
                "seconds per game, stale %",
                100 * stale / (TO - FROM),
                "FIFO seconds through poll",
                waits,
            )
