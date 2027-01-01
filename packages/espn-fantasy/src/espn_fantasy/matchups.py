"""The fantasy schedule: who plays whom, in which period, and where it stands."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Literal, cast, get_args

from .players import StatLine, weekly_projection, weekly_result
from .teams import WinLoss

Decision = Literal["HOME", "AWAY", "TIE"]
_DECISIONS = frozenset(get_args(Decision))

NO_PLAYOFF_TIER = "NONE"

PLAYOFF_BRACKET_NAMES = {
    "WINNERS_BRACKET": "winner's bracket",
    "WINNERS_CONSOLATION_LADDER": "winner's consolation ladder",
    "LOSERS_CONSOLATION_LADDER": "consolation ladder",
}
"""Each playoff tier by the heading ESPN's playoffs page gives it."""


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

    win_probability: float | None
    """ESPN's own chance, from 0 to 1, that this side wins, served for the
    period in progress and no other."""

    points_by_week: Mapping[int, float] = field(default_factory=dict)
    """What each week of the period added to its score, for those scored so
    far."""


@dataclass(frozen=True, slots=True)
class Matchup:
    matchup_id: int
    matchup_period: int
    home: MatchupSide
    away: MatchupSide | None
    """Absent where the team has no opponent: the odd team where a league's
    team count leaves one unpaired, a top seed's first-round bye, or the team
    sitting out an odd-sized consolation ladder. ESPN scores such a team but
    never decides its matchup."""

    winner: str
    """ESPN's own token, as sent. `UNDECIDED` until a period is decided; what it
    reads then is not a known set."""

    playoff_tier: str
    """ESPN's own token for the playoff bracket the matchup is in, `NONE`
    outside one."""

    @property
    def settled(self) -> bool:
        return self.winner != "UNDECIDED"

    @property
    def bracket(self) -> str | None:
        """The playoff bracket this matchup is in, by ESPN's name for it, and
        nothing where ESPN names none, as in the regular season. A tier nothing
        here names is ESPN's token as sent."""
        if self.playoff_tier == NO_PLAYOFF_TIER:
            return None
        return PLAYOFF_BRACKET_NAMES.get(self.playoff_tier, self.playoff_tier)

    @property
    def decision(self) -> Decision | None:
        """Which side ESPN gave the matchup to, or a tie; nothing while it is
        undecided or where ESPN's token is none of those."""
        return cast(Decision, self.winner) if self.winner in _DECISIONS else None


@dataclass(frozen=True, slots=True)
class WeekScore:
    scoring_period: int
    points: float


@dataclass(frozen=True, slots=True)
class LeagueSchedule:
    current_matchup_period: int
    regular_season_matchup_periods: int
    scoring_periods: Mapping[int, tuple[int, ...]]
    """The weeks each matchup period covers. A playoff round can span two."""

    matchups: tuple[Matchup, ...]
    divisions: Mapping[int, str]
    """Each division's name, by the id a team carries. ESPN holds a league
    without divisions as one division, so only two or more divide it."""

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

    def meeting(
        self, team_id: int, *, scoring_period: int
    ) -> tuple[MatchupSide, MatchupSide] | None:
        """This team's side of the matchup it plays in the period in progress,
        then its opponent's, where that period covers this one week alone.
        Nothing where the team is unpaired."""
        if self.scoring_periods.get(self.current_matchup_period) != (scoring_period,):
            return None
        return self.pairing(team_id)

    def pairing(self, team_id: int) -> tuple[MatchupSide, MatchupSide] | None:
        """This team's side of the matchup in progress, then its opponent's,
        however many weeks it covers. Nothing where the team is unpaired."""
        return next(
            (
                (one, other)
                for matchup in self.current()
                if matchup.away is not None
                for one, other in (
                    (matchup.home, matchup.away),
                    (matchup.away, matchup.home),
                )
                if one.team_id == team_id
            ),
            None,
        )

    def weekly_scores(self, team_id: int) -> tuple[WeekScore, ...]:
        """What the team scored in each week ESPN has settled, in order.

        A period covering two weeks is left out, since only its total is
        carried and that is no one week's score.
        """
        scores: list[WeekScore] = []
        for matchup in sorted(self.matchups, key=lambda one: one.matchup_period):
            weeks = self.scoring_periods.get(matchup.matchup_period, ())
            if not matchup.settled or len(weeks) != 1:
                continue
            scores.extend(
                WeekScore(scoring_period=weeks[0], points=side.points)
                for side in (matchup.home, matchup.away)
                if side is not None and side.team_id == team_id
            )
        return tuple(scores)

    def head_to_head(self, team_id: int) -> Mapping[int, WinLoss]:
        """The team's regular-season record against each opponent it has met,
        by the opponent's team id.

        ESPN's winner decides each meeting rather than the scores, since a
        league's tie rule can hand a level score to one side.
        """
        records: dict[int, WinLoss] = {}
        for matchup in self.regular_season().matchups:
            decision = matchup.decision
            if matchup.away is None or decision is None:
                continue
            if matchup.home.team_id == team_id:
                side, opponent = "HOME", matchup.away.team_id
            elif matchup.away.team_id == team_id:
                side, opponent = "AWAY", matchup.home.team_id
            else:
                continue
            record = records.get(opponent, WinLoss())
            if decision == "TIE":
                record = replace(record, ties=record.ties + 1)
            elif decision == side:
                record = replace(record, wins=record.wins + 1)
            else:
                record = replace(record, losses=record.losses + 1)
            records[opponent] = record
        return records

    def division_name(self, division_id: int) -> str | None:
        """The division's name where the league is divided, and nothing where
        it is not or the id names no division this read carries."""
        if len(self.divisions) < 2:
            return None
        return self.divisions.get(division_id)

    def regular_season(self) -> "LeagueSchedule":
        """The same schedule without its playoff rounds."""
        return replace(
            self,
            matchups=tuple(
                matchup
                for matchup in self.matchups
                if matchup.matchup_period <= self.regular_season_matchup_periods
            ),
        )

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
        win_probability=payload.get("winProbability"),
        points_by_week={
            int(week): points
            for week, points in (payload.get("pointsByScoringPeriod") or {}).items()
        },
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
        playoff_tier=payload["playoffTierType"],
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
    return recorded_schedule(
        schedule,
        matchup_period=status["currentMatchupPeriod"],
        settings=payload["settings"],
    )


def recorded_schedule(
    matchups: Iterable[Mapping[str, Any]],
    *,
    matchup_period: int,
    settings: Mapping[str, Any],
) -> LeagueSchedule:
    """The fantasy schedule from each matchup's record, the matchup period in
    progress, and the league's `settings`."""
    schedule = settings["scheduleSettings"]
    return LeagueSchedule(
        current_matchup_period=matchup_period,
        regular_season_matchup_periods=schedule["matchupPeriodCount"],
        scoring_periods={
            int(period): tuple(weeks)
            for period, weeks in schedule["matchupPeriods"].items()
        },
        matchups=tuple(_matchup(entry) for entry in matchups),
        divisions={
            division["id"]: division["name"] for division in schedule["divisions"]
        },
    )


@dataclass(frozen=True, slots=True)
class LineupEntry:
    """One player where a team had him in one week, and what that week held
    for him."""

    lineup_slot_id: int
    player_id: int
    name: str
    default_position_id: int
    pro_team_id: int
    projection: StatLine | None
    result: StatLine | None
    """Nothing before his game, in a week his team does not play, and for a
    week still to come."""


@dataclass(frozen=True, slots=True)
class BoxScoreSide:
    team_id: int
    team_name: str
    points: float | None
    """What the starters scored in the week, so far while it is played.
    Nothing for a week not yet started."""

    projected_points: float | None
    """ESPN's pregame projection for the starters, which it does not revise
    as games are played."""

    lineup: tuple[LineupEntry, ...]
    """Every player the team held that week. A starting slot nobody filled
    has no entry."""


@dataclass(frozen=True, slots=True)
class BoxScore:
    matchup_id: int
    matchup_period: int
    home: BoxScoreSide
    away: BoxScoreSide | None
    """Absent where the team has no opponent: the odd team where a league's
    team count leaves one unpaired, a top seed's first-round bye, or the team
    sitting out an odd-sized consolation ladder."""


def _lineup_entry(
    payload: Mapping[str, Any], *, season: int, scoring_period: int
) -> LineupEntry:
    entry = payload["playerPoolEntry"]
    player = entry["player"]
    return LineupEntry(
        lineup_slot_id=payload["lineupSlotId"],
        player_id=player["id"],
        name=player["fullName"],
        default_position_id=player["defaultPositionId"],
        pro_team_id=player["proTeamId"],
        projection=weekly_projection(
            entry, season=season, scoring_period=scoring_period
        ),
        result=weekly_result(entry, season=season, scoring_period=scoring_period),
    )


def _box_score_side(
    payload: Mapping[str, Any],
    teams: Mapping[int, str],
    *,
    season: int,
    scoring_period: int,
) -> BoxScoreSide:
    lineup = payload.get("rosterForCurrentScoringPeriod")
    if lineup is None:
        raise ValueError(f"no lineup for team {payload['teamId']}")
    return BoxScoreSide(
        team_id=payload["teamId"],
        team_name=teams[payload["teamId"]],
        # A week of a period spanning two is scored on its own here, where
        # `totalPoints` is the period's.
        points=(payload.get("pointsByScoringPeriod") or {}).get(str(scoring_period)),
        projected_points=payload.get("totalProjectedPoints"),
        lineup=tuple(
            _lineup_entry(entry, season=season, scoring_period=scoring_period)
            for entry in lineup["entries"]
        ),
    )


def parse_box_scores(
    payload: Any, *, season: int, scoring_period: int
) -> tuple[BoxScore, ...]:
    """Build the matchups of the period covering one week, each side's lineup
    as it stood that week, from `mBoxscore` and `mMatchupScore` read together.

    `mBoxscore` names the players and carries the period map, and
    `mMatchupScore` carries each side's projection and its points by week.
    Every other period's matchups arrive too, without lineups.
    """
    payload = payload or {}
    schedule = payload.get("schedule")
    teams = payload.get("teams")
    settings = (payload.get("settings") or {}).get("scheduleSettings")
    if schedule is None or teams is None or settings is None:
        raise ValueError("no schedule, teams, or schedule settings")
    (matchup_period,) = (
        int(period)
        for period, weeks in settings["matchupPeriods"].items()
        if scoring_period in weeks
    )
    names = {team["id"]: team["name"] for team in teams}

    def side(side_payload: Mapping[str, Any]) -> BoxScoreSide:
        return _box_score_side(
            side_payload, names, season=season, scoring_period=scoring_period
        )

    return tuple(
        BoxScore(
            matchup_id=entry["id"],
            matchup_period=matchup_period,
            home=side(entry["home"]),
            away=None if entry.get("away") is None else side(entry["away"]),
        )
        for entry in schedule
        if entry["matchupPeriodId"] == matchup_period
    )
