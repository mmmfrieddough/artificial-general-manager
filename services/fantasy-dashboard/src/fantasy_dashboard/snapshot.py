"""Read the week's matchups, or the bound team's two independently saved
forecasts."""

import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime
from typing import Any

from espn_fantasy import Matchup, MatchupSide, simulation_odds
from fantasy_state import (
    CURRENT,
    LEAGUE,
    MATCHUPS,
    MISSED,
    POLL_INTERVAL,
    SIMULATION,
    Installation,
    SqliteHistory,
    UnknownSchema,
    bound_league,
    history_path,
    latest_read,
    model_runs_path,
    open_history,
    open_model_runs,
    schedule_at,
    week_runner,
)

BEHIND = 5.0
"""Seconds a play can go uncounted before the odds are said to be behind. Most are
counted within a second or two."""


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


def _forecast(team: Installation, period: int) -> dict[str, Any]:
    """The week as last played out, or why there are no odds. A trouble with it
    leaves the scores to be shown."""
    try:
        week = week_runner.latest(team.season, team.league_id, period)
    except (sqlite3.Error, UnknownSchema):
        week = None
    if week is None:
        return {}
    if week.failure is not None:
        return {"no_forecast": week.failure}
    if week.finished is None:
        return {}
    answer = week.finished
    return {
        "forecast": {
            **answer.result,
            "at": answer.state_at.timestamp(),
            "runs": answer.runs,
            "version": answer.model,
        }
    }


def _behind(times: list[float]) -> dict[str, object] | None:
    """How many plays the odds do not count yet, and since when, from when each was
    first read."""
    if not times or time.time() - min(times) < BEHIND:
        return None
    return {"plays": len(times), "since": min(times)}


def _matchup(
    history: SqliteHistory,
    team: Installation,
    names: dict[int, str],
    where: dict[str, Any],
) -> dict[str, object]:
    read = latest_read(history, source=MATCHUPS, **where)
    schedule = schedule_at(history, **where)
    if read is None or schedule is None:
        return {}
    period = schedule.current_matchup_period
    found = _forecast(team, period)
    # The odds go with each matchup, and what is left speaks to all of them.
    forecast = found.get("forecast", {})
    odds = {one.pop("home"): one for one in forecast.pop("matchups", ())}
    points = forecast.pop("points", {})
    games = forecast.pop("games", ())
    waiting = [
        (
            one["teams"],
            history.plays_since(
                season=team.season,
                game_id=one["id"],
                after=one["at"],
                until=where["at"],
            ),
        )
        for one in forecast.pop("counted", ())
    ]
    unplayed = forecast.pop("unplayed", {})
    # ESPN's own total is the better one when it is newer, and while a game
    # waits at an earlier moment than it has reached.
    if forecast.get("held") or forecast.get("at", 0.0) < read.finished_at:
        points = {}

    def side(
        row: MatchupSide, projected: float | None, *, settled: bool
    ) -> dict[str, object]:
        return {
            "name": names.get(row.team_id) or f"Team {row.team_id}",
            "points": row.points
            if settled
            else points.get(str(row.team_id), row.points),
            "projected": projected,
            "mine": row.team_id == team.team_id,
        }

    def shown(game: Matchup) -> dict[str, object]:
        settled = game.settled
        teams = {side.team_id for side in (game.home, game.away) if side}
        chances = None if settled else odds.get(game.home.team_id)
        # A saved answer can be from a version that gave no projected totals.
        home, away = (chances or {}).pop("projected", (None, None))
        key = str(game.home.team_id)
        return {
            "id": game.matchup_id,
            "bracket": game.bracket,
            "decision": game.decision,
            "home": side(game.home, home, settled=settled),
            "away": side(game.away, away, settled=settled) if game.away else None,
            "odds": chances,
            "no_odds": None
            if settled or not game.away
            else next((unplayed[str(t)] for t in teams if str(t) in unplayed), None),
            "behind": _behind(
                [
                    at
                    for starting, times in waiting
                    if chances and teams.intersection(starting)
                    for at in times
                ]
            ),
            "games": [
                {name: one[name] for name in one if name not in ("teams", "effects")}
                | {
                    "effect": one.get("effects", {}).get(key),
                    "moved": one.get("moved", {}).get(key),
                }
                for one in games
                if not settled and teams.intersection(one["teams"])
            ],
        }

    return {
        **found,
        "late": time.time() - read.finished_at > MISSED * POLL_INTERVAL,
        "period": period,
        "weeks": schedule.scoring_periods.get(period, ()),
        "matchups": [shown(game) for game in schedule.current()],
    }


def _recorded(
    history: SqliteHistory, team: Installation, source: str
) -> dict[str, object]:
    latest = history.latest_attempt()
    if latest is None:
        return {}
    where: dict[str, Any] = {
        "season": team.season,
        "league_id": team.league_id,
        "at": latest.attempt_id,
    }
    polls = {}
    for name in (LEAGUE, source):
        attempt = history.last_attempt(source=name, at=latest.attempt_id)
        kept = latest_read(history, source=name, **where)
        polls[name] = {
            "read": kept.finished_at if kept else None,
            "failed": attempt.finished_at
            if attempt and attempt.outcome == "failed"
            else None,
        }
    data: dict[str, object] = {"polls": polls}

    settings = history.league_state(kind="settings", **where).get(0)
    if settings is None:
        return data
    teams = history.league_state(kind="team", **where)
    names = {key: row["name"].strip() for key, row in teams.items()}
    data.update(league=settings["name"], name=names.get(team.team_id))
    if source == MATCHUPS:
        data.update(_matchup(history, team, names, where))
    return data


def matchup() -> dict[str, object]:
    team = bound_league()
    if team is None:
        return {}
    data: dict[str, object] = {"season": team.season}
    if history_path().is_file():
        with closing(open_history(readonly=True)) as history:
            data.update(_recorded(history, team, MATCHUPS))
    return data


def season() -> dict[str, object]:
    team = bound_league()
    if team is None:
        return {}
    data: dict[str, object] = {"season": team.season}
    # A damaged or unavailable store must not hide the other forecast.
    if history_path().is_file():
        try:
            with closing(open_history(readonly=True)) as history:
                data.update(
                    _recorded(history, team, SIMULATION), espn=_espn(history, team)
                )
        except (sqlite3.Error, ValueError, KeyError, TypeError):
            data["history_error"] = True
    try:
        data["model"] = _model(team)
    except sqlite3.Error:
        data["model_error"] = True
    return data
