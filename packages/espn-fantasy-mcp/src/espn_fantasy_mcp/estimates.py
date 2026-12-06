"""What ESPN can be expected to project before it does, in this league's
scoring: how far a player's later projections move once it takes in a game it
has not yet, and what it gives a starter's replacement once it rules him out."""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from espn_fantasy import (
    POSITION_NAMES,
    NflGame,
    NflSeasonSchedule,
    Player,
    ScoringRule,
    StatLine,
    stat_name,
)
from fantasy_engine import Position
from fantasy_engine.backup_estimate import (
    THIN_SHARE,
    BackupEstimate,
    first_week,
    later_week,
)
from fantasy_engine.projection_update import Stat, expected_moves
from fantasy_engine.promoted_line import (
    ATTEMPTS,
    ClubWeek,
    Listed,
    Played,
    later_line,
    promoted_line,
)
from fantasy_engine.promoted_passer import (
    History,
    later_figure,
    league,
    promoted_passer,
)
from fantasy_engine.scoring import ScoringRule as Rule
from fantasy_engine.scoring import score
from fantasy_mcp import NamedPlayer

ESPN_STATS: Mapping[Stat, int] = {
    Stat.PASS_ATTEMPTS: 0,
    Stat.COMPLETIONS: 1,
    Stat.PASSING_YARDS: 3,
    Stat.PASSING_TOUCHDOWNS: 4,
    Stat.INTERCEPTIONS: 20,
    Stat.CARRIES: 23,
    Stat.RUSHING_YARDS: 24,
    Stat.RUSHING_TOUCHDOWNS: 25,
    Stat.TARGETS: 58,
    Stat.RECEPTIONS: 53,
    Stat.RECEIVING_YARDS: 42,
    Stat.RECEIVING_TOUCHDOWNS: 43,
}

POSITIONS: Mapping[int, Position] = {
    1: Position.QB,
    2: Position.RB,
    3: Position.WR,
    4: Position.TE,
    5: Position.K,
    16: Position.DST,
}

POINTS_ALLOWED = 120
"""The stat a defence's projection carries the points it is expected to allow
in."""

LINEUP_SLOTS: Mapping[int, int] = {1: 0, 2: 2, 3: 4, 4: 6, 5: 17, 16: 16}
"""Each position's own lineup slot. ESPN keys a scoring override for a defence
by 16, which is the same in both spaces, and no league seen has keyed one for
another position, so either id may be the one it uses."""


def scoring(rules: Sequence[ScoringRule]) -> dict[int, Rule]:
    """A league's points-per-unit rules, leaving out any settled by ranking."""
    return {
        rule.stat_id: Rule(points=rule.points, overrides=rule.points_overrides)
        for rule in rules
        if not rule.is_reverse
    }


def weekly_move(
    *,
    position_id: int,
    projected: StatLine | None,
    result: StatLine | None,
    rules: Mapping[int, Rule],
) -> float | None:
    """The points each later week's projection can be expected to move by, from
    the played week's projection and result. Nothing where either is missing
    or the position does not move with its own stats."""
    position = POSITIONS.get(position_id)
    if position is None or projected is None or result is None:
        return None
    if not projected.components or not result.components:
        return None

    def named(line: StatLine) -> dict[Stat, float]:
        return {
            stat: line.components.get(espn_id, 0.0)
            for stat, espn_id in ESPN_STATS.items()
        }

    moves = expected_moves(position, named(projected), named(result))
    if moves is None:
        return None
    return score(
        {ESPN_STATS[stat]: move for stat, move in moves.items()},
        rules,
        position_ids=(position_id, LINEUP_SLOTS[position_id]),
    )


Basis = Literal["rebuilt", "already promoted"]
"""`rebuilt`: his line rebuilt on ESPN's arithmetic before it promotes him.
`already promoted`: ESPN promoted him for the club's last game, and the
estimate carries that promotion into the coming week."""


@dataclass(frozen=True, slots=True)
class OutEstimate:
    week: int
    starter: NamedPlayer
    replacement: NamedPlayer
    named_by: Literal["projection", "last game"]
    estimate: float
    low: float
    high: float
    basis: Basis
    doubt: str | None


def _figure(player: Player | None, *, season: int, week: int) -> float | None:
    line = (
        None
        if player is None
        else player.pregame_projection(season=season, scoring_period=week)
    )
    return None if line is None else line.points


def _projected(player: Player | None, *, season: int, week: int) -> float | None:
    """His figure for the week where it is above zero, which is what ESPN
    projecting him means: it prices an absence as nothing or as zero."""
    figure = _figure(player, season=season, week=week)
    return figure if figure is not None and figure > 0 else None


def last_game(team_id: int, *, week: int, nfl: NflSeasonSchedule) -> NflGame | None:
    """The club's most recent game before `week`, and nothing before its first."""
    for earlier in range(week - 1, 0, -1):
        game = nfl.team_week(team_id, earlier).game
        if game is not None:
            return game
    return None


ESTIMATED = frozenset((Position.QB, Position.RB, Position.WR, Position.TE))


def withheld(
    starter: Player,
    mates: Sequence[Player],
    *,
    season: int,
    week: int,
    nfl: NflSeasonSchedule,
    now: datetime,
) -> str | None:
    """Why `starter` gets no backup estimate for `week`, as far as that week
    shows, or nothing where he may get one. `mates` are the other players ESPN
    lists at his club and position."""
    if POSITIONS.get(starter.default_position_id) not in ESTIMATED:
        return "kickers and defences get no backup estimate"
    game = nfl.team_week(starter.pro_team_id, week).game
    if game is None:
        return f"he has no game in week {week}"
    if game.kickoff is not None and game.kickoff <= now:
        return f"his game in week {week} has already kicked off"
    figure = _projected(starter, season=season, week=week)
    if figure is None:
        return (
            f"ESPN does not project him for week {week}, so its figures for his "
            "club-mates already allow for his absence"
        )

    def projected(mate: Player) -> float:
        return _projected(mate, season=season, week=week) or 0.0

    top = max(mates, key=projected, default=None)
    if top is not None and projected(top) > figure:
        return (
            f"he is not his club's top-projected "
            f"{POSITION_NAMES[starter.default_position_id]} in week {week}: "
            f"{top.name} is"
        )
    return None


def replacement(
    starter: Player, mates: Sequence[Player], *, season: int, week: int
) -> Player | None:
    """The club-mate ESPN projects highest for `week`. ESPN carries no figure
    for most backup quarterbacks, so among those an undesignated one, then the
    market's ownership, decides."""
    projected = [
        (figure, mate)
        for mate in mates
        if (figure := _projected(mate, season=season, week=week)) is not None
    ]
    if projected:
        return max(projected, key=lambda pair: pair[0])[1]
    if POSITIONS.get(starter.default_position_id) is not Position.QB:
        return None
    return max(
        mates,
        key=lambda mate: (
            mate.injury_status in (None, "ACTIVE"),
            mate.percent_owned or 0.0,
        ),
        default=None,
    )


RULED_OUT = frozenset(("OUT", "INJURY_RESERVE", "SUSPENSION"))

OFFENCE = (1, 2, 3, 4)
"""The positions a club's week is rebuilt from: quarterbacks, running backs,
receivers and tight ends."""


def was_projected(
    player_id: int,
    past: Mapping[int, Mapping[int, Player]],
    *,
    season: int,
    week: int,
) -> bool:
    """Whether ESPN projected the player for `week`, as `past` read it."""
    return (
        _projected(past.get(week, {}).get(player_id), season=season, week=week)
        is not None
    )


def played_for(player: Player, *, season: int, week: int) -> int:
    """The club `player` was on in `week`: his result's, which ESPN keeps even
    for a week he sat, and his club today where it has none."""
    result = player.weekly_result(season=season, scoring_period=week)
    if result is not None and result.pro_team_id:
        return result.pro_team_id
    return player.pro_team_id


def clubs_in(
    players: Iterable[Player], *, season: int, week: int
) -> dict[int, list[Player]]:
    """Every club's quarterbacks, running backs, receivers and tight ends in
    `week`, among `players` as read for that week."""
    clubs: dict[int, list[Player]] = defaultdict(list)
    for player in players:
        if player.default_position_id in OFFENCE:
            clubs[played_for(player, season=season, week=week)].append(player)
    return dict(clubs)


def _opportunities(position: Position, line: StatLine | None) -> float | None:
    """Carries and targets for a running back, targets for anyone else."""
    if line is None or line.carries is None or line.targets is None:
        return None
    return line.targets + (line.carries if position is Position.RB else 0.0)


def _game_result(player: Player, *, season: int, game: NflGame) -> StatLine | None:
    """His result from `game`, where he played in it."""
    line = player.weekly_result(season=season, scoring_period=game.scoring_period)
    return line if line is not None and line.game_id == game.game_id else None


def _worked(
    position: Position, players: Sequence[Player], *, season: int, game: NflGame
) -> dict[int, float]:
    """The opportunities each of `players` had in `game`."""
    worked: dict[int, float] = {}
    for player in players:
        count = _opportunities(position, _game_result(player, season=season, game=game))
        if count is not None:
            worked[player.player_id] = count
    return worked


def _part(player_id: int, counts: Mapping[int, float]) -> float | None:
    total = sum(counts.values())
    return counts.get(player_id, 0.0) / total if total > 0 else None


def club_lines(
    players: Iterable[Player], *, season: int, week: int
) -> dict[int, Listed]:
    """The lines ESPN projects `players` for in `week`, among those it projects
    at all."""
    listed: dict[int, Listed] = {}
    for player in players:
        position = POSITIONS.get(player.default_position_id)
        line = player.pregame_projection(season=season, scoring_period=week)
        if (
            position is not None
            and line is not None
            and _projected(player, season=season, week=week)
        ):
            listed[player.player_id] = Listed(position=position, stats=line.components)
    return listed


def _box_score(
    players: Iterable[Player], *, season: int, game: NflGame
) -> dict[int, Played]:
    """What each of `players` who played in `game` did in it."""
    played: dict[int, Played] = {}
    for player in players:
        result = _game_result(player, season=season, game=game)
        if result is not None and result.components:
            played[player.player_id] = Played(
                targets=result.targets or 0.0,
                carries=result.carries or 0.0,
                attempts=result.components.get(ATTEMPTS, 0.0),
            )
    return played


def _allowed(defence: Player | None, *, season: int, week: int) -> float | None:
    """What ESPN projects `defence` to allow in `week`."""
    line = (
        None
        if defence is None
        else defence.pregame_projection(season=season, scoring_period=week)
    )
    return None if line is None else line.components.get(POINTS_ALLOWED)


def backup_estimate(
    starter: Player,
    mates: Sequence[Player],
    *,
    club: Sequence[Player],
    defences: Mapping[int, Player],
    season: int,
    week: int,
    nfl: NflSeasonSchedule,
    past: Mapping[int, Mapping[int, Player]],
    rules: Mapping[int, Rule],
    named: Callable[[Player], NamedPlayer],
    histories: Mapping[int, History] | None = None,
) -> tuple[OutEstimate, ...] | str:
    """What ESPN can be expected to project the club-mate who replaces
    `starter` in `week` if it rules him out, for a starter `withheld` lets
    through, or why there is none: the club-mate it projects next, then, where
    a running back's thin share doubts him, the club-mate who did more of the
    work in their last game. `club` is every quarterback, running back,
    receiver and tight end ESPN lists at his club in `week`, `defences` each
    NFL team's defence, `past` holds the weeks of the clubs' last games, read
    whole, by week and player, and `histories` a replacement quarterback's own
    history where he has one."""
    position = POSITIONS[starter.default_position_id]
    backup = replacement(starter, mates, season=season, week=week)
    if backup is None:
        return (
            f"ESPN projects no other {POSITION_NAMES[starter.default_position_id]}"
            f" on his club in week {week}"
        )
    game = last_game(starter.pro_team_id, week=week, nfl=nfl)
    coming_game = nfl.team_week(starter.pro_team_id, week).game
    if game is None or coming_game is None:
        return f"his club has no game before week {week} to estimate from"
    then = game.scoring_period
    seen = past.get(then, {})
    clubs = clubs_in(seen.values(), season=season, week=then)
    then_club = clubs.get(starter.pro_team_id, [])
    then_defence = defences.get(game.opponent_of(starter.pro_team_id))
    last = ClubWeek(
        listed=club_lines(then_club, season=season, week=then),
        points_allowed=_allowed(
            None if then_defence is None else seen.get(then_defence.player_id),
            season=season,
            week=then,
        ),
    )
    coming = ClubWeek(
        listed=club_lines(club, season=season, week=week),
        points_allowed=_allowed(
            defences.get(coming_game.opponent_of(starter.pro_team_id)),
            season=season,
            week=week,
        ),
    )
    played = _box_score(then_club, season=season, game=game)

    def points(player: Player) -> Callable[[Mapping[int, float]], float]:
        ids = (player.default_position_id, LINEUP_SLOTS[player.default_position_id])
        return lambda stats: score(stats, rules, position_ids=ids)

    def scored(player: Player, line: Mapping[int, float]) -> float | str:
        """The rebuilt line in this league's scoring, or why it cannot stand
        for him: the league scores a stat his line shows that it leaves out."""
        shown = player.pregame_projection(season=season, scoring_period=week)
        if shown is None and (then_read := seen.get(player.player_id)) is not None:
            shown = then_read.pregame_projection(season=season, scoring_period=then)
        missing = sorted(
            stat
            for stat, value in ({} if shown is None else shown.components).items()
            if stat not in line and points(player)({stat: value})
        )
        if missing:
            names = ", ".join(stat_name(stat) for stat in missing)
            return (
                f"this league scores {names}, which ESPN shows on {player.name}'s "
                "line and his rebuilt line cannot carry"
            )
        return points(player)(line)

    def estimate(
        player: Player, found: BackupEstimate, basis: Basis, doubt: str | None = None
    ) -> OutEstimate:
        # ESPN raises the player it promotes, so his figure for the branch in
        # which the starter plays is a floor.
        now = _projected(player, season=season, week=week)
        if now is not None and now > found.estimate:
            found = BackupEstimate(estimate=now, low=now, high=max(found.high, now))
        return OutEstimate(
            week=week,
            starter=named(starter),
            replacement=named(player),
            named_by="projection" if player is backup else "last game",
            estimate=found.estimate,
            low=found.low,
            high=found.high,
            basis=basis,
            doubt=doubt,
        )

    if _projected(seen.get(starter.player_id), season=season, week=then) is None:
        then_backup = seen.get(backup.player_id)
        if _projected(then_backup, season=season, week=then) is None:
            return (
                f"ESPN projected neither him nor {backup.name} for their club's "
                f"game in week {then}"
            )
        if position is Position.QB:
            assert then_backup is not None
            projected = then_backup.pregame_projection(
                season=season, scoring_period=then
            )
            result = _game_result(then_backup, season=season, game=game)
            figure: float | str = later_figure(
                projected={} if projected is None else projected.components,
                result={} if result is None else result.components,
                points=points(backup),
            )
        else:
            line = later_line(
                position, named=backup.player_id, last=last, game=played, coming=coming
            )
            if line is not None:
                figure = scored(backup, line)
            elif not any(
                listed.stats.get(ATTEMPTS, 0.0) > 0 for listed in coming.listed.values()
            ):
                figure = f"his club's lines for week {week} show no passer line"
            else:
                figure = (
                    f"ESPN gave {backup.name} no share of his club's targets or "
                    f"carries for its week {then} game"
                )
        if isinstance(figure, str):
            return figure
        return (estimate(backup, later_week(position, figure), "already promoted"),)

    def first(player: Player) -> BackupEstimate | str:
        if position is Position.QB:
            week_league = league(
                club_lines(players, season=season, week=then)
                for players in clubs.values()
            )
            line = (
                None
                if week_league is None
                else promoted_passer(
                    starter=starter.player_id,
                    named=player.player_id,
                    last=last,
                    coming=coming,
                    league=week_league,
                    history=(histories or {}).get(player.player_id),
                )
            )
            why = (
                f"ESPN's lines show no passer line for {starter.name} for his club's "
                f"week {then} game or this week"
            )
        else:
            line = promoted_line(
                position,
                starter=starter.player_id,
                named=player.player_id,
                last=last,
                game=played,
                coming=coming,
            )
            why = (
                f"his club's lines for its week {then} game show no passer line, "
                "without which its touchdowns cannot be split"
            )
        figure = why if line is None else scored(player, line)
        return figure if isinstance(figure, str) else first_week(position, figure)

    found = first(backup)
    if isinstance(found, str):
        return found
    group = [
        player
        for player in then_club
        if player.default_position_id == starter.default_position_id
    ]
    worked = _worked(position, group, season=season, game=game)
    share = _part(backup.player_id, worked) if position is Position.RB else None
    if share is None or share > THIN_SHARE:
        return (estimate(backup, found, "rebuilt"),)
    doubt = (
        f"{backup.name} had {share:.0%} of the club's running back carries and "
        f"targets in week {then}; at {THIN_SHARE:.0%} or less, ESPN promoted "
        "someone else 40% to 50% of the time"
    )
    busiest = max(
        (
            mate
            for mate in mates
            if mate is not backup and mate.injury_status not in RULED_OUT
        ),
        key=lambda mate: worked.get(mate.player_id, 0.0),
        default=None,
    )
    if busiest is None or worked.get(busiest.player_id, 0.0) <= worked.get(
        backup.player_id, 0.0
    ):
        return (estimate(backup, found, "rebuilt", doubt),)
    second = first(busiest)
    if isinstance(second, str):
        return (estimate(backup, found, "rebuilt", doubt),)
    return (
        estimate(backup, found, "rebuilt", doubt),
        estimate(busiest, second, "rebuilt"),
    )
