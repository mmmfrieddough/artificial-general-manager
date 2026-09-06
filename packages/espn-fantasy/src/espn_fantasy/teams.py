"""The league's teams: who owns each one, and where each stands."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class TeamRecord:
    wins: int
    losses: int
    ties: int
    points_for: float
    points_against: float


@dataclass(frozen=True)
class Team:
    team_id: int
    name: str
    abbrev: str
    """Not unique: two teams in one league may share an abbreviation."""

    owner_ids: tuple[str, ...]
    """ESPN member ids, in the same braced form as the `SWID` cookie, so the
    installation's own credential names the team it owns. Empty where ESPN
    reports no owner."""

    owners: tuple[str, ...]
    """The owners' names as ESPN holds them, in `owner_ids` order. ESPN does
    not check them, so one can be a placeholder such as a lone `*`."""

    record: TeamRecord
    playoff_seed: int
    """The team's place in the standings, which ESPN publishes before a game
    has been played."""

    waiver_rank: int
    """The team's place in the league-wide waiver order. ESPN publishes the
    rank alone; that `1` claims first is inferred rather than observed."""


def _record(payload: Mapping[str, Any]) -> TeamRecord:
    return TeamRecord(
        wins=payload["wins"],
        losses=payload["losses"],
        ties=payload["ties"],
        points_for=payload["pointsFor"],
        points_against=payload["pointsAgainst"],
    )


def _member_names(payload: Mapping[str, Any]) -> dict[str, str]:
    """Each member's name by id.

    `mTeam` carries a first and last name; the view-less body carries only a
    generated `ESPNFAN` handle, which stands in where no name arrives.
    """
    names: dict[str, str] = {}
    for member in payload.get("members") or ():
        parts = (member.get("firstName"), member.get("lastName"))
        name = " ".join(part for part in parts if part)
        names[member["id"]] = name or member.get("displayName") or ""
    return names


def _team(payload: Mapping[str, Any], names: Mapping[str, str]) -> Team:
    # Absent, not merely null, on a team nobody has claimed.
    owner_ids = tuple(payload.get("owners") or ())
    return Team(
        team_id=payload["id"],
        # Stored as typed, leading spaces included.
        name=payload["name"].strip(),
        abbrev=payload["abbrev"],
        owner_ids=owner_ids,
        owners=tuple(names[owner] for owner in owner_ids if owner in names),
        record=_record(payload["record"]["overall"]),
        playoff_seed=payload["playoffSeed"],
        waiver_rank=payload["waiverRank"],
    )


def parse_teams(payload: Any) -> tuple[Team, ...]:
    """Build team records from `mTeam`.

    A body carrying no view at all still lists the teams, so an unhonoured
    view shows as a field missing from an entry rather than as a missing
    `teams` key.
    """
    entries = (payload or {}).get("teams")
    if entries is None:
        raise ValueError("no teams")
    names = _member_names(payload)
    return tuple(_team(entry, names) for entry in entries)
