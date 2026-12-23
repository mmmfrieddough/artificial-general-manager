"""Read the bound team's matchup and the two independently saved forecasts."""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from typing import Any

from espn_fantasy import MatchupSide, simulation_odds
from fantasy_state import (
    CURRENT,
    LEAGUE,
    MATCHUPS,
    SIMULATION,
    Installation,
    SqliteHistory,
    bound_league,
    history_path,
    latest_read,
    model_runs_path,
    open_history,
    open_model_runs,
    schedule_at,
)


def _model(team: Installation) -> dict[str, object] | None:
    if not model_runs_path().is_file():
        return None
    with closing(open_model_runs(readonly=True)) as runs:
        run = runs.at(
            season=team.season, league_id=team.league_id, as_of=datetime.now(UTC)
        )
    if run is None:
        return None
    for odds in run.odds.teams:
        if odds.team_id == team.team_id:
            return {
                "at": run.as_of.timestamp(),
                "version": run.model,
                "runs": run.odds.runs,
                "title": odds.title,
                "playoffs": odds.playoffs,
                "bye": odds.bye,
            }
    return None


def _espn(history: SqliteHistory, team: Installation) -> dict[str, float] | None:
    changes = history.simulation_changes(
        season=team.season, league_id=team.league_id, team_ids=[team.team_id]
    )
    for change in reversed(changes):
        if change.run == CURRENT:
            odds = simulation_odds(change.results)
            return {
                "at": change.run_at,
                "title": odds.title_chance,
                "playoffs": odds.playoff_chance,
                "bye": odds.bye_chance,
            }
    return None


def _recorded(history: SqliteHistory, team: Installation) -> dict[str, object]:
    latest = history.latest_attempt()
    if latest is None:
        return {}
    where: dict[str, Any] = {
        "season": team.season,
        "league_id": team.league_id,
        "at": latest.attempt_id,
    }
    polls = {}
    for source in (LEAGUE, MATCHUPS, SIMULATION):
        attempt = history.last_attempt(source=source, at=latest.attempt_id)
        kept = latest_read(history, source=source, **where)
        polls[source] = {
            "read": kept.finished_at if kept else None,
            "failed": attempt.finished_at
            if attempt and attempt.outcome == "failed"
            else None,
        }
    data: dict[str, object] = {"polls": polls, "espn": _espn(history, team)}

    settings = history.league_state(kind="settings", **where).get(0)
    if settings is None:
        return data
    teams = history.league_state(kind="team", **where)
    names = {key: row["name"].strip() for key, row in teams.items()}
    data.update(league=settings["name"], name=names.get(team.team_id))
    schedule = schedule_at(history, **where)
    if schedule is None:
        return data
    period = schedule.current_matchup_period
    data.update(period=period, weeks=schedule.scoring_periods.get(period, ()))

    def side(row: MatchupSide) -> dict[str, object]:
        return {
            "name": names.get(row.team_id) or f"Team {row.team_id}",
            "points": row.points,
            "projected": row.projected_points,
            "mine": row.team_id == team.team_id,
        }

    data["matchups"] = [
        {
            "bracket": game.bracket,
            "decision": game.decision,
            "home": side(game.home),
            "away": side(game.away) if game.away else None,
        }
        for game in schedule.current()
        if game.home.team_id == team.team_id
        or (game.away and game.away.team_id == team.team_id)
    ]
    return data


def snapshot() -> dict[str, object]:
    team = bound_league()
    if team is None:
        return {}
    data: dict[str, object] = {"season": team.season}
    # A damaged or unavailable store must not hide the other forecast.
    if history_path().is_file():
        try:
            with closing(open_history(readonly=True)) as history:
                data.update(_recorded(history, team))
        except (sqlite3.Error, ValueError, KeyError, TypeError):
            data["history_error"] = True
    try:
        data["model"] = _model(team)
    except sqlite3.Error:
        data["model_error"] = True
    return data
