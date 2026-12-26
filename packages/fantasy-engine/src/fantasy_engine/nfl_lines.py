"""Whether an NFL club's projected stat lines describe a whole team, and the
repairs for the ways ESPN publishes them that do not. Players and stats go by
ESPN's ids."""

from collections import Counter
from collections.abc import Iterable, Mapping

from .nfl_model import SUPPLIED, Line, Team, defense, totals
from .projection_model import K
from .promoted_line import (
    ATTEMPTS,
    CARRIES,
    COMPLETIONS,
    PASSING_TDS,
    PASSING_YARDS,
    RECEIVING_TDS,
    RECEIVING_YARDS,
    RECEPTIONS,
    RUSHING_TDS,
    TARGETS,
)

FIELD_GOAL_ATTEMPTS = 84
_EXTRA_POINT_ATTEMPTS = 87
_SACKS = 99
_TOUCHDOWNS = (PASSING_TDS, RUSHING_TDS, 105)
"""Passing, rushing, and by the defense and returns."""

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


def lacking(lines: Team) -> str | None:
    """Who a club has nobody projected as, and nothing where it has everyone."""
    dst = defense(lines)
    if dst is None or lines[dst].get(_SACKS, 0) <= 0:
        return "no defense is projected"
    team = totals(lines)
    for stat, who in _NEEDED.items():
        if team[stat] <= 0:
            return f"no {who} is projected"
    return None


def uneven(lines: Team) -> bool:
    """Whether a club's receivers are projected for more or less than its
    passers."""
    team = totals(lines)
    return any(abs(team[a] - team[b]) > 0.01 for a, b in _PASSING)


def whole(lines: Team) -> bool:
    return lacking(lines) is None and not uneven(lines)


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


def recover_kickers(clubs: Mapping[int, Team], missing: Team) -> dict[int, int]:
    """The club of each kicker listed under none, by player, among the clubs with
    nobody projected to kick. Where there is a choice, the closest fits go first: a
    club's extra points follow from its touchdowns."""
    teams = {club: totals(lines) for club, lines in clubs.items()}
    short = {club for club, team in teams.items() if team[FIELD_GOAL_ATTEMPTS] <= 0}
    touchdowns = {
        club: sum(team[stat] for stat in _TOUCHDOWNS) for club, team in teams.items()
    }
    kicking = teams.keys() - short
    scored = sum(touchdowns[club] for club in kicking)
    tries = sum(teams[club][_EXTRA_POINT_ATTEMPTS] for club in kicking)
    rate = tries / scored if scored else 0.0
    fits = sorted(
        (
            abs(line.get(_EXTRA_POINT_ATTEMPTS, 0) - rate * touchdowns[club]),
            player,
            club,
        )
        for player, line in missing.items()
        if line.get(FIELD_GOAL_ATTEMPTS, 0) > 0
        for club in short
    )
    found: dict[int, int] = {}
    for _, player, club in fits:
        if player not in found and club not in found.values():
            found[player] = club
    return found


def typical_kicking(clubs: Iterable[Team]) -> Line | None:
    """The average kicking line of the clubs with somebody projected to kick, and
    nothing where none has."""
    kicking = [
        team for lines in clubs if (team := totals(lines))[FIELD_GOAL_ATTEMPTS] > 0
    ]
    if not kicking:
        return None
    return Counter(
        {
            stat: sum(team[stat] for team in kicking) / len(kicking)
            for stat in SUPPLIED[K]
        }
    )


def leftover(lines: Team, ruled_out: Iterable[int]) -> int | None:
    """The one player ruled out whose line alone keeps a club's from adding up,
    which is ESPN giving his work to teammates and leaving his line in place."""
    if not uneven(lines):
        return None
    fits = []
    for out in ruled_out:
        rest = {p: line for p, line in lines.items() if p != out}
        if not uneven(rest) and lacking(rest) == lacking(lines):
            fits.append(out)
    return fits[0] if len(fits) == 1 else None
