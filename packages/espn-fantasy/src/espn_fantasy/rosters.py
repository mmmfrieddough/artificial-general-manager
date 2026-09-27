"""Rosters: which player occupies which lineup slot on a team."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .players import (
    Player,
    StatLine,
    parse_player,
    weekly_projection,
    weekly_result,
)


@dataclass(frozen=True, slots=True)
class RosterEntry:
    lineup_slot_id: int
    status: str
    """ESPN's own token for how the slot is held, which is where an injured
    reserve placement shows."""

    injury_status: str | None
    """ESPN's roster-level designation, drawn from a different set of tokens
    than the player-level one beside it."""

    player: Player
    projection: StatLine | None
    """The projection ESPN attaches to a roster unasked, for the week the read
    named. Nothing where no week was named, and nothing where ESPN attached
    none for it."""

    result: StatLine | None
    """What he has scored in that same week so far. Nothing where no week was
    named, and nothing before his game or wherever ESPN has posted no score
    for it yet."""


@dataclass(frozen=True)
class Roster:
    team_id: int
    entries: tuple[RosterEntry, ...]


def _entry(
    payload: Mapping[str, Any], *, season: int, scoring_period: int | None
) -> RosterEntry:
    entry = payload["playerPoolEntry"]
    return RosterEntry(
        lineup_slot_id=payload["lineupSlotId"],
        status=payload["status"],
        injury_status=payload.get("injuryStatus"),
        player=parse_player(entry, stats=False),
        projection=(
            None
            if scoring_period is None
            else weekly_projection(entry, season=season, scoring_period=scoring_period)
        ),
        result=(
            None
            if scoring_period is None
            else weekly_result(entry, season=season, scoring_period=scoring_period)
        ),
    )


def parse_roster(
    payload: Any, *, season: int, scoring_period: int | None = None
) -> Roster:
    """Build one team's roster from its own sub-resource, which answers with
    the team alone rather than with a league document.

    `scoring_period` is the week a projection and a result are kept for;
    without one neither is read, since the set ESPN attaches here is its own
    choice.
    """
    payload = payload or {}
    roster = payload.get("roster")
    if roster is None:
        raise ValueError("a team with no roster")
    return Roster(
        team_id=payload["id"],
        entries=tuple(
            _entry(entry, season=season, scoring_period=scoring_period)
            for entry in roster["entries"]
        ),
    )


def parse_rosters(
    payload: Any, *, season: int, scoring_period: int | None = None
) -> tuple[Roster, ...]:
    """Build every team's roster from the league-level `mRoster` view.

    A body carrying no view at all lists the teams without their rosters, so a
    team here that has none is a view ESPN did not recognize rather than a
    team that has dropped everybody.
    """
    entries = (payload or {}).get("teams")
    if entries is None:
        raise ValueError("no teams")
    return tuple(
        parse_roster(entry, season=season, scoring_period=scoring_period)
        for entry in entries
    )
