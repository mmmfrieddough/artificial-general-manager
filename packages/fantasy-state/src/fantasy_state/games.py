"""Canonical NFL game records and the week schedules they form."""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from fantasy_state._time import require_aware_datetimes


class GameStatus(Enum):
    """What the source says has become of a game.

    Postponement, suspension, and cancellation stay distinct rather than
    collapsing into one not-played value. ESPN publishes a scoring rule for
    suspension and resumption only; cancelled, relocated, and never-resumed
    games are unaddressed, so nothing may be extended to them by analogy.
    """

    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    FINAL = "final"
    POSTPONED = "postponed"
    SUSPENDED = "suspended"
    CANCELED = "canceled"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class NflGame:
    """`kickoff` is the *scheduled* kickoff, which is the time ESPN locks a
    player against; a game running late does not move it.

    `rescheduled_from` and `relocated_from` keep the prior kickoff and venue
    rather than being overwritten by them. ESPN publishes no lock rule for a
    game moved after lineups were set, so a consumer has to be able to see that
    it moved and decide for itself.
    """

    game_id: str
    season: int
    week: int
    home_team: str
    away_team: str
    status: GameStatus
    kickoff: datetime | None
    venue: str | None = None
    rescheduled_from: datetime | None = None
    relocated_from: str | None = None

    def __post_init__(self) -> None:
        require_aware_datetimes(self)


class TeamWeekStatus(Enum):
    """What a week's schedule establishes about one NFL team.

    `GAME` means the schedule holds a game for the team, not that it will be
    played; whether it still will be is the game's own `GameStatus`.
    """

    GAME = "game"
    BYE = "bye"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class TeamWeek:
    """What one team is doing in one NFL week, or that it is not established."""

    team: str
    season: int
    week: int
    status: TeamWeekStatus
    game: NflGame | None

    @property
    def opponent(self) -> str | None:
        if self.game is None:
            return None
        if self.game.home_team == self.team:
            return self.game.away_team
        return self.game.home_team


@dataclass(frozen=True, slots=True)
class WeekSchedule:
    """The canonical games for one NFL week.

    `complete` records whether the source published every game in the week, and
    defaults to false because a bye is read off the *absence* of a game: a team
    missing from a partial week is unknown, not idle. A false bye is not inert
    either way: a bye carrying a positive projection is a hard conflict the
    renderer alerts on, so a false one produces a false alarm rather than
    silence.

    The checks reject a schedule `team_week` would answer confidently and
    wrongly. The duplicate-team case is the quiet one: `team_week` returns the
    first match, so a lock would bind against whichever game the source listed
    first.
    """

    season: int
    week: int
    games: tuple[NflGame, ...]
    complete: bool = False

    def __post_init__(self) -> None:
        misfiled = [
            game.game_id
            for game in self.games
            if game.season != self.season or game.week != self.week
        ]
        if misfiled:
            raise ValueError(
                f"season {self.season} week {self.week} schedule holds games "
                f"from elsewhere: {', '.join(misfiled)}"
            )

        if self.complete and not self.games:
            raise ValueError(
                f"season {self.season} week {self.week} schedule is complete "
                f"and empty, which would put every team on bye"
            )

        appearances = Counter(
            team for game in self.games for team in (game.home_team, game.away_team)
        )
        repeated = sorted(team for team, count in appearances.items() if count > 1)
        if repeated:
            raise ValueError(
                f"season {self.season} week {self.week} schedule holds more than "
                f"one game for: {', '.join(repeated)}"
            )

    def team_week(self, team: str) -> TeamWeek:
        """The team's week, reading a bye off the absence of a game.

        `team` is trusted to be the same abbreviation the games carry: an
        unrecognized one is indistinguishable from a bye in a complete week.
        Reconciling abbreviations across sources is a separate problem, and an
        unresolved one.
        """
        game = next((g for g in self.games if team in (g.home_team, g.away_team)), None)
        if game is not None:
            status = TeamWeekStatus.GAME
        else:
            status = TeamWeekStatus.BYE if self.complete else TeamWeekStatus.UNKNOWN
        return TeamWeek(
            team=team, season=self.season, week=self.week, status=status, game=game
        )
