"""Rosters: which player occupies which lineup slot on a team."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .players import Player, StatLine, parse_player, weekly_projection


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
    """The weekly projection ESPN attaches to a roster unasked, for whichever
    week it chooses; the surface names that week. Nothing where it sent none.
    """


@dataclass(frozen=True)
class Roster:
    team_id: int
    entries: tuple[RosterEntry, ...]


def _entry(payload: Mapping[str, Any]) -> RosterEntry:
    entry = payload["playerPoolEntry"]
    return RosterEntry(
        lineup_slot_id=payload["lineupSlotId"],
        status=payload["status"],
        injury_status=payload.get("injuryStatus"),
        player=parse_player(entry, stats=False),
        projection=weekly_projection(entry),
    )


def parse_roster(payload: Any) -> Roster:
    """Build one team's roster from its own sub-resource, which answers with
    the team alone rather than with a league document."""
    payload = payload or {}
    roster = payload.get("roster")
    if roster is None:
        raise ValueError("a team with no roster")
    return Roster(
        team_id=payload["id"],
        entries=tuple(_entry(entry) for entry in roster["entries"]),
    )


def parse_rosters(payload: Any) -> tuple[Roster, ...]:
    """Build every team's roster from the league-level `mRoster` view.

    A body carrying no view at all lists the teams without their rosters, so a
    team here that has none is a view ESPN did not recognize rather than a
    team that has dropped everybody.
    """
    entries = (payload or {}).get("teams")
    if entries is None:
        raise ValueError("no teams")
    return tuple(parse_roster(entry) for entry in entries)
