"""Read the week's matchups, or the bound team's two independently saved
forecasts."""

import sqlite3
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from espn_fantasy import (
    LINEUP_SLOT_NAMES,
    LeagueSchedule,
    Matchup,
    MatchupSide,
    simulation_odds,
)
from fantasy_state import (
    CURRENT,
    LEAGUE,
    MATCHUPS,
    MISSED,
    NFL_GAME,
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

LAST = ("games", "rest", "lineups")
"""What is still shown of the last answer once the week cannot be played."""

FLAT = 0.0005
"""The most a chance can differ from those around it and be left out of its line."""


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
        found: dict[str, Any] = {"no_forecast": week.failure}
        if last := week.finished:
            # The games as they last were, without the odds.
            found["stale"] = {
                **{name: last.result.get(name, {}) for name in LAST},
                "at": last.state_at.timestamp(),
            }
        return found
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


def _before(team: Installation, period: int) -> dict[int, float]:
    """What each starter was expected to score just before his game."""
    try:
        with closing(open_model_runs(readonly=True)) as runs:
            return runs.players(
                season=team.season, league_id=team.league_id, period=period
            )
    except (sqlite3.Error, UnknownSchema):
        # The model's service brings an older file up to date when it next writes.
        return {}


def _behind(times: list[float]) -> dict[str, object] | None:
    """How many plays the odds do not count yet, and since when, from when each was
    first read."""
    if not times or time.time() - min(times) < BEHIND:
        return None
    return {"plays": len(times), "since": min(times)}


def scoring_week(
    history: SqliteHistory, schedule: LeagueSchedule, where: dict[str, Any]
) -> int | None:
    """The league and matchup reads can roll over separately. Keep the week
    within the period shown on the scoreboard."""
    weeks = schedule.scoring_periods.get(schedule.current_matchup_period, ())
    if len(weeks) == 1:
        return weeks[0]
    read = latest_read(history, source=LEAGUE, **where)
    week = (read.scope or {}).get("scoring_period") if read else None
    if week is not None and weeks and week < min(weeks):
        return min(weeks)
    if week in weeks:
        return int(week)
    return max(weeks, default=None)


def _matchup(
    history: SqliteHistory,
    team: Installation,
    names: dict[int, tuple[str, str]],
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
    stale = found.pop("stale", {})
    shown_last = stale or forecast
    odds = {one.pop("home"): one for one in forecast.pop("matchups", ())}
    points = forecast.pop("points", {})
    swings = forecast.pop("swings", {})
    # An answer from a version that said less of the games gives none in progress.
    games = [
        one | {"live": live}
        for key, live in (("games", True), ("rest", False))
        for one in shown_last.pop(key, ())
        if "said" in one or not live
    ]
    for one in games:
        one.pop("last_play", None)
    before = _before(team, period)
    lineups = {
        int(key): [
            one
            | {
                "slot": LINEUP_SLOT_NAMES.get(one["slot"], ""),
                "before": before.get(one["id"]),
            }
            for one in lineup
        ]
        for key, lineup in shown_last.pop("lineups", {}).items()
    }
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
        name, short = names.get(row.team_id, ("", ""))
        name = name or f"Team {row.team_id}"
        return {
            "team": row.team_id,
            "name": name,
            "short": short or name[:4].upper(),
            "points": row.points
            if settled
            else points.get(str(row.team_id), row.points),
            "projected": projected,
            "mine": row.team_id == team.team_id,
            "lineup": lineups.get(row.team_id, []),
        }

    def shown(game: Matchup) -> dict[str, object]:
        settled = game.settled
        teams = {side.team_id for side in (game.home, game.away) if side}
        chances = None if settled else odds.get(game.home.team_id)
        # A saved answer can be from a version that gave no projected totals.
        home, away = (chances or {}).pop("projected", (None, None))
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
            "swings": swings.get(str(game.home.team_id), {}),
        }

    return {
        **found,
        "late": time.time() - read.finished_at > MISSED * POLL_INTERVAL,
        "period": period,
        "weeks": schedule.scoring_periods.get(period, ()),
        "week": scoring_week(history, schedule, where),
        "matchups": [shown(game) for game in schedule.current()],
        "games": games,
        "games_at": stale.get("at"),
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
    names = {
        key: (row["name"].strip(), (row.get("abbrev") or "").strip())
        for key, row in teams.items()
    }
    data.update(league=settings["name"], name=names.get(team.team_id, (None,))[0])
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


def _thinned(
    chances: Sequence[tuple[float, Mapping[str, float]]],
) -> Iterator[tuple[float, dict[str, float]]]:
    """The moments a line cannot be drawn without. One goes where every chance is
    within `FLAT` of the last moment kept and of the next."""
    last: Mapping[str, float] = {}
    for n, (at, now) in enumerate(chances):
        after = chances[n + 1][1] if n + 1 < len(chances) else {}
        if any(
            key not in last
            or key not in after
            or abs(now[key] - last[key]) > FLAT
            or abs(now[key] - after[key]) > FLAT
            for key in now
        ):
            last = now
            yield at, {key: round(chance, 4) for key, chance in now.items()}


def week() -> dict[str, object]:
    """How each matchup's chances went, and what every play did to them."""
    team = bound_league()
    if team is None or not history_path().is_file() or not model_runs_path().is_file():
        return {}
    with closing(open_history(readonly=True)) as history:
        latest = history.latest_attempt()
        if latest is None:
            return {}
        scope = {
            "season": team.season,
            "league_id": team.league_id,
            "at": latest.attempt_id,
        }
        schedule = schedule_at(history, **scope)
        if schedule is None:
            return {}
        period = schedule.current_matchup_period
        current = scoring_week(history, schedule, scope)
        last = max(schedule.scoring_periods.get(period, ()), default=None)
        if current != last:
            return {}
        games = history.nfl_schedule(
            season=team.season, kind=NFL_GAME, at=latest.attempt_id
        )
        kickoff = min(
            (
                game["date"] / 1000
                for game in games.values()
                if game["scoringPeriodId"] == last and "date" in game
            ),
            default=0.0,
        )
        where = {
            "season": team.season,
            "league_id": team.league_id,
            "period": period,
        }
        with closing(open_model_runs(readonly=True)) as runs:
            found = runs.week(**where)
            projected = runs.projected_before(**where, at=kickoff)
        # ESPN can take a play back.
        standing = {
            game_id: history.live_game_at(
                season=team.season, game_id=game_id, at=latest.attempt_id
            ).plays
            for game_id in {one["game"] for one in found.plays}
        }
    return {
        "period": period,
        "week": current,
        "kickoff": kickoff,
        "projected": projected,
        "chances": list(_thinned(found.chances)),
        "plays": [one for one in found.plays if one["play"] in standing[one["game"]]],
    }


def season(team: int | None = None) -> dict[str, object]:
    bound = bound_league()
    if bound is None:
        return {}
    installation = replace(bound, team_id=team) if team is not None else bound
    data: dict[str, object] = {"season": installation.season}
    if team is not None and not history_path().is_file():
        return {}
    # A damaged or unavailable store must not hide the other forecast.
    if history_path().is_file():
        try:
            with closing(open_history(readonly=True)) as history:
                latest = history.latest_attempt()
                teams = (
                    history.league_state(
                        season=bound.season,
                        league_id=bound.league_id,
                        kind="team",
                        at=latest.attempt_id,
                    )
                    if latest
                    else {}
                )
                if teams:
                    data.update(
                        team=installation.team_id,
                        teams=[
                            {"team": key, "name": value["name"]}
                            for key, value in sorted(teams.items())
                        ],
                    )
                if team is not None and team not in teams:
                    return {}
                data.update(
                    _recorded(history, installation, SIMULATION),
                    espn=_espn(history, installation),
                )
        except (sqlite3.Error, ValueError, KeyError, TypeError):
            data["history_error"] = True
    try:
        data["model"] = _model(installation)
    except sqlite3.Error:
        data["model_error"] = True
    return data
