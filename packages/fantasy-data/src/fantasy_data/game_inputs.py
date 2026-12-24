"""What each NFL game of a week looked like before it kicked off, as the
recorder kept it: both clubs' projected stat lines and the chance each player
sits. Nothing here depends on a fantasy league."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, cast

from espn_fantasy import NflGame, Player
from espn_fantasy.nfl_games import FREE_AGENT_TEAM
from fantasy_engine.nfl_lines import leftover, recover, shortfall
from fantasy_state import (
    TEMPLATE,
    Attempt,
    Participation,
    PlayerDetails,
    SqliteHistory,
    absence,
    espn_participation,
    espn_status,
    nfl_players_at,
    nfl_schedule_at,
    period_at,
)

from .playing import health_by_player

type Lines = Mapping[int, Mapping[int, float]]
"""Projected stats by player and stat id. A stat ESPN left out reads as zero."""

_GAMES_PLAYED = 210
"""The one stat ESPN gives a player it projects nothing for."""


@dataclass(frozen=True, slots=True)
class GameInput:
    """One NFL game before kickoff. Pairs put the home club first."""

    game: NflGame
    read_at: datetime | None
    """The read the lines come from: the latest one, or once the game has
    kicked off, the last before that. Nothing where there was none."""

    sides: tuple[Lines, Lines]
    positions: Mapping[int, int]
    """ESPN's position id for every player on either club, projected or not."""

    sits: Mapping[int, float]
    """Each player's chance of missing the game, as things stand now. A player
    ruled out during it misses the rest, at 1."""

    incomplete: str | None
    """Why the lines are not both whole teams', and nothing where they are."""


@dataclass(frozen=True, slots=True)
class _Read:
    """Every club's lines for one week as one read gave them, repaired."""

    at: datetime
    players: Mapping[int, PlayerDetails]
    clubs: Mapping[int, dict[int, Mapping[int, float]]]


def _read(
    history: SqliteHistory,
    read: Attempt,
    *,
    season: int,
    week: int,
    playing: frozenset[int],
) -> _Read:
    players = history.players_at(season=season, at=read.attempt_id)
    projected = history.projections_at(
        season=season, player_ids=players, weeks=[week], at=read.attempt_id
    )
    clubs: dict[int, dict[int, Mapping[int, float]]] = {club: {} for club in playing}
    clubless: dict[int, Mapping[int, float]] = {}
    for (player_id, _), stats in sorted(projected.items()):
        if not stats.keys() - {_GAMES_PLAYED}:
            continue
        # Counter's type allows only whole counts, and projections are fractional.
        line: Mapping[int, float] = Counter(cast(Any, stats))
        club = players[player_id].pro_team_id
        if club == FREE_AGENT_TEAM:
            clubless[player_id] = line
        elif club in clubs:
            clubs[club][player_id] = line
    for player_id, club in recover(clubs, clubless).items():
        clubs[club][player_id] = clubless[player_id]
        players[player_id] = replace(players[player_id], pro_team_id=club)
    for lines in clubs.values():
        ruled_out = [
            player_id
            for player_id in lines
            if espn_participation(espn_status(players[player_id].injury_status))
            is Participation.EXCLUDED
        ]
        if (extra := leftover(lines, ruled_out)) is not None:
            del lines[extra]
    return _Read(datetime.fromtimestamp(read.finished_at, UTC), players, clubs)


def game_inputs(
    history: SqliteHistory, *, season: int, week: int, now: datetime
) -> tuple[GameInput, ...]:
    """Every game of the week as the recorder had it at `now`, in kickoff
    order, and none before it had read the season or once the season is over.
    `history` is the installation's own, which the injury news is read from
    too."""
    latest = history.latest_attempt(by=now.timestamp())
    if latest is None:
        return ()
    at = latest.attempt_id
    schedule = nfl_schedule_at(history, season=season, at=at)
    last = history.last_kept(source=TEMPLATE, season=season, at=at)
    if schedule is None or last is None:
        return ()
    if (standing := period_at(schedule, now)) is None:
        return ()
    current, _ = standing
    games = {
        game.game_id: game
        for (_, period), game in schedule.games.items()
        if period == week
    }
    playing = frozenset(
        club
        for game in games.values()
        for club in (game.home_team_id, game.away_team_id)
    )

    reads: dict[int, _Read] = {}

    def read_for(game: NflGame) -> _Read | None:
        found: Attempt | None = last
        if game.kickoff is not None and game.kickoff <= now:
            before = history.latest_attempt(by=game.kickoff.timestamp())
            found = (
                None
                if before is None
                else history.last_kept(
                    source=TEMPLATE, season=season, at=before.attempt_id
                )
            )
        if found is None:
            return None
        if found.attempt_id not in reads:
            reads[found.attempt_id] = _read(
                history, found, season=season, week=week, playing=playing
            )
        return reads[found.attempt_id]

    known = nfl_players_at(history, season=season, week=current, at=at)
    rosters: dict[int, dict[int, Player]] = {}
    for game in games.values():
        read = read_for(game)
        rosters[game.game_id] = {
            # His club as of the game, since he can have moved after it.
            player_id: replace(known[player_id], pro_team_id=details.pro_team_id)
            for player_id, details in (() if read is None else read.players.items())
            if player_id in known
            and details.pro_team_id in (game.home_team_id, game.away_team_id)
        }
    everyone = [player for roster in rosters.values() for player in roster.values()]
    lines = history.projections_at(
        season=season,
        player_ids=[player.player_id for player in everyone],
        weeks=[current],
        at=at,
    )
    health = health_by_player(
        everyone,
        # Only whether ESPN projects him at all is read, not for how much.
        projected={
            player_id: float(bool(stats.keys() - {_GAMES_PLAYED}))
            for (player_id, _), stats in lines.items()
        },
        schedule=schedule,
        season=season,
        period=current,
        now=now,
        at=at,
    )

    inputs = []
    for game in sorted(
        games.values(),
        key=lambda one: (one.kickoff is None, one.kickoff or now, one.game_id),
    ):
        read = read_for(game)
        roster = rosters[game.game_id]
        sits = {}
        for player_id, player in roster.items():
            ruled_out, chance = absence(
                schedule,
                player,
                health.get(player_id),
                week=week,
                current=current,
                now=now,
            )
            sits[player_id] = 1.0 if ruled_out else chance or 0.0
        clubs = game.home_team_id, game.away_team_id
        home, away = (
            {
                player_id: line
                for player_id, line in (
                    {} if read is None else read.clubs[club]
                ).items()
                if player_id in roster
            }
            for club in clubs
        )
        incomplete = None
        if read is None:
            incomplete = "no projections were recorded before its kickoff"
        else:
            for club, side in zip(clubs, (home, away)):
                if (short := shortfall(side)) is not None:
                    incomplete = f"{schedule.teams[club].abbrev}: {short}"
                    break
        inputs.append(
            GameInput(
                game=game,
                read_at=None if read is None else read.at,
                sides=(home, away),
                positions={
                    player_id: player.default_position_id
                    for player_id, player in roster.items()
                },
                sits=sits,
                incomplete=incomplete,
            )
        )
    return tuple(inputs)
