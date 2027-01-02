"""The league's teams: who owns each one, and where each stands."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class TeamRecord:
    wins: int
    losses: int
    ties: int
    points_for: float
    points_against: float
    games_back: float
    """Games behind the league's best record, as ESPN counts them."""

    streak_type: str
    """ESPN's token as sent, such as `WIN` or `LOSS`."""

    streak_length: int


@dataclass(frozen=True, slots=True)
class WinLoss:
    wins: int = 0
    losses: int = 0
    ties: int = 0


@dataclass(frozen=True, slots=True)
class PlayoffSimulation:
    """ESPN's own outlook for the team's season, refreshed whenever a result
    or the playoff field changes."""

    clinch: str
    """ESPN's token, as sent. `UNKNOWN` while nothing is settled and
    `ELIMINATED` once the playoffs are out of reach. Otherwise what the team
    has secured: `PLAYOFFS`, `DIVISION` or `TOP_SEED`, each also sent with a
    `_BYE` suffix when a first-round bye comes with it, and `BYE` alone."""

    playoff_chance: float
    """From 0 to 1."""

    likely_record: WinLoss
    """The final regular-season record ESPN's simulation lands on most often."""


@dataclass(frozen=True, slots=True)
class SimulationOdds:
    """A team's shares of the seasons one run of ESPN's simulation played out,
    each from 0 to 1."""

    title_chance: float
    bye_chance: float
    playoff_chance: float


def simulation_odds(results: Mapping[str, Any]) -> SimulationOdds:
    """The odds in one team's results from a run of ESPN's season simulation,
    as ESPN sent them."""
    return SimulationOdds(
        title_chance=results["championPct"],
        bye_chance=results["playoffByePct"],
        playoff_chance=results["playoffPct"],
    )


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
    """The owners' names as ESPN holds them. ESPN does not check them, so one
    can be a placeholder such as a lone `*`, and a member it names nothing for
    is left out, which makes this shorter than `owner_ids` rather than
    padded."""

    record: TeamRecord
    division_id: int
    division_record: WinLoss
    """ESPN's count against the rest of the team's division, which in a league
    without divisions is the overall record again."""

    playoff_seed: int
    """The team's place in the standings, which ESPN publishes before a game
    has been played."""

    waiver_rank: int
    """The team's place in the league-wide waiver order, `1` claiming first."""

    acquisition_budget_spent: int
    """What ESPN counts this team as having spent of its acquisition budget.
    A claim reserves nothing when it is filed, so a bid still waiting on a run
    is not counted here and has to be added from the claim itself. The
    acquisition counter beside it stays at zero through successful adds."""

    transaction_locked: bool
    """ESPN's own flag, which its client reads to disable the team's adds,
    drops and trades."""

    playoff_outlook: PlayoffSimulation | None
    """Absent where ESPN sends none, or sends it incomplete."""

    acquisitions: int = 0
    """Players added this season, as ESPN counts them."""

    matchup_acquisitions: Mapping[int, int] = field(default_factory=dict)
    """The same by period, leaving out those with none."""


def _record(payload: Mapping[str, Any]) -> TeamRecord:
    return TeamRecord(
        wins=payload["wins"],
        losses=payload["losses"],
        ties=payload["ties"],
        points_for=payload["pointsFor"],
        points_against=payload["pointsAgainst"],
        games_back=payload["gamesBack"],
        streak_type=payload["streakType"],
        streak_length=payload["streakLength"],
    )


def _win_loss(payload: Mapping[str, Any]) -> WinLoss:
    return WinLoss(wins=payload["wins"], losses=payload["losses"], ties=payload["ties"])


def _playoff_outlook(payload: Mapping[str, Any]) -> PlayoffSimulation | None:
    # Dropped rather than raised: the same read carries the standing, which
    # should not fail over the outlook.
    if not {"playoffClinchType", "playoffPct", "modeRecord"} <= payload.keys():
        return None
    return PlayoffSimulation(
        clinch=payload["playoffClinchType"],
        playoff_chance=payload["playoffPct"],
        likely_record=_win_loss(payload["modeRecord"]),
    )


def _member_names(payload: Mapping[str, Any]) -> dict[str, str]:
    """Each member ESPN names, by id.

    `mTeam` is what carries a first and last name. A member with neither is
    absent here rather than present under an empty one, since the handle ESPN
    would otherwise be named by is generated and identifies nobody.
    """
    names = {}
    for member in payload.get("members") or ():
        parts = (member.get("firstName"), member.get("lastName"))
        name = " ".join(part for part in parts if part)
        if name:
            names[member["id"]] = name
    return names


def _owner_ids(payload: Mapping[str, Any]) -> tuple[str, ...]:
    # Absent, not merely null, on a team nobody has claimed.
    return tuple(payload.get("owners") or ())


def _team(payload: Mapping[str, Any], owners: tuple[str, ...]) -> Team:
    return Team(
        team_id=payload["id"],
        # ESPN stores a team name as typed, padding included.
        name=payload["name"].strip(),
        abbrev=payload["abbrev"],
        owner_ids=_owner_ids(payload),
        owners=owners,
        record=_record(payload["record"]["overall"]),
        division_id=payload["divisionId"],
        division_record=_win_loss(payload["record"]["division"]),
        playoff_seed=payload["playoffSeed"],
        waiver_rank=payload["waiverRank"],
        acquisition_budget_spent=payload["transactionCounter"][
            "acquisitionBudgetSpent"
        ],
        transaction_locked=payload["isTransactionLocked"],
        playoff_outlook=_playoff_outlook(payload.get("currentSimulationResults") or {}),
        acquisitions=payload["transactionCounter"].get("acquisitions", 0),
        matchup_acquisitions={
            int(period): count
            for period, count in (
                payload["transactionCounter"].get("matchupAcquisitionTotals") or {}
            ).items()
        },
    )


def owner_names(payload: Any) -> dict[int, tuple[str, ...]]:
    """Each team's owners' names from `mTeam`, by team."""
    names = _member_names(payload)
    return {
        entry["id"]: tuple(
            names[owner] for owner in _owner_ids(entry) if owner in names
        )
        for entry in payload.get("teams") or ()
    }


def parse_teams(payload: Any) -> tuple[Team, ...]:
    """Build team records from `mTeam` and `mStandings`.

    A body carrying no view at all still lists the teams, so an unhonoured
    view shows as a field missing from an entry rather than as a missing
    `teams` key.
    """
    entries = (payload or {}).get("teams")
    if entries is None:
        raise ValueError("no teams")
    owners = owner_names(payload)
    return tuple(_team(entry, owners[entry["id"]]) for entry in entries)


def recorded_teams(
    records: Mapping[int, Mapping[str, Any]], owners: Mapping[int, Sequence[str]]
) -> tuple[Team, ...]:
    """The teams as the history keeps them: each team's record from `mTeam`
    and `mStandings`, and its owners' names."""
    return tuple(
        _team(records[team_id], tuple(owners.get(team_id, ())))
        for team_id in sorted(records)
    )
