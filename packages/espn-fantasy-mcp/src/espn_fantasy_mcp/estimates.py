"""What ESPN can be expected to give a starter's replacement once it rules him
out, before it does, in this league's scoring."""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from espn_fantasy import (
    POSITION_NAMES,
    NflGame,
    NflSeasonSchedule,
    Player,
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
from fantasy_engine.promoted_line import (
    ATTEMPTS,
    CARRIES,
    TARGETS,
    ClubWeek,
    Listed,
    Played,
    Unbuilt,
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
from fantasy_mcp import NamedPlayer
from fantasy_state import league_points

from .player_stats import figures

POSITIONS: Mapping[int, Position] = {
    1: Position.QB,
    2: Position.RB,
    3: Position.WR,
    4: Position.TE,
    5: Position.K,
    16: Position.DST,
}

OFFENCE = (1, 2, 3, 4)
"""The positions a backup estimate is made for and a club's week is rebuilt
from: quarterbacks, running backs, receivers and tight ends."""

POINTS_ALLOWED = 120
"""The stat a defence's projection carries the points it is expected to allow
in."""

Basis = Literal["rebuilt", "already promoted"]
"""`rebuilt`: his line rebuilt on ESPN's arithmetic before it promotes him.
`already promoted`: ESPN promoted him for the reference game, and the
estimate carries that promotion into the requested week."""


@dataclass(frozen=True, slots=True)
class Absence:
    week: int
    projected_points: float
    projected: Mapping[str, float]
    actual: Mapping[str, float]


@dataclass(frozen=True, slots=True)
class PromotionLine:
    points: float
    stats: Mapping[str, float]
    ordinary_stats: Mapping[str, float] | None
    target_share: float | None
    carry_share: float | None
    ordinary_target_share: float | None
    ordinary_carry_share: float | None


@dataclass(frozen=True, slots=True)
class OutEstimate:
    week: int
    reference_week: int
    starter: NamedPlayer
    replacement: NamedPlayer
    named_by: Literal["projection", "last game", "requested"]
    estimate: float
    low: float
    high: float
    basis: Basis
    doubt: str | None
    ordinary: float | None
    change: float
    line: PromotionLine | None
    prior_absences: tuple[Absence, ...] | None = None


def prior_absences(
    estimate: OutEstimate,
    players: Mapping[int, Player],
    *,
    season: int,
    nfl: NflSeasonSchedule,
    rules: Mapping[int, Rule],
    stats: tuple[int, ...] | None,
) -> tuple[Absence, ...] | None:
    """Compare the replacement's projections and results when the starter sat.
    The multiweek read gives PPR points, so rescore the projections here."""
    starter = players.get(estimate.starter.player_id)
    backup = players.get(estimate.replacement.player_id)
    if starter is None or backup is None:
        return None
    history = []
    for week in range(1, estimate.reference_week + 1):
        missed = starter.weekly_result(season=season, scoring_period=week)
        if missed is None or missed.components or not missed.pro_team_id:
            continue
        game = nfl.team_week(missed.pro_team_id, week).game
        if game is None or missed.game_id != game.game_id:
            continue
        result = _game_result(backup, season=season, game=game)
        if (
            result is None
            or not result.components
            or result.pro_team_id != missed.pro_team_id
        ):
            continue
        if _projected(starter, season=season, week=week) is not None:
            continue
        projected = backup.pregame_projection(season=season, scoring_period=week)
        if projected and projected.components:
            history.append(
                Absence(
                    week=week,
                    projected_points=league_points(
                        projected.components, rules, backup.default_position_id
                    ),
                    projected=figures(projected.components, stats),
                    actual=figures(result.components, stats),
                )
            )
    return tuple(history)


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


def withheld(
    starter: Player,
    mates: Sequence[Player],
    *,
    season: int,
    week: int,
    nfl: NflSeasonSchedule,
) -> str | None:
    """Why `starter` gets no backup estimate for `week`, as far as that week
    shows, or nothing where he may get one. `mates` are the other players ESPN
    lists at his club and position."""
    if starter.default_position_id not in OFFENCE:
        return "kickers and defences get no backup estimate"
    game = nfl.team_week(starter.pro_team_id, week).game
    if game is None:
        return f"he has no game in week {week}"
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


def _game_result(player: Player, *, season: int, game: NflGame) -> StatLine | None:
    """His result from `game`, where he played in it."""
    line = player.weekly_result(season=season, scoring_period=game.scoring_period)
    return line if line is not None and line.game_id == game.game_id else None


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


def box_score(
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
                attempts=result.components.get(ATTEMPTS, 0.0)
                if POSITIONS.get(player.default_position_id) is Position.QB
                else 0.0,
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
    clubs: Mapping[int, Sequence[Player]],
    played: Mapping[int, Played],
    game: NflGame,
    backup: Player,
    requested: bool,
    history: History | None,
    stats: tuple[int, ...] | None | Literal[False],
) -> tuple[OutEstimate, ...] | str:
    """Estimate the replacement's points for a starter who passed `withheld`.
    `club` belongs to the requested week, `clubs` and `played` to the reference
    game. Only an automatic choice can yield a second candidate.
    For `stats`, False omits the line and None selects every category."""
    position = POSITIONS[starter.default_position_id]
    coming_game = nfl.team_week(starter.pro_team_id, week).game
    assert coming_game is not None
    then = game.scoring_period
    seen = past.get(then, {})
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

    def points(player: Player) -> Callable[[Mapping[int, float]], float]:
        return lambda stats: league_points(stats, rules, player.default_position_id)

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
        player: Player,
        found: BackupEstimate,
        basis: Basis,
        line: Mapping[int, float] | None,
    ) -> OutEstimate:
        ordinary = player.pregame_projection(season=season, scoring_period=week)
        now = ordinary.points if ordinary else None
        ordinary_stats = ordinary.components if ordinary else None
        detail = None
        if stats is not False and line is not None:
            # Players left out of coming.listed for scoring zero or fewer
            # points can still account for some of the club's workload.
            published = [
                p.components
                for member in club
                if (p := member.pregame_projection(season=season, scoring_period=week))
                is not None
            ]

            def shares(stat: int) -> tuple[float | None, float | None]:
                total = sum(item.get(stat, 0.0) for item in published)
                if position is Position.QB or total <= 0:
                    return None, None
                return (
                    line.get(stat, 0.0) / total,
                    ordinary_stats.get(stat, 0.0) / total if ordinary_stats else None,
                )

            targets, old_targets = shares(TARGETS)
            carries, old_carries = shares(CARRIES)
            detail = PromotionLine(
                points=found.estimate,
                stats=figures(line, stats),
                ordinary_stats=figures(ordinary_stats, stats)
                if ordinary_stats
                else None,
                target_share=targets,
                carry_share=carries,
                ordinary_target_share=old_targets,
                ordinary_carry_share=old_carries,
            )
        # ESPN raises the player it promotes. Keep the rebuilt line's own
        # score so the gap between it and the floor stays visible.
        if now is not None and now > 0 and now > found.estimate:
            found = BackupEstimate(estimate=now, low=now, high=max(found.high, now))
        return OutEstimate(
            week=week,
            reference_week=then,
            starter=named(starter),
            replacement=named(player),
            named_by="requested"
            if requested
            else "projection"
            if player is backup
            else "last game",
            estimate=found.estimate,
            low=found.low,
            high=found.high,
            basis=basis,
            doubt=None,
            ordinary=now,
            change=found.estimate - (now or 0.0),
            line=detail,
        )

    def unbuilt(reason: Unbuilt, player: Player) -> str:
        return {
            Unbuilt.NO_PASSER_LINE: f"his club's lines for its week {then} game show "
            "no passer line, without which its touchdowns cannot be split",
            Unbuilt.NO_SHARE: f"ESPN gave {player.name} no share of his club's "
            f"targets or carries for its week {then} game",
            Unbuilt.NO_STARTER_LINE: f"ESPN's lines show {starter.name} no passer line "
            f"for his club's week {then} game or week {week}",
        }[reason]

    if not was_projected(starter.player_id, past, season=season, week=then):
        then_backup = seen.get(backup.player_id)
        prior = _projected(then_backup, season=season, week=then)
        if prior is None:
            return (
                f"ESPN projected neither him nor {backup.name} for their club's "
                f"game in week {then}"
            )
        assert then_backup is not None
        if then_backup not in then_club or any(
            p.default_position_id == starter.default_position_id
            and (_projected(p, season=season, week=then) or 0.0) > prior
            for p in then_club
        ):
            return f"ESPN did not give {backup.name} the leading role in week {then} to carry forward"
        if position is Position.QB:
            result = _game_result(then_backup, season=season, game=game)
            line = None
            figure: float | str = later_figure(
                projected=last.listed[backup.player_id].stats,
                result={} if result is None else result.components,
                points=points(backup),
            )
        else:
            carried = later_line(
                named=backup.player_id, last=last, game=played, coming=coming
            )
            if isinstance(carried, Unbuilt):
                return unbuilt(carried, backup)
            line = carried
            figure = scored(backup, line)
        if isinstance(figure, str):
            return figure
        return (
            estimate(backup, later_week(position, figure), "already promoted", line),
        )

    def first(player: Player) -> OutEstimate | str:
        line: dict[int, float] | Unbuilt
        if position is Position.QB:
            week_league = league(
                club_lines(players, season=season, week=then)
                for players in clubs.values()
            )
            if week_league is None:
                return f"no club's lines for week {then} show a lead passer"
            line = promoted_passer(
                starter=starter.player_id,
                named=player.player_id,
                last=last,
                coming=coming,
                league=week_league,
                history=history,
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
        if isinstance(line, Unbuilt):
            return unbuilt(line, player)
        figure = scored(player, line)
        if isinstance(figure, str):
            return figure
        return estimate(player, first_week(position, figure), "rebuilt", line)

    found = first(backup)
    if isinstance(found, str):
        return found
    if requested or position is not Position.RB:
        return (found,)
    worked = {
        p.player_id: work.carries + work.targets
        for p in then_club
        if p.default_position_id == starter.default_position_id
        and (work := played.get(p.player_id)) is not None
    }
    share = _part(backup.player_id, worked)
    if share is None or share > THIN_SHARE:
        return (found,)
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
    primary = replace(found, doubt=doubt)
    if busiest is not None and worked.get(busiest.player_id, 0.0) > worked.get(
        backup.player_id, 0.0
    ):
        second = first(busiest)
        if not isinstance(second, str):
            return (primary, second)
    return (primary,)
