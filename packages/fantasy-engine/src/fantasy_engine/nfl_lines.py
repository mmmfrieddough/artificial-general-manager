"""Whether an NFL club's projected stat lines describe a whole team, and the
repairs for the ways ESPN publishes them that do not. Players and stats go by
ESPN's ids."""

from collections import Counter
from collections.abc import Iterable, Mapping

from .nfl_model import Team, defense, totals
from .promoted_line import (
    ATTEMPTS,
    CARRIES,
    COMPLETIONS,
    PASSING_TDS,
    PASSING_YARDS,
    RECEIVING_TDS,
    RECEIVING_YARDS,
    RECEPTIONS,
    TARGETS,
)

FIELD_GOAL_ATTEMPTS = 84
_SACKS = 99

_NEEDED = {
    ATTEMPTS: "passer",
    CARRIES: "runner",
    TARGETS: "receiver",
    FIELD_GOAL_ATTEMPTS: "kicker",
}
_PASSING = (
    (COMPLETIONS, RECEPTIONS),
    (PASSING_YARDS, RECEIVING_YARDS),
    (PASSING_TDS, RECEIVING_TDS),
)
"""Each passing stat beside the receiving one it has to equal."""


def shortfall(lines: Team) -> str | None:
    """What keeps a club's lines from being a whole team's, and nothing where
    they are one."""
    dst = defense(lines)
    if dst is None or lines[dst].get(_SACKS, 0) <= 0:
        return "no defense is projected"
    team = totals(lines)
    for stat, who in _NEEDED.items():
        if team[stat] <= 0:
            return f"no {who} is projected"
    if any(abs(team[a] - team[b]) > 0.01 for a, b in _PASSING):
        return "the receivers' lines do not add up to the passers'"
    return None


def recover(clubs: Mapping[int, Team], missing: Team) -> dict[int, int]:
    """The club of each player listed under none, by player, where his line
    fills one club's gap and no other line fills that gap."""
    teams = {club: totals(lines) for club, lines in clubs.items()}
    gaps = {
        club: [team[a] - team[b] for a, b in _PASSING] for club, team in teams.items()
    }
    matches = [
        (player, club)
        for player, line in missing.items()
        if line.get(TARGETS, 0) > 0 and line.get(RECEPTIONS, 0) > 0
        for club, gap in gaps.items()
        if all(
            abs(line.get(stat, 0) - short) < 1e-4
            for (_, stat), short in zip(_PASSING, gap)
        )
    ]
    players = Counter(player for player, _ in matches)
    taken = Counter(club for _, club in matches)
    return {p: club for p, club in matches if players[p] == taken[club] == 1}


def leftover(lines: Team, ruled_out: Iterable[int]) -> int | None:
    """The one player ruled out whose line alone keeps a club's from adding up,
    which is ESPN giving his work to teammates and leaving his line in place."""
    if shortfall(lines) is None:
        return None
    fits = [
        out
        for out in ruled_out
        if shortfall({p: line for p, line in lines.items() if p != out}) is None
    ]
    return fits[0] if len(fits) == 1 else None
