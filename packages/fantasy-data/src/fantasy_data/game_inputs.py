"""What each NFL game of a week looked like before it kicked off, as the
recorder kept it: both clubs' projected stat lines and the chance each player
sits. Nothing here depends on a fantasy league."""

from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from functools import cache
from itertools import combinations
from math import nextafter
from typing import Any, cast

from espn_fantasy import NflGame, Player
from espn_fantasy.nfl_games import FREE_AGENT_TEAM
from fantasy_engine.nfl_draws import Branch
from fantasy_engine.nfl_lines import (
    FIELD_GOAL_ATTEMPTS,
    lacking,
    leftover,
    recover,
    recover_kickers,
    uneven,
)
from fantasy_engine.nfl_model import Line, ShortRuns, Team
from fantasy_engine.playing_chance import Health, miss_chance
from fantasy_engine.position import Position
from fantasy_engine.projection_model import QB, TE
from fantasy_engine.promoted_line import ATTEMPTS, CARRIES, GAMES, TARGETS, Listed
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

from .backup_passer import (
    backup_line,
    likely_backup,
    offense,
    starting_passer,
    starting_passers,
)
from .playing import (
    health_by_player,
    last_game_before,
    lines_before_pulled,
    questionable_players,
)

_WORK = {
    stat: ScoringRule(points=1.0)
    for stat in (ATTEMPTS, CARRIES, TARGETS, FIELD_GOAL_ATTEMPTS)
}
"""Sizes a line by its volume, so whether ESPN pulled one reads the same in
every league."""

_HANDOVER = 2 * 3600.0
"""Seconds before a withdrawal within which its work may already be a teammate's. The
longest seen is half an hour."""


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
    projection it withdrew or cut to a token, and one it left a line on after
    ruling him out or naming another starting quarterback, which is dropped."""

    incomplete: str | None
    """Who either club has nobody projected as, without whom the game cannot be
    simulated."""

    uneven: bool = False
    """A club's receivers are projected for more or less than its passers, as when
    ESPN has moved a player's work and not yet the rest. The lines are as given."""

    branches: tuple[tuple[Branch[Team], ...], tuple[Branch[Team], ...]] = ((), ())
    """Each club's other lines, by who of its players in doubt plays: those from before
    ESPN withdrew a player's projection where he plays, and with the backup passing
    where a starting quarterback sits. Where none fits, `sides` stand."""

    backups: frozenset[int] = frozenset()
    """The healthy backups who play where a starting quarterback sits. Few played in
    their club's last game, which elsewhere all but rules a player out, so `sits` has
    a healthy player's chance for them."""

    prior_carries: Mapping[int, tuple[int, ...]] = field(default_factory=dict)
    """Earlier distances to go for players projected to run without passing, in
    `sides` or in `branches`."""

    short_runs: tuple[ShortRuns, ShortRuns] = ((), ())

    questionable: frozenset[int] = frozenset()
    """Players Questionable on their club's final injury report who were limited in
    its last practice or missed it, whether or not they play."""


@dataclass(frozen=True, slots=True)
class _Read:
    """Every club's lines for one week as one read gave them, repaired."""

    attempt_id: int
    at: datetime
    players: Mapping[int, PlayerDetails]
    clubs: Mapping[int, Team]
    leftovers: Mapping[int, Line]
    """The lines dropped as ones ESPN had not cleared, by player."""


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
    leftovers: dict[int, Line] = {}
    for lines in clubs.values():
        ruled_out = [
            player_id
            for player_id in lines
            if espn_participation(espn_status(players[player_id].injury_status))
            is Participation.EXCLUDED
        ]
        leads = starting_passers(lines)
        # ESPN can name one starter and leave the other's line, neither ruled out.
        two = len(leads) > 1 and not set(leads) & set(ruled_out)
        if (extra := leftover(lines, leads if two else ruled_out)) is not None:
            leftovers[extra] = lines.pop(extra)
    # Placed by each club's touchdowns, so once those are put right.
    place(recover_kickers(clubs, clubless))
    return _Read(
        read.attempt_id,
        datetime.fromtimestamp(read.finished_at, UTC),
        players,
        clubs,
        leftovers,
    )


def _reader(
    history: SqliteHistory, games: Collection[NflGame], *, season: int, week: int
) -> Callable[[float], _Read | None]:
    """Gives the latest read by a time, or nothing where there is none."""
    playing = frozenset(
        club for game in games for club in (game.home_team_id, game.away_team_id)
    )
    kept: dict[int, _Read] = {}

    def read_by(by: float) -> _Read | None:
        last = history.latest_attempt(by=by)
        read = last and history.last_kept(
            source=TEMPLATE, season=season, at=last.attempt_id
        )
        if read is None:
            return None
        if read.attempt_id not in kept:
            kept[read.attempt_id] = _read(
                history, read, season=season, week=week, playing=playing
            )
        return kept[read.attempt_id]

    return read_by


def _side(read: _Read, club: int, players: Iterable[int]) -> Team:
    lines = read.clubs[club]
    return {player_id: lines.get(player_id, Counter()) for player_id in players}


def _led(side: Team, sits: Mapping[int, float], leftovers: Team) -> Team:
    """A club's lines, with the other of two starting passers back in them where the
    one they were left with is out, as when he turns up on the inactive list before
    ESPN changes anything."""
    starter = starting_passer(side)
    if starter is None or sits[starter] < 1:
        return side
    for other in starting_passers(leftovers):
        if other in side and sits[other] < 1:
            return {**side, starter: Counter(), other: leftovers[other]}
    return side


def _work(line: Line) -> float:
    return sum(line.get(stat, 0.0) for stat in _WORK)


def _restored(now: Team, before: Mapping[int, Team]) -> tuple[Branch[Team], ...]:
    """A club's lines for each set of its withdrawn players who may play together,
    the largest first, given its lines from before each was withdrawn.

    Lines from before a withdrawal undo whatever ESPN has changed since as well, a
    teammate ruled out among it. So each set takes the lines, today's among them,
    that leave the least work in the wrong place."""

    def misplaced(lines: Team, playing: frozenset[int]) -> float:
        given = sum(_work(lines[player]) for player in playing)
        due = sum(_work(before[player][player]) for player in playing)
        # Work that changed hands counts once where it left and once where it went.
        moved = sum(abs(_work(lines[p]) - _work(line)) for p, line in now.items()) / 2
        theirs = given - sum(_work(now[player]) for player in playing)
        return max(0.0, due - given) + max(0.0, moved - theirs)

    found: list[Branch[Team]] = []
    for size in range(1, len(before) + 1):
        for some in combinations(before, size):
            playing = frozenset(some)
            lines = min(
                (*(before[player] for player in some), now),
                key=lambda lines: misplaced(lines, playing),
            )
            smaller = (one.value for one in found if one.playing <= playing)
            # Where a smaller set already gives these lines, this one adds nothing.
            if lines != next(smaller, now):
                found.insert(0, Branch(playing, frozenset(), lines))
    return tuple(found)


def _hurt(player: Player) -> bool:
    return player.injury_status not in (None, "ACTIVE")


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
    # Import here because live_starts imports GameInput.
    from .live_starts import prior_rushing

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
    read_by = _reader(history, games, season=season, week=week)
    reads = {
        game.game_id: read
        for game in games
        if (read := read_by(min(now, game.kickoff or now).timestamp())) is not None
    }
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

    questionable = questionable_players(
        everyone, schedule, season=season, week=week, now=now, at=at, history=history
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

    earlier = {
        other.game_id for (_, period), other in schedule.games.items() if period < week
    }
    distances, keepers = prior_rushing(history, season, at, earlier)

    def lines_before(at: float, player: int, club: int, now: Team) -> Team | None:
        """A club's lines just before ESPN withdrew one of its players'. ESPN can
        give his work to a teammate some minutes earlier, and for that long counts it
        twice, so lines that do not add up give way to the last that did."""
        changes = history.weekly_changes(season=season, player_ids=now, weeks=[week])
        times = {one.seen_at for one in changes if at - _HANDOVER < one.seen_at < at}
        first = None
        for moment in (at, *sorted(times, reverse=True)):
            if (read := read_by(nextafter(moment, 0))) is None:
                break
            lines = _side(read, club, now)
            if player not in read.leftovers and not uneven(lines):
                return lines
            first = first or lines
        # A club can be uneven for reasons of its own.
        return first if uneven(now) else None

    in_doubt = {p for p, one in health.items() if one.sits is not None}

    @cache
    def offenses(game: NflGame) -> dict[int, dict[int, Listed]]:
        """Every club's offense for a game's week, as projected when it kicked off."""
        assert game.kickoff is not None
        period = game.scoring_period
        slate = {one for (_, when), one in schedule.games.items() if when == period}
        then = _reader(history, slate, season=season, week=period)(
            game.kickoff.timestamp()
        )
        if then is None:
            return {}
        positions = {p: one.position_id or 0 for p, one in then.players.items()}
        return {club: offense(side, positions) for club, side in then.clubs.items()}

    def backup_of(
        starter: Player,
        side: Team,
        chances: Mapping[int, float],
        leftovers: Collection[int],
    ) -> Player | None:
        others = [
            player
            for player in side
            if player != starter.player_id
            and known[player].default_position_id == QB
            and chances[player] < 1
        ]
        # One ESPN had starting until it named `starter` again comes before the rest.
        found = likely_backup(
            [player for player in others if player in leftovers] or others,
            side,
            hurt=[player for player in others if _hurt(known[player])],
            owned=history.ownership_at(season=season, player_ids=others, at=at),
        )
        return None if found is None else known[found]

    def backed_up(
        starter: Player,
        backup: int,
        side: Team,
        branches: tuple[Branch[Team], ...],
        known_line: Line | None,
    ) -> tuple[Branch[Team], ...]:
        """A club's branches, with another for where `starter` sits and `backup` has
        the passes, made from each he leads and from today's lines. It goes ahead of
        the one it is made from, which fits those runs too. `known_line` is ESPN's own
        for the backup as this week's starter, where it gave one."""
        last = last_game_before(starter, schedule, week=week)
        if not known_line and (last is None or last.kickoff is None):
            return branches
        found: list[Branch[Team]] = []
        for one in (*branches, Branch(frozenset(), frozenset(), side)):
            if starting_passer(one.value) == starter.player_id:
                line = known_line or backup_line(
                    starter.player_id,
                    backup,
                    lines=offense(
                        one.value, {p: known[p].default_position_id for p in side}
                    ),
                    last=offenses(last) if last else {},
                    club=starter.pro_team_id,
                )
                if line is not None:
                    his = {starter.player_id: Counter(), backup: line}
                    sits = frozenset({starter.player_id})
                    found.append(Branch(one.playing, sits, {**one.value, **his}))
            found.append(one)
        # The last is today's lines, which stand without a branch.
        return tuple(found[:-1])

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
        clubs = game.home_team_id, game.away_team_id
        chances = {
            player_id: sit_chance(player) for player_id, player in roster.items()
        }
        home, away = (
            _led(
                _side(
                    read,
                    club,
                    [p for p, one in roster.items() if one.pro_team_id == club],
                ),
                chances,
                read.leftovers,
            )
            for club in clubs
        )
        branches = []
        backups = set()
        for club, side in zip(clubs, (home, away), strict=True):
            before = {
                player_id: lines
                for (player_id, _), pulled in withdrawn.items()
                if player_id in side
                and 0 < chances[player_id] < 1
                and (lines := lines_before(pulled.pulled_at, player_id, club, side))
                and lines[player_id]
                and lacking(lines) is None
            }
            found = _restored(side, before)
            starter = starting_passer(side)
            if (
                starter is not None
                and starter in in_doubt
                and 0 < chances[starter] < 1
                and (
                    backup := backup_of(roster[starter], side, chances, read.leftovers)
                )
            ):
                him = backup.player_id
                before_him = len(found)
                line = read.leftovers.get(him)
                found = backed_up(roster[starter], him, side, found, line)
                if len(found) > before_him and not _hurt(backup):
                    backups.add(him)
            branches.append(found)
        given = sits or {}
        healthy = miss_chance(Health(Position.QB), 0)
        chances |= {player: healthy for player in backups - given.keys()}
        prior = {
            pid: distances[club, pid]
            for club, side, others in zip(clubs, (home, away), branches, strict=True)
            for lines in (side, *(one.value for one in others))
            for pid, line in lines.items()
            if (club, pid) in distances
            and roster[pid].default_position_id in (QB, TE)
            and line.get(CARRIES, 0) > 0
            and not line.get(ATTEMPTS, 0)
        }
        short = [
            f"{schedule.teams[club].abbrev}: {reason}"
            for club, side in ((game.home_team_id, home), (game.away_team_id, away))
            if (reason := lacking(side)) is not None
        ]
        inputs.append(
            GameInput(
                game=game,
                read_at=read.at,
                sides=(home, away),
                positions={
                    player_id: player.default_position_id
                    for player_id, player in roster.items()
                },
                sits=chances,
                set_aside=frozenset(player_id for player_id, _ in withdrawn)
                | {
                    p for p in read.leftovers if p in roster and not {**home, **away}[p]
                },
                incomplete="; ".join(short) or None,
                uneven=uneven(home) or uneven(away),
                branches=(branches[0], branches[1]),
                backups=frozenset(backups),
                prior_carries=prior,
                short_runs=(
                    keepers.get(game.home_team_id, ()),
                    keepers.get(game.away_team_id, ()),
                ),
                questionable=questionable & roster.keys(),
            )
        )
    return tuple(inputs)
