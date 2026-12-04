"""Every team's chance of the playoffs, a bye and the title, from the league as
this turn reads it.

Each team starts its highest-projected lineup in every week still to come. A
matchup counts once ESPN settles it, and until then is played out from pregame
projections, whatever has been scored in it so far.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from espn_fantasy import (
    League,
    LeagueSchedule,
    Matchup,
    MatchupSide,
    NflSeasonSchedule,
    Player,
    PlayerRead,
    Roster,
    Team,
)
from fantasy_engine import (
    Fixture,
    LineupCandidate,
    Position,
    Result,
    Season,
    SeasonOdds,
    Starter,
    TeamScore,
    Winner,
    lineup_score,
    optimize_current_lineup,
)
from fantasy_state import (
    POSITIONS,
    Participation,
    espn_availability,
    espn_participation,
    player_game,
)

SEASON_RUNS = 2_000
"""Sized so the calculation adds about half a second to a turn on a small
two-core host while it runs inside the turn."""

SEASON_SEED = 0
"""Fixed, so a turn and the next give the same odds when nothing changed."""

_WINNERS = {"HOME": Winner.HOME, "AWAY": Winner.AWAY, "TIE": Winner.TIE}


@dataclass(frozen=True, slots=True)
class SeasonOutlook:
    odds: SeasonOdds | None
    unavailable: str | None
    """Why there are no odds this turn, and nothing where there are."""


def unsupported(league: League) -> str | None:
    """Why the odds cannot be played out for this league at all, before
    anything is read for them."""
    if not league.ranks_on_record:
        return f"the {league.scoring_type} format ranks on no record"
    return None


def season_weeks(schedule: LeagueSchedule, *, current_week: int) -> tuple[int, ...]:
    """The weeks still to be played whose projections the odds read: every week
    of the current matchup period and the ones after it, except the current
    week, whose projections come with the rosters."""
    return tuple(
        sorted(
            week
            for period, weeks in schedule.scoring_periods.items()
            if period >= schedule.current_matchup_period
            for week in weeks
            if week != current_week
        )
    )


def _result(matchup: Matchup, away: MatchupSide) -> Result:
    """ESPN's winner once it has decided the matchup, and until then whoever
    has more points."""
    home = matchup.home
    if matchup.decision is not None:
        winner = _WINNERS[matchup.decision]
    elif home.points == away.points:
        winner = Winner.TIE
    else:
        winner = Winner.HOME if home.points > away.points else Winner.AWAY
    return Result(
        period=matchup.matchup_period,
        home=home.team_id,
        away=away.team_id,
        home_points=home.points,
        away_points=away.points,
        winner=winner,
    )


def _position(player: Player) -> Position:
    position = POSITIONS.get(player.default_position_id)
    if position is None:
        raise ValueError(f"{player.name} plays no position the odds can score")
    return position


def week_projections(read: PlayerRead, *, season: int) -> dict[int, float]:
    """Each player's projection for the week the read was asked for, by
    player id. A player missing here, or carrying no figure, scores nothing."""
    projections: dict[int, float] = {}
    for player in read.players:
        line = player.pregame_projection(
            season=season, scoring_period=read.scoring_period
        )
        if line is not None and line.points is not None:
            projections[player.player_id] = line.points
    return projections


def _roster_projections(rosters: Sequence[Roster]) -> dict[int, float]:
    """The current week's projections, which the rosters carry."""
    return {
        entry.player.player_id: entry.projection.points
        for roster in rosters
        for entry in roster.entries
        if entry.projection is not None and entry.projection.points is not None
    }


def _best_lineup(
    roster: Roster,
    projections: Mapping[int, float],
    nfl: NflSeasonSchedule,
    *,
    league: League,
    week: int,
    now: datetime,
) -> list[Starter]:
    """The starters of the highest-projected lineup, before kickoff."""
    players = {entry.player.player_id: entry.player for entry in roster.entries}
    # A designation and ESPN's lock flag speak to this week, and a later week
    # ESPN expects him to miss already carries no projection.
    current = week == league.current_scoring_period
    candidates = {
        entry.player.player_id: LineupCandidate(
            player_id=entry.player.player_id,
            eligible_slots=frozenset(entry.player.eligible_slots),
            slot=entry.lineup_slot_id,
            game=player_game(
                nfl,
                entry.player,
                scoring_period=week,
                locked=current and entry.player.lineup_locked,
            ),
            projection=projections.get(entry.player.player_id, 0.0),
            ruled_out=current
            and espn_participation(
                espn_availability(entry.player, observed_at=now).status
            )
            is Participation.EXCLUDED,
        )
        for entry in roster.entries
    }
    best = optimize_current_lineup(
        list(candidates.values()),
        starting_slots=league.roster.starting_slot_counts,
        now=now,
    )
    starters = []
    for placement in best.placements:
        player = players[placement.player_id]
        candidate = candidates[placement.player_id]
        game = nfl.team_week(player.pro_team_id, week).game
        # As the optimizer scores him: nothing without a game or once ruled out.
        plays = candidate.game is not None and not candidate.ruled_out
        starters.append(
            Starter(
                _position(player),
                projections.get(player.player_id, 0.0) if plays else 0.0,
                club=None if game is None else player.pro_team_id,
                facing=None if game is None else game.opponent_of(player.pro_team_id),
            )
        )
    return starters


def build_season(
    *,
    league: League,
    schedule: LeagueSchedule,
    teams: Sequence[Team],
    rosters: Sequence[Roster],
    figures: Mapping[int, PlayerRead],
    nfl: NflSeasonSchedule,
    now: datetime,
) -> Season:
    """The season as the engine plays it out.

    `figures` holds one read per week in `season_weeks`, and the rosters carry
    each player's projection for the current week. A league the odds cannot
    play out is refused rather than answered.
    """
    current = schedule.current_matchup_period
    regular = schedule.regular_season_matchup_periods
    by_team = {roster.team_id: roster for roster in rosters}
    unread = [team.team_id for team in teams if team.team_id not in by_team]
    if unread:
        raise ValueError(f"no roster was read for team {unread[0]}")
    projections = {
        week: week_projections(read, season=league.season)
        for week, read in figures.items()
    }
    projections[league.current_scoring_period] = _roster_projections(rosters)
    played: list[Result] = []
    playoff_results: list[Result] = []
    to_play: list[Fixture] = []
    for matchup in schedule.matchups:
        away = matchup.away
        if away is None:
            continue
        decided = matchup.settled or matchup.matchup_period < current
        if matchup.matchup_period > regular:
            if decided:
                playoff_results.append(_result(matchup, away))
        elif decided:
            played.append(_result(matchup, away))
        else:
            to_play.append(
                Fixture(matchup.matchup_period, matchup.home.team_id, away.team_id)
            )

    scores: dict[tuple[int, int], TeamScore] = {}
    for period in schedule.matchup_periods():
        if period < current:
            continue
        for team in teams:
            scores[(period, team.team_id)] = lineup_score(
                _best_lineup(
                    by_team[team.team_id],
                    projections.get(week, {}),
                    nfl,
                    league=league,
                    week=week,
                    now=now,
                )
                for week in schedule.scoring_periods[period]
            )

    # ESPN updates the seeding in the nightly run that settles matchups, so
    # its seeds are final once every regular-season matchup is settled.
    seeds = None
    if all(
        matchup.settled
        for matchup in schedule.regular_season().matchups
        if matchup.away is not None
    ):
        seeds = [
            team.team_id
            for team in sorted(
                teams, key=lambda team: (team.playoff_seed, team.team_id)
            )
        ]
    return Season(
        divisions={team.team_id: team.division_id for team in teams},
        played=played,
        to_play=to_play,
        playoff_periods=[
            period for period in schedule.matchup_periods() if period > regular
        ],
        scores=scores,
        playoff_teams=league.playoff_team_count,
        tiebreaker=league.standings.seeding_tiebreaker,
        reseed=league.standings.playoff_reseed,
        seeds=seeds,
        playoff_results=playoff_results,
    )
