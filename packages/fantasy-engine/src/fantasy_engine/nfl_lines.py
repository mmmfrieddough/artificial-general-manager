"""Whether an NFL club's projected stat lines describe a whole team, and the
repairs for the ways ESPN publishes them that do not. Players and stats go by
ESPN's ids."""

from collections import defaultdict
from collections.abc import Iterable, Mapping

from .projection_model import DST_BASE

type Lines = Mapping[int, Mapping[int, float]]
"""Each player's projected stats."""

_NEEDED = {0: "passer", 23: "runner", 58: "receiver", 84: "kicker"}
"""Attempts, carries, targets, and field goal attempts, by who they need."""

_PASSING = ((1, 53), (3, 42), (4, 43))
"""Completions, passing yards, and passing touchdowns, each beside its
receiving stat."""


def _total(lines: Lines, stat: int) -> float:
    return sum(line.get(stat, 0) for line in lines.values())


def shortfall(lines: Lines) -> str | None:
    """What keeps a club's lines from being a whole team's, and nothing where
    they are one."""
    # Some two-way players also have projected sacks.
    dst = next((player for player in lines if player < DST_BASE), None)
    if dst is None or lines[dst].get(99, 0) <= 0:
        return "no defense is projected"
    for stat, who in _NEEDED.items():
        if _total(lines, stat) <= 0:
            return f"no {who} is projected"
    if any(abs(_total(lines, a) - _total(lines, b)) > 0.01 for a, b in _PASSING):
        return "the receivers' lines do not add up to the passers'"
    return None


def recover(clubs: Mapping[int, Lines], missing: Lines) -> dict[int, int]:
    """The club of each player listed under none, by player, where his line
    fills one club's gap and no other line fills that gap."""
    gaps = {
        club: [_total(lines, a) - _total(lines, b) for a, b in _PASSING]
        for club, lines in clubs.items()
    }
    choices = defaultdict(list)
    for player, line in missing.items():
        if line.get(58, 0) <= 0 or line.get(53, 0) <= 0:
            continue
        for club, gap in gaps.items():
            if all(
                abs(line.get(stat, 0) - short) < 1e-4
                for (_, stat), short in zip(_PASSING, gap)
            ):
                choices[club].append(player)
    placed = [player for players in choices.values() for player in players]
    return {
        players[0]: club
        for club, players in choices.items()
        if len(players) == 1 and placed.count(players[0]) == 1
    }


def leftover(lines: Lines, ruled_out: Iterable[int]) -> int | None:
    """The one player ruled out whose line alone keeps a club's from adding up,
    which is ESPN giving his work to teammates and leaving his line in place."""
    if shortfall(lines) is None:
        return None
    fits = [
        out
        for out in ruled_out
        if out in lines
        and shortfall({p: line for p, line in lines.items() if p != out}) is None
    ]
    return fits[0] if len(fits) == 1 else None
