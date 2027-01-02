"""One scoring week's evidence, independent of the live runner."""

from collections.abc import Mapping
from contextlib import closing
from typing import Any

from espn_fantasy import LINEUP_SLOT_NAMES, Matchup, MatchupSide
from espn_fantasy.league import NON_STARTING_SLOTS, scoring_rule
from fantasy_state import (
    MATCHUPS,
    NFL_CLUB,
    NFL_GAME,
    STOPPAGES,
    SqliteHistory,
    bound_league,
    history_path,
    latest_read,
    league_points,
    model_runs_path,
    open_history,
    open_model_runs,
    schedule_at,
    scoring,
)

from .snapshot import scoring_week

SLOTS = (0, 2, 3, 4, 5, 6, 23, 7, 16, 17)


def _lineups(
    history: SqliteHistory,
    where: dict[str, Any],
    week: int,
    games: list[dict[str, Any]],
    before: dict[int, float],
) -> dict[int, list[dict[str, Any]]]:
    reads = list(history.lineup_reads(**where, week=week))
    if not reads:
        return {}
    season, at = where["season"], where["at"]
    settings = history.league_state(
        **(where | {"at": reads[-1].attempt_id}), kind="settings"
    )[0]
    items = settings.get("scoringSettings", {}).get("scoringItems")
    rules = scoring([scoring_rule(item) for item in items or ()])
    clubs = {club: game for game in games for club in game["clubs"]}
    # Freeze each kickoff separately. An afternoon substitution can still
    # change the late starters. If recording began during play, the first
    # observation after kickoff is all we have.
    cuts = {game["kickoff"] for game in games} | {None}
    starters: dict[int, dict[str, Any]] = {}
    for cutoff in cuts:
        read = next(
            (r for r in reversed(reads) if cutoff is None or r.finished_at <= cutoff),
            reads[0],
        )
        rosters = history.league_state(
            **(where | {"at": read.attempt_id}), kind="roster"
        )
        held = {
            entry["playerId"]: (team, entry["lineupSlotId"])
            for team, entries in rosters.items()
            for entry in entries
            if entry["lineupSlotId"] not in NON_STARTING_SLOTS
        }
        players = history.players_at(season=season, at=read.attempt_id, player_ids=held)
        for player, (team, slot) in held.items():
            info = players.get(player)
            game = clubs.get(info.pro_team_id) if info else None
            if (game and game["kickoff"]) != cutoff:
                continue
            starters[player] = {
                "team": team,
                "id": player,
                "name": info.name if info and info.name else f"Player {player}",
                "position": info.position_id if info else None,
                "slot_id": slot,
                "slot": LINEUP_SLOT_NAMES.get(slot, f"slot {slot}"),
                "game": game and game["id"],
                "kickoff": cutoff,
                "lineup_at": read.finished_at,
                "before": before.get(player),
                "projected": None,
                "points": None,
            }

    def points(man: dict[str, Any], stats: Mapping[int, float] | None) -> float | None:
        if stats is None or items is None or man["position"] is None:
            return None
        return round(league_points(stats, rules, man["position"]), 2)

    for change in history.weekly_changes(
        season=season, player_ids=starters, weeks=[week], until=at
    ):
        man = starters[change.player_id]
        if man["kickoff"] and change.seen_at < man["kickoff"]:
            man.update(projected=points(man, change.stats), projected_at=change.seen_at)
    for change in history.result_changes(
        season=season, player_ids=starters, week=week, at=at
    ):
        man = starters[change.player_id]
        man.update(points=points(man, change.stats), points_at=change.seen_at)
    rows: dict[int, list[dict[str, Any]]] = {}
    for man in sorted(
        starters.values(),
        key=lambda p: (
            SLOTS.index(p["slot_id"]) if p["slot_id"] in SLOTS else len(SLOTS)
        ),
    ):
        rows.setdefault(man.pop("team"), []).append(man)
    return rows


def _games(
    history: SqliteHistory, season: int, at: int, week: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    clubs = history.nfl_schedule(season=season, kind=NFL_CLUB, at=at)
    games, plays = [], []
    for key, raw in history.nfl_schedule(season=season, kind=NFL_GAME, at=at).items():
        if raw["scoringPeriodId"] != week:
            continue
        sides = [raw.get(side + "ProTeamId") for side in ("home", "away")]
        home, away = [clubs.get(team, {}).get("abbrev", "") for team in sides]
        game = history.live_game_at(season=season, game_id=key, at=at)
        state = game.state or {}
        scores = {one["id"]: one["score"] for one in state.get("competitors", [])}
        over = state.get("status") == "post" or raw.get("statsOfficial", False)
        score = [scores.get(team) for team in sides]
        if over and None in score and game.plays:
            last = game.plays[max(game.plays)]
            score = [last.get("homeScore"), last.get("awayScore")]
        games.append(
            {
                "id": key,
                "clubs": sides,
                "home": home,
                "away": away,
                "over": over,
                "live": False,
                "score": score,
                "kickoff": raw["date"] / 1000
                if raw.get("date") and not raw.get("startTimeTBD")
                else None,
            }
        )
        times = history.play_observations(season=season, game_id=key, at=at)
        for number, play in game.plays.items():
            if play.get("type", {}).get("id") in STOPPAGES:
                continue
            first, revised = times[number]
            clock = play.get("clock", {}).get("value")
            quarter = play.get("period", {}).get("number")
            when = ""
            if clock is not None and quarter:
                minutes, seconds = divmod(int(clock), 60)
                label = "OT" if quarter > 4 else f"Q{quarter}"
                when = f"{label} {minutes}:{seconds:02d}"
            plays.append(
                {
                    "game": key,
                    "play": number,
                    "at": first,
                    "observed_at": first,
                    "corrected_at": revised if revised > first else None,
                    "played_at": when,
                    "said": play.get("text", ""),
                    "who": [
                        one["athlete"]
                        for one in play.get("participants", ())
                        if "athlete" in one
                    ],
                    "found": {},
                    "effects": {},
                    "changes": {},
                    "plays": 1,
                }
            )
    return games, plays


def recorded_week(
    week: int | None = None, matchup: int | None = None
) -> dict[str, Any]:
    """Without a week, list the schedule and which weeks have recorded rosters."""
    team = bound_league()
    if team is None or not history_path().is_file():
        return {}
    with closing(open_history(readonly=True)) as history:
        latest = history.latest_attempt()
        if latest is None:
            return {}
        where: dict[str, Any] = {
            "season": team.season,
            "league_id": team.league_id,
            "at": latest.attempt_id,
        }
        schedule = schedule_at(history, **where)
        read = latest_read(history, source=MATCHUPS, **where)
        if not schedule or not read:
            return {}
        current = scoring_week(history, schedule, where)
        periods = {w: p for p, weeks in schedule.scoring_periods.items() for w in weeks}
        if week is None:
            rostered = history.roster_weeks(**where)
            return {
                "season": team.season,
                "current": current,
                "weeks": [
                    {
                        "week": w,
                        "period": p,
                        "recorded": w in rostered,
                        "scheduled": bool(schedule.for_matchup_period(p)),
                    }
                    for w, p in sorted(periods.items())
                ],
            }
        if week not in periods:
            return {}
        period = periods[week]
        weeks = schedule.scoring_periods[period]
        pairs = [
            g
            for g in schedule.for_matchup_period(period)
            if matchup is None or g.matchup_id == matchup
        ]
        if matchup is not None and not pairs:
            return {}
        names = history.league_state(**where, kind="team")
        games, plays = _games(history, team.season, latest.attempt_id, week)
        kickoff = min((g["kickoff"] for g in games if g["kickoff"]), default=None)
        chances: list[Any] = []
        before: dict[int, float] = {}
        opening: dict[str, Any] = {}
        # The runner only forecasts the last week of a multi-week matchup.
        if week == max(weeks) and model_runs_path().is_file():
            key = {"season": team.season, "league_id": team.league_id, "period": period}
            with closing(open_model_runs(readonly=True)) as runs:
                saved = runs.week(**key)
                before = runs.players(**key)
                if kickoff:
                    opening = runs.opening(**key, at=kickoff)
            effects = {(one["game"], one["play"]): one for one in saved.plays}
            for play in plays:
                saved_play = effects.get((play["game"], play["play"]), {})
                if play["corrected_at"]:
                    # The model's copy of the play can predate ESPN's correction.
                    saved_play = {
                        k: v
                        for k, v in saved_play.items()
                        if k not in ("said", "played_at", "who")
                    }
                play.update(saved_play)
            chances = list(saved.chances)
        lineups = _lineups(history, where, week, games, before)

        def side(
            row: MatchupSide, settled: bool, weekly: dict[int, float]
        ) -> dict[str, Any]:
            name = names.get(row.team_id, {})
            points = weekly.get(week)
            prior = [w for w in weeks if w < week]
            carry = (
                sum(weekly[w] for w in prior)
                if all(w in weekly for w in prior)
                else None
            )
            if (
                settled
                and week == max(weeks)
                and carry is not None
                and week not in row.points_by_week
            ):
                # A correction to the settled total can supersede the last
                # weekly score seen during play.
                points = round(row.points - carry, 2)
            return {
                "team": row.team_id,
                "name": name.get("name") or f"Team {row.team_id}",
                "short": name.get("abbrev") or f"T{row.team_id}",
                "mine": row.team_id == team.team_id,
                "points": points,
                "carry": carry,
                "total": row.points if settled else None,
                "projected": None,
                "lineup": lineups.get(row.team_id, []),
            }

        def shown(game: Matchup) -> dict[str, Any]:
            revisions: list[dict[str, Any]] = []
            weekly: dict[str, dict[int, float]] = {"home": {}, "away": {}}
            settled = game.settled or (
                game.away is None and current is not None and current > max(weeks)
            )
            for seen, record in history.matchup_changes(
                **where, matchup=game.matchup_id
            ):
                if (
                    record["matchupPeriodId"] != period
                    or record["home"]["teamId"] != game.home.team_id
                    or (record.get("away") or {}).get("teamId")
                    != (game.away and game.away.team_id)
                ):
                    continue
                for which, by_week in weekly.items():
                    values = (record.get(which) or {}).get(
                        "pointsByScoringPeriod"
                    ) or {}
                    by_week.update({int(w): v for w, v in values.items()})
                if game.away and record["winner"] != "UNDECIDED":
                    result = {
                        "home": record["home"]["totalPoints"],
                        "away": record["away"]["totalPoints"],
                        "winner": record["winner"],
                    }
                    if not revisions or any(
                        revisions[-1][k] != v for k, v in result.items()
                    ):
                        revisions.append({"at": seen, **result})
            return {
                "id": game.matchup_id,
                "bracket": game.bracket,
                "decision": game.decision if week == max(weeks) else None,
                "series": game.decision,
                "final_scores": revisions,
                "home": side(game.home, settled, weekly["home"]),
                "away": side(game.away, settled, weekly["away"]) if game.away else None,
                "odds": None,
                "swings": {},
            }

        rows = [shown(game) for game in pairs]
        if matchup is not None:
            home = str(pairs[0].home.team_id)
            lineup = [
                one
                for name in ("home", "away")
                for one in (rows[0][name] or {}).get("lineup", [])
            ]
            relevant = {one["game"] for one in lineup}
            starters = {str(one["id"]) for one in lineup}
            plays = [p for p in plays if p["game"] in relevant or home in p["found"]]
            for play in plays:
                for field in ("effects", "found"):
                    play[field] = (
                        {home: play[field][home]} if home in play[field] else {}
                    )
                play["changes"] = {
                    p: v for p, v in play["changes"].items() if p in starters
                }
            relevant.update(p["game"] for p in plays)
            games = [g for g in games if g["id"] in relevant]
            opening = {home: opening[home]} if home in opening else {}
            chances = [
                (t, {home: values[home]}) for t, values in chances if home in values
            ]
        return {
            "season": team.season,
            "week": week,
            "period": period,
            "weeks": weeks,
            "current": current,
            "observed_at": read.finished_at,
            "matchups": rows,
            "games": games,
            "kickoff": kickoff,
            "opening": opening,
            "projected": {
                k: v["projected"] for k, v in opening.items() if "projected" in v
            },
            "chances": chances,
            "plays": sorted(plays, key=lambda p: (p["at"], p["game"], p["play"])),
        }
