"""Reconstruct pre-snap inputs and the remaining regulation credits separately."""

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass

from game_draw import DEFENSE, Forecast, Game, Outcome, State, defense
from model import DST, QB, RB, TE, WR, K, Season
from replay import checkpoint, games, prepared, situations, usable

# Indexed by the offensive and kicking role IDs in game_draw.
ACTORS = (
    "passer_player_id",
    "receiver_player_id",
    "rusher_player_id",
    "kicker_player_id",
)
EXTRA = (
    "passer_player_id",
    "rusher_player_id",
    "kicker_player_id",
    "play_id",
    "qb_kneel",
    "posteam_score",
    "defteam_score",
)
ROLES = {
    "QB": (QB, 0),
    "RB": (RB, 23),
    "WR1": (WR, 58),
    "WR2": (WR, 58),
    "TE": (TE, 58),
    "K": (K, 84),
    "DST": (DST, 99),
}


def player_ids(path):
    with path.open(newline="") as f:
        return {
            r["gsis_id"]: int(r["espn_id"])
            for r in csv.DictReader(f)
            if r["espn_id"] and r["gsis_id"]
        }


@dataclass
class Snapshot:
    """Everything a candidate may see. All pairs stay in home, away order."""

    key: str
    sides: tuple[dict, dict]
    positions: dict
    state: State | None
    offense: int | None
    score: tuple[int, int]
    recorded: tuple[dict, dict]
    recent_passers: tuple[tuple, tuple] = ((), ())


def replay_model(library, concentration):
    def predict(snapshot, runs, seed):
        # A live Game puts the team in possession first.
        reverse = snapshot.offense == 1
        sides = snapshot.sides[::-1] if reverse else snapshot.sides
        forecast = Forecast(library, Game(snapshot.key, sides, snapshot.state))
        for run in range(runs):
            out = forecast.draw(run, seed, concentration=concentration)
            yield Outcome(out.lines[::-1], out.drives[::-1]) if reverse else out

    return predict


def leaders(snap):
    for side, lines in enumerate(snap.sides):
        for role, (pos, stat) in ROLES.items():
            choices = sorted(
                (p for p in lines if snap.positions[p] == pos and lines[p][stat] > 0),
                key=lambda p: (-lines[p][stat], p),
            )
            rank = int(role == "WR2")
            if len(choices) > rank:
                yield side, role, choices[rank]


def archive(directory, years, ids, counts, only=None):
    for year in years:
        season = Season(directory / f"{year}.json.gz")
        if season.year != year:
            raise ValueError(f"Wrong season file for {year}")
        for key, sides, rows in games(directory, season, prepared(season), EXTRA):
            if only and key != only:
                continue
            if not key.startswith(f"{year}_"):
                raise ValueError(f"Wrong play season for {key}")
            counts["seen"] += 1
            if not all(map(usable, sides)):
                counts["unusable"] += 1
                continue
            positions = {p: season.pos(p) for lines in sides for p in lines}
            yield key, sides, positions, rows, ledger(key, sides, rows, ids, counts)


def ledger(key, sides, rows, ids, counts):
    # The kickoff sample has one play per regulation row, even without credits.
    states = situations(key, sides, rows)
    _, sample = next(states)
    entries = []
    for play, row in zip(sample.plays, rows):
        credits = []
        for role, _, stats in play.credits:
            side = play.side ^ (role == DEFENSE)
            if role == DEFENSE:
                pid = defense(sides[side])
            else:
                # Bucket 0 keeps unmapped credits in team totals.
                pid = ids.get(row[ACTORS[role]], 0)
                counts["player_credits"] += 1
                if not pid:
                    counts["unmapped_credits"] += 1
            credits.append((side, pid, stats))
        entries.append((play, credits))
    return entries, states


def update(lines, credits, sign):
    for side, pid, stats in credits:
        for k, v in stats:
            lines[side][pid][k] += sign * v


def copy_lines(lines):
    return tuple({p: line.copy() for p, line in team.items()} for team in lines)


def cases(key, sides, positions, rows, history, *, every=False):
    entries, states = history
    past = defaultdict(Counter), defaultdict(Counter)
    future = defaultdict(Counter), defaultdict(Counter)
    drives = [0, 0]
    for play, credits in entries:
        update(future, credits, 1)
        drives[play.side] += play.starts_drive
    yield (
        "kickoff",
        "kickoff",
        Snapshot(key, sides, positions, None, None, (0, 0), ({}, {})),
        Outcome(copy_lines(future), tuple(drives)),
    )

    seen = set()
    cursor = 0
    recent = [(), ()]
    for game, sample in states:
        state = game.state
        label = checkpoint(state)
        if not label:
            if state.seconds <= 900 and abs(state.margin) >= 17:
                label = "blowout"
            elif state.seconds <= 60 and -8 <= state.margin < 0:
                label = "comeback"
            elif state.distance == 1 and state.down >= 3:
                label = "short"
            else:
                label = "Q" + rows[sample.start]["qtr"]
        if not every and label in seen:
            continue
        seen.add(label)
        while cursor < sample.start:
            play, credits = entries[cursor]
            for side, pid, stats in credits:
                if any(k == 0 for k, _ in stats):
                    recent[side] = (*recent[side][-2:], pid)
            update(past, credits, 1)
            update(future, credits, -1)
            drives[play.side] -= play.starts_drive
            cursor += 1
        row = rows[cursor]
        # The home and away totals can already include the current play.
        score = int(row["posteam_score"]), int(row["defteam_score"])
        if sample.first:
            score = score[::-1]
        current = Snapshot(
            key,
            sides,
            positions,
            state,
            sample.first,
            score,
            copy_lines(past),
            tuple(recent),
        )
        remaining = drives.copy()
        # The current snap still counts, but its drive is already underway.
        remaining[sample.first] -= entries[cursor][0].starts_drive
        yield (
            label,
            row["play_id"],
            current,
            Outcome(copy_lines(future), tuple(remaining)),
        )
