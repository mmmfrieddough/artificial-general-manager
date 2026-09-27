"""The fantasy schedule: who plays whom, in which period, and where it stands."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class MatchupSide:
    team_id: int
    points: float
    """Scored so far while the period is played, and the final score after.
    ESPN holds `totalPoints` at zero until a period is scored and serves the
    running score beside it."""

    projected_points: float | None
    """ESPN's projection as play stands: the points already scored plus the
    pregame projection for the part of the period still to be played. ESPN
    projects the matchup period in progress and no other."""

    pregame_projected_points: float | None
    """ESPN's projection from before the period's first game, which it does
    not revise as games are played."""


@dataclass(frozen=True, slots=True)
class Matchup:
    matchup_id: int
    matchup_period: int
    home: MatchupSide
    away: MatchupSide | None
    """Absent where a league's team count leaves one team unpaired."""

    winner: str
    """ESPN's own token, as sent. `UNDECIDED` until a period is decided; what it
    reads then is not a known set."""


@dataclass(frozen=True, slots=True)
class LeagueSchedule:
    current_matchup_period: int
    regular_season_matchup_periods: int
    scoring_periods: Mapping[int, tuple[int, ...]]
    """The weeks each matchup period covers. A playoff round can span two."""

    matchups: tuple[Matchup, ...]

    def matchup_periods(self) -> tuple[int, ...]:
        """Every period the league holds, in order.

        Read from the period map rather than from `matchups`, which carries
        nothing for a playoff round until ESPN draws the bracket that fills it,
        so a season taken off the matchups alone ends at the regular season.
        """
        return tuple(sorted(self.scoring_periods))

    def for_matchup_period(self, matchup_period: int) -> tuple[Matchup, ...]:
        return tuple(
            matchup
            for matchup in self.matchups
            if matchup.matchup_period == matchup_period
        )

    def current(self) -> tuple[Matchup, ...]:
        return self.for_matchup_period(self.current_matchup_period)

    def remaining(self) -> tuple[Matchup, ...]:
        """Every matchup from the period in progress onward, that one included."""
        return tuple(
            matchup
            for matchup in self.matchups
            if matchup.matchup_period >= self.current_matchup_period
        )


def _side(payload: Mapping[str, Any]) -> MatchupSide:
    return MatchupSide(
        team_id=payload["teamId"],
        points=payload.get("totalPointsLive", payload["totalPoints"]),
        projected_points=payload.get("totalProjectedPointsLive"),
        pregame_projected_points=payload.get("totalProjectedPoints"),
    )


def _matchup(payload: Mapping[str, Any]) -> Matchup:
    home = payload.get("home")
    if home is None:
        raise ValueError("a matchup with no teams")
    away = payload.get("away")
    return Matchup(
        matchup_id=payload["id"],
        matchup_period=payload["matchupPeriodId"],
        home=_side(home),
        away=_side(away) if away is not None else None,
        winner=payload["winner"],
    )


def parse_league_schedule(payload: Any) -> LeagueSchedule:
    """Build the fantasy schedule from `mMatchupScore` and `mSettings` together.

    ESPN answers an unrecognized view with a body that simply omits it, so a
    missing key here is a read that never happened rather than a league with no
    schedule.
    """
    payload = payload or {}
    schedule = payload.get("schedule")
    settings = (payload.get("settings") or {}).get("scheduleSettings")
    status = payload.get("status")
    if schedule is None or settings is None or status is None:
        raise ValueError("no schedule, schedule settings, or status")

    return LeagueSchedule(
        current_matchup_period=status["currentMatchupPeriod"],
        regular_season_matchup_periods=settings["matchupPeriodCount"],
        scoring_periods={
            int(period): tuple(weeks)
            for period, weeks in settings["matchupPeriods"].items()
        },
        matchups=tuple(_matchup(entry) for entry in schedule),
    )
