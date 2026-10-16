"""How a team's weekly scores stand against the whole league, and how strong
the fantasy opponents it has met and has still to meet have been.

A team's strength is its mean score over the settled weeks. Schedule strength
is the mean strength of a team's opponents, counting an opponent once for every
meeting. Neither looks at NFL opponents or at projections.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import fmean

SCHEDULE_FORMULA_VERSION = "schedule-strength/1"
"""Bumped where a formula here changes."""


@dataclass(frozen=True, slots=True)
class Meeting:
    """Two teams paired in one matchup period."""

    home: int
    away: int
    settled: bool


@dataclass(frozen=True, slots=True)
class AllPlayRecord:
    """A team's settled weeks replayed against every other team's score in the
    same week."""

    wins: int
    losses: int
    ties: int


@dataclass(frozen=True, slots=True)
class OpponentStrength:
    value: float
    rank: int
    """1 for the strongest opponents in the league. Teams on an equal value
    share a rank."""


@dataclass(frozen=True, slots=True)
class ScheduleStanding:
    all_play: AllPlayRecord
    past: OpponentStrength | None
    """Nothing until the team has met an opponent with a settled week."""

    remaining: OpponentStrength | None
    """Nothing once the team has no meeting left."""


def _ranked(values: Mapping[int, float]) -> dict[int, OpponentStrength]:
    return {
        team: OpponentStrength(
            value=value, rank=1 + sum(other > value for other in values.values())
        )
        for team, value in values.items()
    }


def _opponent_strength(
    meetings: Sequence[Meeting], strength: Mapping[int, float]
) -> dict[int, OpponentStrength]:
    faced: dict[int, list[float]] = {}
    for meeting in meetings:
        for team, opponent in (
            (meeting.home, meeting.away),
            (meeting.away, meeting.home),
        ):
            if opponent in strength:
                faced.setdefault(team, []).append(strength[opponent])
    return _ranked({team: fmean(values) for team, values in faced.items()})


def schedule_strength(
    scores: Mapping[int, Mapping[int, float]], meetings: Sequence[Meeting]
) -> dict[int, ScheduleStanding]:
    """Each team's all-play record and schedule strength.

    `scores` holds what each team scored in every settled week, keyed by team
    and then by week. A team with no settled week has no strength, so it adds
    nothing to its opponents' schedule strength, and gets no standing.
    """
    by_week: dict[int, dict[int, float]] = {}
    for team, weeks in scores.items():
        for week, points in weeks.items():
            by_week.setdefault(week, {})[team] = points

    strength = {team: fmean(weeks.values()) for team, weeks in scores.items() if weeks}
    past = _opponent_strength([one for one in meetings if one.settled], strength)
    remaining = _opponent_strength(
        [one for one in meetings if not one.settled], strength
    )

    standings: dict[int, ScheduleStanding] = {}
    for team in strength:
        wins = losses = ties = 0
        for week, points in scores[team].items():
            for other, other_points in by_week[week].items():
                if other == team:
                    continue
                wins += points > other_points
                losses += points < other_points
                ties += points == other_points
        standings[team] = ScheduleStanding(
            all_play=AllPlayRecord(wins=wins, losses=losses, ties=ties),
            past=past.get(team),
            remaining=remaining.get(team),
        )
    return standings
