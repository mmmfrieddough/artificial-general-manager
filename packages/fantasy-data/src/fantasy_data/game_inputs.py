"""What each NFL game of a week looked like before it kicked off, as the
recorder kept it: both clubs' projected stat lines and the chance each player
sits. Nothing here depends on a fantasy league."""

from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, cast

from espn_fantasy import NflGame, Player
from espn_fantasy.nfl_games import FREE_AGENT_TEAM
from fantasy_engine.nfl_lines import (
    FIELD_GOAL_ATTEMPTS,
    lacking,
    leftover,
    recover,
    recover_kickers,
    typical_kicking,
    uneven,
)
from fantasy_engine.nfl_model import Line, Team, totals
from fantasy_engine.projection_model import K
from fantasy_engine.promoted_line import ATTEMPTS, CARRIES, GAMES, TARGETS
from fantasy_engine.scoring import ScoringRule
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

from .playing import health_by_player, lines_before_pulled

_WORK = {
    stat: ScoringRule(points=1.0)
    for stat in (ATTEMPTS, CARRIES, TARGETS, FIELD_GOAL_ATTEMPTS)
}
"""Sizes a line by its volume, so whether ESPN pulled one reads the same in
every league."""


@dataclass(frozen=True, slots=True)
class GameInput:
    """One NFL game before kickoff. Pairs put the home club first."""

    game: NflGame
    read_at: datetime | None
    """The read the lines come from: the latest one, or once the game has
    kicked off, the last before that. Nothing where there was none."""

    sides: tuple[Team, Team]
    """Every player on each club, with an empty line for one ESPN projects
    nothing for."""

    positions: Mapping[int, int]
    """Each player's position, by ESPN's id for it."""

    sits: Mapping[int, float]
    """Each player's chance of missing the game, as things stand now. A player
    ruled out during it misses the rest, at 1."""

    set_aside: frozenset[int]
    """Players ESPN has projected for more than their line here: a hurt one whose
    projection it withdrew or cut to a token, and one it ruled out and left a
    line on, which is dropped."""

    incomplete: str | None
    """Who either club has nobody projected as, without whom the game cannot be
    simulated."""

    uneven: bool = False
    """A club's receivers are projected for more or less than its passers, as when
    ESPN has moved a player's work and not yet the rest. The lines are as given."""

    typical: Mapping[int, Line] = field(default_factory=dict)
    """The average kicking line of the week's other clubs, by the kicker it stands in
    for where ESPN projects nobody to kick for his club. It is no projection of him,
    so only the simulation uses it."""

    @property
    def simulated(self) -> tuple[Team, Team]:
        """The lines the game is simulated on."""
        home, away = (
            {player: self.typical.get(player, line) for player, line in side.items()}
            for side in self.sides
        )
        return home, away


@dataclass(frozen=True, slots=True)
class _Read:
    """Every club's lines for one week as one read gave them, repaired."""

    attempt_id: int
    at: datetime
    players: Mapping[int, PlayerDetails]
    clubs: Mapping[int, Team]
    leftovers: frozenset[int]
    kicking: Line | None
    """What a club is projected to kick on average."""


def _designated(player: PlayerDetails) -> Participation:
    stated = espn_participation(espn_status(player.injury_status))
    return stated or Participation.UNKNOWN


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
        if not stats.keys() - {GAMES}:
            continue
        # Counter's type allows only whole counts, and projections are fractional.
        line: Mapping[int, float] = Counter(cast(Any, stats))
        club = players[player_id].pro_team_id
        if club == FREE_AGENT_TEAM:
            clubless[player_id] = line
        elif club in clubs:
            clubs[club][player_id] = line

    def place(found: Mapping[int, int]) -> None:
        for player_id, club in found.items():
            clubs[club][player_id] = clubless[player_id]
            players[player_id] = replace(players[player_id], pro_team_id=club)

    place(recover(clubs, clubless))
    leftovers = set()
    for lines in clubs.values():
        ruled_out = [
            player_id
            for player_id in lines
            if _designated(players[player_id]) is Participation.EXCLUDED
        ]
        if (extra := leftover(lines, ruled_out)) is not None:
            del lines[extra]
            leftovers.add(extra)
    # Placed by each club's touchdowns, so once those are put right.
    place(recover_kickers(clubs, clubless))
    return _Read(
        read.attempt_id,
        datetime.fromtimestamp(read.finished_at, UTC),
        players,
        clubs,
        frozenset(leftovers),
        typical_kicking(clubs.values()),
    )


def _reads(
    history: SqliteHistory,
    games: Collection[NflGame],
    *,
    season: int,
    week: int,
    now: datetime,
) -> dict[int, _Read]:
    """The read each game's lines come from, by game, leaving out a game with
    none."""
    playing = frozenset(
        club for game in games for club in (game.home_team_id, game.away_team_id)
    )
    kept: dict[int, _Read] = {}
    reads = {}
    for game in games:
        by = now if game.kickoff is None else min(now, game.kickoff)
        last = history.latest_attempt(by=by.timestamp())
        read = last and history.last_kept(
            source=TEMPLATE, season=season, at=last.attempt_id
        )
        if read is None:
            continue
        if read.attempt_id not in kept:
            kept[read.attempt_id] = _read(
                history, read, season=season, week=week, playing=playing
            )
        reads[game.game_id] = kept[read.attempt_id]
    return reads


def _rosters(
    games: Iterable[NflGame], reads: Mapping[int, _Read], known: Mapping[int, Player]
) -> dict[int, dict[int, Player]]:
    """Each game's players, by game, each with the club he plays it for. One
    who changes clubs during the week is in the first game that has a line for
    him, or without one, his latest club's."""
    found: dict[int, tuple[NflGame, Player]] = {}
    for game in games:
        if (read := reads.get(game.game_id)) is None:
            continue
        for player_id, details in read.players.items():
            club = details.pro_team_id
            if club not in (game.home_team_id, game.away_team_id):
                continue
            if player_id not in known:
                continue
            if player_id in found:
                earlier, player = found[player_id]
                if player_id in reads[earlier.game_id].clubs[player.pro_team_id]:
                    continue
            found[player_id] = game, replace(known[player_id], pro_team_id=club)
    rosters: dict[int, dict[int, Player]] = {game.game_id: {} for game in games}
    for player_id, (game, player) in sorted(found.items()):
        rosters[game.game_id][player_id] = player
    return rosters


def game_inputs(
    history: SqliteHistory,
    *,
    season: int,
    week: int,
    now: datetime,
    sits: Mapping[int, float] | None = None,
) -> tuple[GameInput, ...]:
    """Every game of the week as the recorder had it at `now`, in kickoff
    order, and none before it had read the season or once the season is over.
    A finished week is refused. `sits` holds chances of missing the week already
    worked out, which stand as given."""
    latest = history.latest_attempt(by=now.timestamp())
    if latest is None:
        return ()
    at = latest.attempt_id
    schedule = nfl_schedule_at(history, season=season, at=at)
    if schedule is None or (standing := period_at(schedule, now)) is None:
        return ()
    current, _ = standing
    if week < current:
        raise ValueError(f"week {week} is over")
    games = sorted(
        {game for (_, period), game in schedule.games.items() if period == week},
        key=lambda one: (one.kickoff is None, one.kickoff or now, one.game_id),
    )
    reads = _reads(history, games, season=season, week=week, now=now)
    known = nfl_players_at(history, season=season, week=current, at=at)
    rosters = _rosters(games, reads, known)
    everyone = [player for roster in rosters.values() for player in roster.values()]
    projected = history.projections_at(
        season=season,
        player_ids=[player.player_id for player in everyone],
        weeks=[current],
        at=at,
    )
    health = health_by_player(
        everyone,
        # Only whether ESPN projects him at all is read, not for how much.
        projected={
            player_id: float(bool(stats.keys() - {GAMES}))
            for (player_id, _), stats in projected.items()
        },
        schedule=schedule,
        season=season,
        period=current,
        now=now,
        at=at,
        history=history,
    )

    def sit_chance(player: Player) -> float:
        if sits is not None and player.player_id in sits:
            return sits[player.player_id]
        ruled_out, chance = absence(
            schedule,
            player,
            health.get(player.player_id),
            week=week,
            current=current,
            now=now,
        )
        return 1.0 if ruled_out else chance or 0.0

    inputs = []
    for game in games:
        read = reads.get(game.game_id)
        if read is None:
            inputs.append(
                GameInput(
                    game=game,
                    read_at=None,
                    sides=({}, {}),
                    positions={},
                    sits={},
                    set_aside=frozenset(),
                    incomplete="no projections were recorded before its kickoff",
                )
            )
            continue
        roster = rosters[game.game_id]
        withdrawn = lines_before_pulled(
            roster.values(),
            health=health,
            season=season,
            weeks=[week],
            rules=_WORK,
            at=read.attempt_id,
            history=history,
        )
        home, away = (
            {
                player_id: read.clubs[club].get(player_id, Counter())
                for player_id, player in roster.items()
                if player.pro_team_id == club
            }
            for club in (game.home_team_id, game.away_team_id)
        )
        typical = {}
        short = []
        for club, side in ((game.home_team_id, home), (game.away_team_id, away)):
            kickers = [p for p in side if roster[p].default_position_id == K]
            if read.kicking and kickers and totals(side)[FIELD_GOAL_ATTEMPTS] <= 0:
                # A designation stands after the kickoff, where a chance of sitting
                # does not.
                _, likeliest = min(
                    (_designated(read.players[p]).value, p) for p in kickers
                )
                typical[likeliest] = read.kicking
                side = {**side, likeliest: read.kicking}
            if (reason := lacking(side)) is not None:
                short.append(f"{schedule.teams[club].abbrev}: {reason}")
        inputs.append(
            GameInput(
                game=game,
                read_at=read.at,
                sides=(home, away),
                positions={
                    player_id: player.default_position_id
                    for player_id, player in roster.items()
                },
                sits={
                    player_id: sit_chance(player)
                    for player_id, player in roster.items()
                },
                set_aside=frozenset(player_id for player_id, _ in withdrawn)
                | (read.leftovers & roster.keys()),
                incomplete="; ".join(short) or None,
                uneven=uneven(home) or uneven(away),
                typical=typical,
            )
        )
    return tuple(inputs)
