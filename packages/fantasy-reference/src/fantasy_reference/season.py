"""Every team's chance of the playoffs, a bye and the title, from the league as
this turn reads it.

Each team starts its highest-projected lineup in every week still to come. A
player ESPN projects nothing for scores nothing, which is what ESPN means by a
bye, an exclusion, or a week it expects him to miss.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from math import fsum, sqrt

from espn_fantasy import (
    POSITION_NAMES,
    League,
    LeagueSchedule,
    Matchup,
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
    TeamScore,
    Winner,
    lineup_score,
    optimize_current_lineup,
    typical_miss,
)
from fantasy_state import Participation, espn_availability, espn_participation

SEASON_RUNS = 10_000
SEASON_SEED = 0
"""Fixed, so a turn and the next give the same odds when nothing changed."""

POSITIONS = {
    position_id: Position(name.replace("/", ""))
    for position_id, name in POSITION_NAMES.items()
}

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
) -> tuple[NflGame, ...]:
    """The NFL games of the current matchup period that have kicked off, while
    a matchup in it is still undecided. Nothing once ESPN has settled the
    period, since a settled matchup is not played out again."""
    if all(matchup.settled for matchup in schedule.current()):
        return ()
    weeks = set(schedule.scoring_periods.get(schedule.current_matchup_period, ()))
    games = {
        game.game_id: game
        for (_, week), game in nfl.games.items()
        if week in weeks and game.kickoff is not None and game.kickoff <= now
    }
    return tuple(games[game_id] for game_id in sorted(games))


def _winner(matchup: Matchup) -> Winner:
    """ESPN's verdict once it has settled a matchup, and the points before."""
    if matchup.settled and matchup.winner in _WINNERS:
        return _WINNERS[matchup.winner]
    away = matchup.away
    if away is None or matchup.home.points == away.points:
        return Winner.TIE
    return Winner.HOME if matchup.home.points > away.points else Winner.AWAY


def _result(matchup: Matchup) -> Result:
    away = matchup.away
    if away is None:
        raise ValueError("an unpaired matchup has no result")
    return Result(
        period=matchup.matchup_period,
        home=matchup.home.team_id,
        away=away.team_id,
        home_points=matchup.home.points,
        away_points=away.points,
        winner=_winner(matchup),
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


def _best_lineup_week(
    roster: Roster,
    projections: Mapping[int, float],
    nfl: NflSeasonSchedule,
    *,
    league: League,
    week: int,
    now: datetime,
) -> TeamScore:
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
    by_id = {candidate.player_id: candidate for candidate in candidates}
    lineup = optimize_current_lineup(
        candidates, starting_slots=league.roster.starting_slot_counts, now=now
    )
    return lineup_score(
        (
            _position(players[placement.player_id]),
            by_id[placement.player_id].projection or 0.0,
        )
        for placement in lineup.placements
    )


def _combined(scores: Sequence[TeamScore]) -> TeamScore:
    """Weeks of one matchup period added together."""
    return TeamScore(
        mean=fsum(score.mean for score in scores),
        spread=sqrt(fsum(score.spread**2 for score in scores)),
    )


def _live_scores(
    schedule: LeagueSchedule,
    rosters: Mapping[int, Roster],
    projections: Mapping[int, Mapping[int, float]],
    nfl: NflSeasonSchedule,
    played: Mapping[int, float],
    *,
    league: League,
) -> dict[tuple[int, int], TeamScore]:
    """Each side still undecided in the period in play, centred on ESPN's live
    projection for it, with the spread of what is left of its starters' games.

    A game the feed does not list counts as unplayed.
    """
    period = schedule.current_matchup_period
    starting = league.roster.starting_slot_counts
    scores: dict[tuple[int, int], TeamScore] = {}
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
            roster = rosters.get(side.team_id)
            if roster is None:
                raise ValueError(f"no roster was read for team {side.team_id}")
            variance = 0.0
            for week in schedule.scoring_periods[period]:
                for entry in roster.entries:
                    game = nfl.team_week(entry.player.pro_team_id, week).game
                    points = projections.get(week, {}).get(entry.player.player_id, 0.0)
                    if entry.lineup_slot_id not in starting or game is None:
                        continue
                    if points > 0:
                        variance += typical_miss(
                            _position(entry.player), points
                        ) ** 2 * (1.0 - played.get(game.game_id, 0.0))
            scores[(period, side.team_id)] = TeamScore(
                side.projected_points, sqrt(variance)
            )
    return scores


def build_season(
    *,
    league: League,
    schedule: LeagueSchedule,
    teams: Sequence[Team],
    rosters: Sequence[Roster],
    figures: Mapping[int, PlayerRead],
    nfl: NflSeasonSchedule,
    games_played: Mapping[int, float],
    now: datetime,
) -> tuple[Season, int | None]:
    """The season as the engine plays it out, and the period centred on ESPN's
    live projection, if one is in play.

    `figures` holds one read per week in `season_weeks`, and `games_played` how much
    of each of `started_games` has been played, from 0 to 1, by game id. A
    league the odds cannot play out is refused rather than answered.
    """
    current = schedule.current_matchup_period
    regular = schedule.regular_season_matchup_periods
    by_team = {roster.team_id: roster for roster in rosters}
    projections = {
        week: week_projections(read, season=league.season)
        for week, read in figures.items()
    }
    played: list[Result] = []
    playoff_results: list[Result] = []
    to_play: list[Fixture] = []
    for matchup in schedule.matchups:
        if matchup.away is None:
            continue
        decided = matchup.settled or matchup.matchup_period < current
        if matchup.matchup_period > regular:
            if decided:
                playoff_results.append(_result(matchup))
        elif decided:
            played.append(_result(matchup))
        else:
            to_play.append(
                Fixture(
                    period=matchup.matchup_period,
                    home=matchup.home.team_id,
                    away=matchup.away.team_id,
                )
            )

    live = current if started_games(schedule, nfl, now=now) else None
    scores = (
        {}
        if live is None
        else _live_scores(
            schedule, by_team, projections, nfl, games_played, league=league
        )
    )
    for period in schedule.matchup_periods():
        if period < current or period == live:
            continue
        for team in teams:
            roster = by_team.get(team.team_id)
            if roster is None:
                raise ValueError(f"no roster was read for team {team.team_id}")
            scores[(period, team.team_id)] = _combined(
                [
                    _best_lineup_week(
                        roster,
                        projections.get(week, {}),
                        nfl,
                        league=league,
                        week=week,
                        now=now,
                    )
                    for week in schedule.scoring_periods[period]
                ]
            )

    # ESPN seeds the playoffs in the same nightly run that settles the last
    # regular-season matchup, so its seeds are final once every one is settled.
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
    season = Season(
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
    return season, live
