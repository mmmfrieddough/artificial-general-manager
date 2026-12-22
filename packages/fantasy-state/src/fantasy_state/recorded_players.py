"""Players and rosters rebuilt from what the recorder kept, as they stood at any
attempt, with every figure in the league's own scoring."""

from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime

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
from espn_fantasy.reads import DEFAULT_RECENT_RESULTS
from fantasy_engine.scoring import ScoringRule as Rule

from .engine_terms import league_points, scoring
from .history import SqliteHistory

_RESULT_WEEKS = DEFAULT_RECENT_RESULTS + 1
"""Weeks back that hold a player's recent results, one of them his bye."""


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


def _latest(
    results: Mapping[tuple[int, int], Mapping[int, float]], *, week: int
) -> dict[tuple[int, int], Mapping[int, float]]:
    """Each player's result for `week` and his latest `DEFAULT_RECENT_RESULTS`
    before it, a week he sat out counting as one."""
    before = Counter[int]()
    latest = {}
    for played in sorted(results, key=lambda played: played[1], reverse=True):
        player_id, of_week = played
        if of_week < week:
            before[player_id] += 1
        if before[player_id] <= DEFAULT_RECENT_RESULTS:
            latest[played] = results[played]
    return latest


def players_at(
    history: SqliteHistory, *, season: int, league_id: int, league: League, at: int
) -> dict[int, Player]:
    """Every player as he stood at attempt `at`, without his ownership or draft
    ranks: with his projection for the current week and the one before, his
    latest results, and, for one on a roster, each later week's projection."""
    week = league.current_scoring_period
    where = {"season": season, "league_id": league_id, "at": at}
    rosters = history.league_state(**where, kind="roster")
    waivers = history.league_state(**where, kind="waiver")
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
    details = history.players_at(season=season, at=at)
    projected = history.projections_at(
        season=season, player_ids=details, weeks=(week - 1, week), at=at
    ) | history.projections_at(
        season=season,
        player_ids=holders,
        weeks=range(week + 1, LAST_PROJECTED_WEEK + 1),
        at=at,
    )
    results = history.results_at(
        season=season,
        player_ids=details,
        weeks=range(week - _RESULT_WEEKS, week + 1),
        at=at,
    )
    rules = scoring(league.scoring_rules)

    lines: dict[int, list[StatLine]] = {}
    for kind, kept in (
        (StatKind.PROJECTION, projected),
        (StatKind.ACTUAL, _latest(results, week=week)),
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
) -> tuple[Roster, ...] | None:
    """Every team's roster as it stood at attempt `at`, with each player's
    projection and result for `week`, and nothing where the recorder had not
    read which players are locked by then."""
    where = {"season": season, "league_id": league_id, "at": at}
    if not history.league_state(**where, kind="locks"):
        return None
    rosters = history.league_state(**where, kind="roster")
    return tuple(
        Roster(
            team_id=team_id,
            entries=tuple(
                RosterEntry(
                    lineup_slot_id=entry["lineupSlotId"],
                    status=entry["status"],
                    injury_status=None,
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
) -> dict[int, datetime]:
    """When each of these players' projections for the current week was first
    read, for those that replaced a different one after `since`, by player."""
    positions = {one.player_id: one.default_position_id for one in players}
    rules = scoring(league.scoring_rules)
    standing: dict[int, float] = {}
    moved: dict[int, datetime] = {}
    for change in history.weekly_changes(
        season=season, player_ids=positions, weeks=[league.current_scoring_period]
    ):
        if change.stats is None:
            continue
        player_id = change.player_id
        points = league_points(change.stats, rules, positions[player_id])
        if standing.setdefault(player_id, points) != points:
            standing[player_id] = points
            moved[player_id] = datetime.fromtimestamp(change.seen_at, UTC)
    return {
        player_id: at for player_id, at in moved.items() if since is None or at > since
    }
