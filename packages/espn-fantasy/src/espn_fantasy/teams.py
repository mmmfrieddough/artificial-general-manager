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

    record: TeamRecord
    playoff_seed: int
    """The team's place in the standings, which ESPN publishes before a game
    has been played."""

    waiver_rank: int | None
    """The team's place in the league-wide waiver order, which is the whole of
    what ESPN exposes of it, and nothing where ESPN sent none. That `1` is the
    best priority is inferred from the range the values take rather than
    observed through a processing run."""


def _record(payload: Mapping[str, Any]) -> TeamRecord:
    return TeamRecord(
        wins=payload["wins"],
        losses=payload["losses"],
        ties=payload["ties"],
        points_for=payload["pointsFor"],
        points_against=payload["pointsAgainst"],
    )


def _team(payload: Mapping[str, Any]) -> Team:
    return Team(
        team_id=payload["id"],
        name=payload["name"],
        abbrev=payload["abbrev"],
        # Absent, not merely null, on a team nobody has claimed.
        owner_ids=tuple(payload.get("owners") or ()),
        record=_record(payload["record"]["overall"]),
        playoff_seed=payload["playoffSeed"],
        waiver_rank=payload.get("waiverRank"),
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
    return tuple(_team(entry) for entry in entries)
