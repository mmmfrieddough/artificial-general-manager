"""Every team's chance of the playoffs, a bye and the title, from the league as
this turn reads it.

Each team starts its highest-projected lineup in every week still to come.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from espn_fantasy import (
    League,
    LeagueSchedule,
    Matchup,
    MatchupSide,
    NflGame,
    NflSeasonSchedule,
    Player,
    PlayerRead,
    Roster,
    Team,
    TeamWeekKind,
)
from fantasy_engine import (
    Fixture,
    LineupCandidate,
    PlayerGame,
    Position,
    Result,
    Season,
    SeasonOdds,
    Starter,
    TeamScore,
    Winner,
    lineup_score,
    lineup_spread,
    optimize_current_lineup,
)
from fantasy_state import Participation, espn_availability, espn_participation

from .starters import POSITIONS, lineup, period_games, starting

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

    live_period: int | None = None
    """The matchup period in play, whose matchups are centred on ESPN's live
    projection for each side rather than on the best lineup."""


def unsupported(league: League) -> str | None:
    """Why the odds cannot be played out for this league at all, before
    anything is read for them."""
    if not league.ranks_on_record:
        return f"the {league.scoring_type} format ranks on no record"
    return None


def season_weeks(schedule: LeagueSchedule) -> tuple[int, ...]:
    """The weeks still to be played, the one in progress included, that the
    odds need projections for."""
    return tuple(
        sorted(
            week
            for period, weeks in schedule.scoring_periods.items()
            if period >= schedule.current_matchup_period
            for week in weeks
        )
    )


def started_games(
    schedule: LeagueSchedule, nfl: NflSeasonSchedule, *, now: datetime
) -> list[NflGame]:
    """The NFL games of the current matchup period that have kicked off, while
    a matchup in it is still undecided. Nothing once ESPN has settled the
    period, since a settled matchup is not played out again."""
    if all(matchup.settled for matchup in schedule.current()):
        return []
    return [
        game
        for game in period_games(schedule, nfl)
        if game.kickoff is not None and game.kickoff <= now
    ]


def _result(matchup: Matchup, away: MatchupSide) -> Result:
    """ESPN's winner once it has settled the matchup, and until then whoever
    has more points."""
    home = matchup.home
    if matchup.settled and matchup.winner in _WINNERS:
        winner = _WINNERS[matchup.winner]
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


def _game(nfl: NflSeasonSchedule, player: Player, week: int) -> PlayerGame | None:
    team_week = nfl.team_week(player.pro_team_id, week)
    if team_week.kind in (TeamWeekKind.BYE, TeamWeekKind.NO_CLUB):
        return None
    return PlayerGame(
        kickoff=None if team_week.game is None else team_week.game.kickoff
    )


def _best_lineup(
    roster: Roster,
    projections: Mapping[int, float],
    nfl: NflSeasonSchedule,
    *,
    league: League,
    week: int,
    now: datetime,
) -> list[tuple[Position, float]]:
    """Each starter of the highest-projected lineup and his projection."""
    players = {entry.player.player_id: entry.player for entry in roster.entries}
    # A designation speaks to this week's game, and a later week ESPN expects
    # him to miss already carries no projection.
    current = week == league.current_scoring_period
    candidates = [
        LineupCandidate(
            player_id=entry.player.player_id,
            eligible_slots=frozenset(entry.player.eligible_slots),
            slot=entry.lineup_slot_id,
            game=_game(nfl, entry.player, week),
            projection=projections.get(entry.player.player_id, 0.0),
            ruled_out=current
            and espn_participation(
                espn_availability(entry.player, observed_at=now).status
            )
            is Participation.EXCLUDED,
        )
        for entry in roster.entries
    ]
    best = optimize_current_lineup(
        candidates, starting_slots=league.roster.starting_slot_counts, now=now
    )
    return [
        (
            _position(players[placement.player_id]),
            projections.get(placement.player_id, 0.0),
        )
        for placement in best.placements
    ]


def _live_spread(
    roster: Roster,
    projections: Mapping[int, Mapping[int, float]],
    nfl: NflSeasonSchedule,
    played: Mapping[int, float],
    *,
    league: League,
    weeks: Sequence[int],
    now: datetime,
) -> float:
    """The spread of what is left of a set lineup's games: this week's as they
    stand, and every later week of the period whole."""
    slots = league.roster.starting_slot_counts
    current = league.current_scoring_period
    starters = lineup(
        roster, slots, nfl, played, week=current, now=now, unprojected=0.0
    )
    if starters is None:
        raise ValueError(
            f"a starter of team {roster.team_id} in the period in play"
            " has no figure to spread"
        )
    for week in weeks:
        if week <= current:
            continue
        starters.extend(
            Starter(_position(entry.player), points)
            for entry in starting(roster, slots)
            if _game(nfl, entry.player, week) is not None
            and (points := projections[week].get(entry.player.player_id, 0.0)) > 0
        )
    # As in a week still to come, a starter projected for nothing adds no
    # spread.
    return lineup_spread(starter for starter in starters if starter.projection > 0)


def build_season(
    *,
    league: League,
    schedule: LeagueSchedule,
    teams: Sequence[Team],
    rosters: Sequence[Roster],
    figures: Mapping[int, PlayerRead],
    nfl: NflSeasonSchedule,
    live_games: Mapping[int, float] | None,
    now: datetime,
) -> Season:
    """The season as the engine plays it out.

    `figures` holds one read per week in `season_weeks`, and the rosters carry
    each player's figures for the current week. `live_games` is how much of
    each game of the current period has been played, from 0 to 1, by game id,
    while the period is in play, and nothing before it starts. A league the
    odds cannot play out is refused rather than answered.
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
    if live_games is not None:
        for matchup in schedule.current():
            if matchup.settled:
                continue
            for side in (matchup.home, matchup.away):
                if side is None:
                    continue
                if side.projected_points is None:
                    raise ValueError(
                        f"ESPN served no live projection for team {side.team_id}"
                    )
                scores[(current, side.team_id)] = TeamScore(
                    side.projected_points,
                    _live_spread(
                        by_team[side.team_id],
                        projections,
                        nfl,
                        live_games,
                        league=league,
                        weeks=schedule.scoring_periods[current],
                        now=now,
                    ),
                )
    for period in schedule.matchup_periods():
        if period < current or (live_games is not None and period == current):
            continue
        for team in teams:
            scores[(period, team.team_id)] = lineup_score(
                starter
                for week in schedule.scoring_periods[period]
                for starter in _best_lineup(
                    by_team[team.team_id],
                    projections.get(week, {}),
                    nfl,
                    league=league,
                    week=week,
                    now=now,
                )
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
