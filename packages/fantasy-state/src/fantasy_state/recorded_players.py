"""Players and rosters rebuilt from what the recorder kept, as they stood at any
attempt, with every figure in the league's own scoring."""

from collections.abc import Iterable, Mapping
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from espn_fantasy import (
    FREE_AGENCY,
    LAST_PROJECTED_WEEK,
    League,
    Player,
    Roster,
    RosterEntry,
    StatHorizon,
    StatKind,
    StatLine,
    StatSurface,
)

from .engine_terms import league_points, scoring
from .history import PlayerDetails, SqliteHistory


def _line(
    kind: StatKind,
    stats: Mapping[int, float],
    *,
    season: int,
    week: int,
    points: float | None,
) -> StatLine:
    return StatLine(
        surface=StatSurface(
            kind=kind, horizon=StatHorizon.WEEK, season=season, scoring_period=week
        ),
        points=points,
        average=None,
        component_count=len(stats),
        game_id=None,
        pro_team_id=None,
        components=stats,
    )


def _player(
    player_id: int, details: PlayerDetails, stats: Iterable[StatLine]
) -> Player | None:
    """A player as he stands in a league nobody holds him in, and nothing where
    ESPN gave no name, position, or club for him."""
    if (
        details.name is None
        or details.position_id is None
        or details.pro_team_id is None
    ):
        return None
    return Player(
        player_id=player_id,
        name=details.name,
        default_position_id=details.position_id,
        eligible_slots=details.eligible_slots,
        pro_team_id=details.pro_team_id,
        injury_status=details.injury_status,
        pool_status="FREEAGENT",
        waiver_clears_at=None,
        on_team_id=FREE_AGENCY,
        lineup_locked=False,
        roster_locked=False,
        trade_locked=False,
        droppable=details.droppable is not False,
        draft_ranks={},
        percent_owned=None,
        stats=tuple(stats),
    )


def nfl_players_at(
    history: SqliteHistory, *, season: int, week: int, at: int
) -> dict[int, Player]:
    """Every player as he stood at attempt `at`, whatever league is bound, with
    his results through `week` and no points for them."""
    details = history.players_at(season=season, at=at)
    results = history.finished_results(
        season=season, player_ids=details, weeks=range(1, week), at=at
    ) | history.results_at(season=season, player_ids=details, weeks=(week,), at=at)
    lines: dict[int, list[StatLine]] = {}
    for (player_id, of_week), stats in results.items():
        lines.setdefault(player_id, []).append(
            _line(StatKind.ACTUAL, stats, season=season, week=of_week, points=None)
        )
    return {
        player_id: player
        for player_id, one in details.items()
        if (player := _player(player_id, one, lines.get(player_id, ()))) is not None
    }


def players_at(
    history: SqliteHistory,
    *,
    season: int,
    league_id: int,
    league: League,
    waivers: Mapping[int, Mapping[str, Any]],
    at: int,
    also: Iterable[int] = (),
) -> dict[int, Player]:
    """Every player as he stood at attempt `at`, without his ownership or draft
    ranks. Each carries his projections and results for the current week and the
    one before, and one on a roster also carries every later week's projection
    and every earlier week's result, as does each player in `also`. `waivers`
    is the league's waiver pool, by player."""
    week = league.current_scoring_period
    where = {"season": season, "league_id": league_id, "at": at}
    rosters = history.league_state(**where, kind="roster")
    holders = {
        entry["playerId"]: team_id
        for team_id, entries in rosters.items()
        for entry in entries
    }
    locked = {
        (lock, player_id)
        for locks in history.league_state(**where, kind="locks").values()
        for lock, player_ids in locks.items()
        for player_id in player_ids
    }
    followed = {*holders, *also}
    details = history.players_at(season=season, at=at)
    projected = history.projections_at(
        season=season, player_ids=details, weeks=(week - 1, week), at=at
    ) | history.projections_at(
        season=season,
        player_ids=followed,
        weeks=range(week + 1, LAST_PROJECTED_WEEK + 1),
        at=at,
    )
    results = (
        history.results_at(season=season, player_ids=details, weeks=(week,), at=at)
        | history.finished_results(
            season=season, player_ids=details, weeks=(week - 1,), at=at
        )
        | history.finished_results(
            season=season, player_ids=followed, weeks=range(1, week - 1), at=at
        )
    )
    rules = scoring(league.scoring_rules)

    lines: dict[int, list[StatLine]] = {}
    for kind, kept in (
        (StatKind.PROJECTION, projected),
        (StatKind.ACTUAL, results),
    ):
        for (player_id, of_week), stats in kept.items():
            position_id = details[player_id].position_id
            if position_id is not None:
                lines.setdefault(player_id, []).append(
                    _line(
                        kind,
                        stats,
                        season=season,
                        week=of_week,
                        points=league_points(stats, rules, position_id)
                        if stats
                        else None,
                    )
                )

    players = {}
    for player_id, one in details.items():
        player = _player(player_id, one, lines.get(player_id, ()))
        if player is None:
            continue
        waiting = waivers.get(player_id)
        clears = None if waiting is None else waiting.get("waiverProcessDate")
        players[player_id] = replace(
            player,
            pool_status=(
                "ONTEAM"
                if player_id in holders
                else "FREEAGENT"
                if waiting is None
                else "WAIVERS"
            ),
            waiver_clears_at=(
                None if clears is None else datetime.fromtimestamp(clears / 1000, UTC)
            ),
            on_team_id=holders.get(player_id, FREE_AGENCY),
            lineup_locked=("lineupLocked", player_id) in locked,
            roster_locked=("rosterLocked", player_id) in locked,
            trade_locked=("tradeLocked", player_id) in locked,
        )
    return players


def rosters_at(
    history: SqliteHistory,
    *,
    season: int,
    league_id: int,
    players: Mapping[int, Player],
    week: int,
    at: int,
) -> tuple[Roster, ...]:
    """Every team's roster as it stood at attempt `at`, with each player's
    projection and result for `week`."""
    where = {"season": season, "league_id": league_id, "at": at}
    rosters = history.league_state(**where, kind="roster")
    return tuple(
        Roster(
            team_id=team_id,
            entries=tuple(
                RosterEntry(
                    lineup_slot_id=entry["lineupSlotId"],
                    status=entry["status"],
                    player=player,
                    projection=player.pregame_projection(
                        season=season, scoring_period=week
                    ),
                    result=player.weekly_result(season=season, scoring_period=week),
                )
                for entry in entries
                for player in (players[entry["playerId"]],)
            ),
        )
        for team_id, entries in sorted(rosters.items())
    )


def projections_moved(
    history: SqliteHistory,
    *,
    season: int,
    league: League,
    players: Iterable[Player],
    since: datetime | None,
    at: int,
) -> dict[int, datetime]:
    """When each of these players' projections for the current week, as it stood
    at attempt `at`, was first read, by player, for those that replaced one
    worth different points after `since`."""
    positions = {one.player_id: one.default_position_id for one in players}
    rules = scoring(league.scoring_rules)
    standing: dict[int, float] = {}
    moved: dict[int, datetime] = {}
    for change in history.weekly_changes(
        season=season,
        player_ids=positions,
        weeks=[league.current_scoring_period],
        until=at,
    ):
        if change.stats is None:
            continue
        player_id = change.player_id
        points = league_points(change.stats, rules, positions[player_id])
        if standing.setdefault(player_id, points) != points:
            standing[player_id] = points
            moved[player_id] = datetime.fromtimestamp(change.seen_at, UTC)
    return {
        player_id: seen
        for player_id, seen in moved.items()
        if since is None or seen > since
    }
