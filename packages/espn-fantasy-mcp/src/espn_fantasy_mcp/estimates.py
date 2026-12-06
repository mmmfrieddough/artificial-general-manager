"""What ESPN can be expected to project before it does, in this league's
scoring: how far a player's later projections move once it takes in a game it
has not yet, and what it gives a starter's replacement once it rules him out."""

from collections.abc import Callable, Mapping, Sequence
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
)
from fantasy_engine import Position
from fantasy_engine.backup_estimate import (
    FORMULAS,
    THIN_SHARE,
    BackupEstimate,
    already_promoted,
    modelled,
    promoted,
)
from fantasy_engine.projection_update import Stat, expected_moves
from fantasy_engine.promoted_line import (
    ATTEMPTS,
    STAND_INS,
    ClubWeek,
    Listed,
    Played,
    promoted_line,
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


@dataclass(frozen=True, slots=True)
class OutEstimate:
    week: int
    starter: NamedPlayer
    replacement: NamedPlayer
    named_by: Literal["projection", "last game"]
    estimate: float
    low: float
    high: float
    basis: Literal["model", "formula", "already promoted"]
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
    if POSITIONS.get(starter.default_position_id) not in FORMULAS:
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


def _backup(
    position: Position, mates: Sequence[Player], *, season: int, week: int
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
    if position is not Position.QB:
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


def _opportunities(position: Position, line: StatLine | None) -> float | None:
    """Carries and targets for a running back, targets for anyone else."""
    if line is None or line.carries is None or line.targets is None:
        return None
    return line.targets + (line.carries if position is Position.RB else 0.0)


def _worked(
    position: Position,
    players: Sequence[Player],
    seen: Mapping[int, Player],
    *,
    season: int,
    game: NflGame,
) -> dict[int, float]:
    """The opportunities each of `players` had in `game`, for those `seen`
    carries a result from that game for."""
    worked: dict[int, float] = {}
    for player in players:
        read = seen.get(player.player_id)
        line = (
            None
            if read is None
            else read.weekly_result(season=season, scoring_period=game.scoring_period)
        )
        if line is not None and line.game_id == game.game_id:
            count = _opportunities(position, line)
            if count is not None:
                worked[player.player_id] = count
    return worked


def _planned(
    position: Position,
    players: Sequence[Player],
    seen: Mapping[int, Player],
    *,
    season: int,
    week: int,
) -> dict[int, float]:
    """The opportunities ESPN projected each of `players` it projected for
    `week`."""
    planned: dict[int, float] = {}
    for player in players:
        read = seen.get(player.player_id)
        if _projected(read, season=season, week=week) is None or read is None:
            continue
        count = _opportunities(
            position, read.pregame_projection(season=season, scoring_period=week)
        )
        if count is not None:
            planned[player.player_id] = count
    return planned


def _part(player_id: int, counts: Mapping[int, float]) -> float | None:
    total = sum(counts.values())
    return counts.get(player_id, 0.0) / total if total > 0 else None


def _listed(players: Sequence[Player], *, season: int, week: int) -> dict[int, Listed]:
    """The lines ESPN projects `players` for in `week`, among those it projects
    at all."""
    listed: dict[int, Listed] = {}
    for player in players:
        position = POSITIONS.get(player.default_position_id)
        line = player.pregame_projection(season=season, scoring_period=week)
        if (
            position is not None
            and line is not None
            and line.components
            and (line.points or 0) > 0
        ):
            listed[player.player_id] = Listed(position=position, stats=line.components)
    return listed


def _allowed(defence: Player | None, *, season: int, week: int) -> float | None:
    """What ESPN projects `defence` to allow in `week`."""
    line = (
        None
        if defence is None
        else defence.pregame_projection(season=season, scoring_period=week)
    )
    return None if line is None else line.components.get(POINTS_ALLOWED)


def _modelled(
    position: Position,
    starter: Player,
    replacement: Player,
    *,
    club: Sequence[Player],
    defences: Mapping[int, Player],
    seen: Mapping[int, Player],
    game: NflGame,
    season: int,
    week: int,
    nfl: NflSeasonSchedule,
    rules: Mapping[int, Rule],
) -> BackupEstimate | None:
    """The replacement's figure from his line rebuilt on ESPN's arithmetic, or
    nothing where his position has none, the club's last game has no passer
    line, or the league scores a stat on his line the rebuilt one leaves
    out."""
    coming_game = nfl.team_week(starter.pro_team_id, week).game
    if position not in STAND_INS or coming_game is None:
        return None
    then = game.scoring_period
    team = starter.pro_team_id

    def defence(game: NflGame) -> Player | None:
        return defences.get(game.opponent_of(team))

    then_defence = defence(game)
    last = ClubWeek(
        listed=_listed(
            [seen[player.player_id] for player in club if player.player_id in seen],
            season=season,
            week=then,
        ),
        points_allowed=_allowed(
            None if then_defence is None else seen.get(then_defence.player_id),
            season=season,
            week=then,
        ),
    )
    coming = ClubWeek(
        listed=_listed(club, season=season, week=week),
        points_allowed=_allowed(defence(coming_game), season=season, week=week),
    )
    if not any(line.stats.get(ATTEMPTS, 0.0) > 0 for line in last.listed.values()):
        return None
    played: dict[int, Played] = {}
    for player in club:
        read = seen.get(player.player_id)
        result = (
            None
            if read is None
            else read.weekly_result(season=season, scoring_period=then)
        )
        if result is not None and result.game_id == game.game_id and result.components:
            played[player.player_id] = Played(
                targets=result.components.get(ESPN_STATS[Stat.TARGETS], 0.0),
                carries=result.components.get(ESPN_STATS[Stat.CARRIES], 0.0),
                attempts=result.components.get(ATTEMPTS, 0.0),
            )
    line = promoted_line(
        position,
        starter=starter.player_id,
        named=replacement.player_id,
        last=last,
        game=played,
        coming=coming,
    )
    ids = (
        replacement.default_position_id,
        LINEUP_SLOTS[replacement.default_position_id],
    )
    shown = replacement.pregame_projection(season=season, scoring_period=week)
    if shown is None and (then_read := seen.get(replacement.player_id)) is not None:
        shown = then_read.pregame_projection(season=season, scoring_period=then)
    left_out = (
        {}
        if shown is None
        else {
            stat: value for stat, value in shown.components.items() if stat not in line
        }
    )

    if any(
        score({stat: value}, rules, position_ids=ids)
        for stat, value in left_out.items()
    ):
        return None
    return modelled(position, score(line, rules, position_ids=ids))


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
) -> tuple[OutEstimate, ...] | str:
    """What ESPN can be expected to project the club-mate who replaces
    `starter` in `week` if it rules him out, for a starter `withheld` lets
    through, or why there is none: the club-mate it projects next, then, where
    a running back's thin share doubts him, the club-mate who did more of the
    work in their last game. `club` is every quarterback, running back,
    receiver and tight end ESPN lists at his club in `week`, `defences` each
    NFL team's defence, and `past` holds the weeks of the clubs' last games,
    read for the club and its opponents' defences, by week and player."""
    position = POSITIONS[starter.default_position_id]
    backup = _backup(position, mates, season=season, week=week)
    if backup is None:
        return (
            f"ESPN projects no other {POSITION_NAMES[starter.default_position_id]}"
            f" on his club in week {week}"
        )
    game = last_game(starter.pro_team_id, week=week, nfl=nfl)
    if game is None:
        return f"his club has no game before week {week} to estimate from"
    then = game.scoring_period
    seen = past.get(then, {})
    group = [starter, *mates]
    worked = _worked(position, group, seen, season=season, game=game)
    starter_then = _projected(seen.get(starter.player_id), season=season, week=then)
    backup_then = _projected(seen.get(backup.player_id), season=season, week=then)

    def estimate(
        replacement: Player,
        found: BackupEstimate,
        basis: Literal["model", "formula", "already promoted"],
        doubt: str | None = None,
    ) -> OutEstimate:
        # ESPN raises the player it promotes, so his figure for the branch in
        # which the starter plays is a floor.
        now = _projected(replacement, season=season, week=week)
        if now is not None and now > found.estimate:
            found = BackupEstimate(estimate=now, low=now, high=max(found.high, now))
        return OutEstimate(
            week=week,
            starter=named(starter),
            replacement=named(replacement),
            named_by="projection" if replacement is backup else "last game",
            estimate=found.estimate,
            low=found.low,
            high=found.high,
            basis=basis,
            doubt=doubt,
        )

    if starter_then is None:
        if backup_then is None:
            return (
                f"ESPN projected neither him nor {backup.name} for their club's "
                f"game in week {then}"
            )
        worked_share = _part(backup.player_id, worked)
        planned_share = _part(
            backup.player_id,
            _planned(position, group, seen, season=season, week=then),
        )
        result = (
            None
            if (read := seen.get(backup.player_id)) is None
            else read.weekly_result(season=season, scoring_period=then)
        )
        return (
            estimate(
                backup,
                already_promoted(
                    position,
                    backup=backup_then,
                    share_gap=None
                    if worked_share is None or planned_share is None
                    else worked_share - planned_share,
                    points_gap=None
                    if result is None
                    or result.game_id != game.game_id
                    or result.points is None
                    else result.points - backup_then,
                ),
                "already promoted",
            ),
        )

    def first(
        replacement: Player,
    ) -> tuple[BackupEstimate, Literal["model", "formula"]]:
        rebuilt = _modelled(
            position,
            starter,
            replacement,
            club=club,
            defences=defences,
            seen=seen,
            game=game,
            season=season,
            week=week,
            nfl=nfl,
            rules=rules,
        )
        if rebuilt is not None:
            return rebuilt, "model"
        then_figure = _projected(
            seen.get(replacement.player_id), season=season, week=then
        )
        return promoted(
            position, starter=starter_then, backup=then_figure or 0.0
        ), "formula"

    found, basis = first(backup)
    share = _part(backup.player_id, worked) if position is Position.RB else None
    if share is None or share > THIN_SHARE:
        return (estimate(backup, found, basis),)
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
        return (estimate(backup, found, basis, doubt),)
    return (estimate(backup, found, basis, doubt), estimate(busiest, *first(busiest)))
