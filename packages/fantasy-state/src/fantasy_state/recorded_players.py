"""Players and rosters rebuilt from what the recorder kept, as they stood at any
attempt, with every figure in the league's own scoring."""

from collections.abc import Iterable, Mapping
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
from fantasy_engine.scoring import ScoringRule as Rule

from .engine_terms import league_points, scoring
from .history import SqliteHistory


def _line(
    kind: StatKind,
    stats: Mapping[int, float],
    *,
    season: int,
    week: int,
    rules: Mapping[int, Rule],
    position_id: int,
) -> StatLine:
    return StatLine(
        surface=StatSurface(
            kind=kind, horizon=StatHorizon.WEEK, season=season, scoring_period=week
        ),
        points=league_points(stats, rules, position_id) if stats else None,
        average=None,
        component_count=len(stats),
        game_id=None,
        pro_team_id=None,
        components=stats,
    )


def players_at(
    history: SqliteHistory,
    *,
    season: int,
    league_id: int,
    league: League,
    waivers: Mapping[int, Mapping[str, Any]],
    at: int,
    also: Iterable[int] = (),
    results_at: int | None = None,
) -> dict[int, Player]:
    """Every player as he stood at attempt `at`, without his ownership or draft
    ranks. Each carries his projections and results for the current week and the
    one before, and one on a roster also carries every later week's projection
    and every earlier week's result, as does each player in `also`. `waivers`
    is the league's waiver pool, by player. `results_at` reads the results of
    the weeks before the current one as of an attempt of their own."""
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
    results_at = at if results_at is None else results_at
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
        | history.results_at(
            season=season, player_ids=details, weeks=(week - 1,), at=results_at
        )
        | history.results_at(
            season=season, player_ids=followed, weeks=range(1, week - 1), at=results_at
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
                        rules=rules,
                        position_id=position_id,
                    )
                )

    players = {}
    for player_id, one in details.items():
        if one.name is None or one.position_id is None or one.pro_team_id is None:
            continue
        waiting = waivers.get(player_id)
        clears = None if waiting is None else waiting.get("waiverProcessDate")
        players[player_id] = Player(
            player_id=player_id,
            name=one.name,
            default_position_id=one.position_id,
            eligible_slots=one.eligible_slots,
            pro_team_id=one.pro_team_id,
            injury_status=one.injury_status,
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
            draft_ranks={},
            percent_owned=None,
            stats=tuple(lines.get(player_id, ())),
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
    locks_unread: bool = False,
) -> tuple[Roster, ...] | None:
    """Every team's roster as it stood at attempt `at`, with each player's
    projection and result for `week`, and nothing where the recorder had not
    read which players are locked by then, unless `locks_unread` allows it."""
    where = {"season": season, "league_id": league_id, "at": at}
    if not locks_unread and not history.league_state(**where, kind="locks"):
        return None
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
