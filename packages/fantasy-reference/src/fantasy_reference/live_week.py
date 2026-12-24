"""The league's current week as it stands, queued as it changes and played out
by the season model on simulated NFL games."""

import time
from base64 import b64decode, b64encode
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from functools import cache
from itertools import chain
from typing import Any

import numpy as np
from espn_fantasy import stat_name
from fantasy_data.game_inputs import GameInput, game_inputs
from fantasy_data.live_starts import LiveStart, live_start
from fantasy_engine.game_season import (
    GameSeason,
    ScoredBatch,
    points_so_far,
    tie_share,
)
from fantasy_engine.kept_week import KeptWeek
from fantasy_engine.nfl_model import Next
from fantasy_engine.nfl_scoring import uncovered
from fantasy_engine.play_by_play import SUPPLIED, Forecast
from fantasy_engine.play_by_play.simulation import BLOCK
from fantasy_state import (
    LIVE,
    Installation,
    SqliteHistory,
    open_history,
    read_installation,
    week_runner,
)
from fantasy_state.game_season import game_plan
from fantasy_state.model_version import fingerprint, game_model_version
from fantasy_state.runner import digest

from .assembly import recorded_league, season_reads

SETTLED = 1.0
"""Seconds since the last poll kept anything before the league is read again. A
poll keeps a dozen reads one after the other."""

PASSING = 60.0
"""Seconds a game can stand still before it is named. The moments between two
plays that the model cannot go on from pass sooner."""

QUIET = 120.0
"""Seconds without a word from ESPN's push before the games in progress are named.
The recorder keeps one at least every half minute while a game is on."""

PERCENTILES = (5, 25, 50, 75, 95)

_NFLVERSE = {"LAR": "LA", "WSH": "WAS"}
"""The clubs the game model knows by another abbreviation than ESPN's."""

type _Inputs = tuple[LiveStart, tuple[str, str]]
"""A game's starting point, and its clubs with the home one first."""


@dataclass(frozen=True)
class _League:
    """What a poll or a kickoff can change, as against a play."""

    installation: Installation
    attempt: int
    at: float
    period: int
    week: int
    matchups: Sequence[tuple[int, int]]
    """The home and away team of each one still undecided."""

    starters: Mapping[int, Sequence[int]]
    """Who each team has in a starting slot, whose points count for it."""

    plan: GameSeason
    games: Mapping[int, GameInput]
    clubs: Mapping[int, tuple[str, str]]
    sits: Mapping[int, float]

    def name(self, game_id: int) -> str:
        home, away = self.clubs[game_id]
        return f"{away} at {home}"


@dataclass(frozen=True)
class _Start:
    at: float
    """When the game stood here."""

    start: LiveStart
    held: str | None
    """Why the model cannot go on from where the game stands now."""


@dataclass(frozen=True)
class _Refused:
    """A week under way that the model cannot play."""

    period: int
    reason: str


@dataclass(frozen=True)
class _Week:
    state: Mapping[str, Any]
    league: _League
    starts: Mapping[int, _Start]


def _moment(at: float) -> datetime:
    """The time an attempt finished, for a read as of it. A datetime holds whole
    microseconds, and rounded down it would leave the attempt itself out."""
    return datetime.fromtimestamp(at, UTC) + timedelta(microseconds=1)


def _read_league(
    history: SqliteHistory, installation: Installation, *, attempt: int, at: float
) -> _League | _Refused | None:
    """The week's matchups under way, and nothing where there are none or the
    league is not wholly read."""
    now = _moment(at)
    recorded = recorded_league(history, installation, now=now, at=attempt)
    if recorded is None:
        return None
    schedule, league, nfl = recorded.schedule, recorded.league, recorded.nfl
    assert schedule is not None and league is not None and nfl is not None
    period, week = schedule.current_matchup_period, league.current_scoring_period
    matchups = [
        (matchup.home.team_id, matchup.away.team_id)
        for matchup in schedule.current()
        if matchup.away is not None and not matchup.settled
    ]
    weeks = schedule.scoring_periods[period]
    if not matchups or week not in weeks:
        return None
    if week != max(weeks):
        return _Refused(
            period,
            f"This round runs through week {max(weeks)}, and only the current week"
            " can be simulated so far.",
        )
    reads = season_reads(recorded, now=now)
    if isinstance(reads, str):
        return _Refused(period, reads)
    try:
        inputs = game_inputs(history, season=installation.season, week=week, now=now)
        names = {
            one.game.game_id: (
                nfl.teams[one.game.home_team_id].abbrev,
                nfl.teams[one.game.away_team_id].abbrev,
            )
            for one in inputs
        }
        for one in inputs:
            if one.incomplete is not None:
                home, away = names[one.game.game_id]
                return _Refused(period, f"{away} at {home}: {one.incomplete}")
        plan = game_plan(
            reads,
            lines={
                (player_id, week): line
                for one in inputs
                for side in one.sides
                for player_id, line in side.items()
            },
            through=period,
        )
    except ValueError as refused:
        return _Refused(period, str(refused))
    (planned,) = plan.weeks
    return _League(
        installation=installation,
        attempt=attempt,
        at=at,
        period=period,
        week=week,
        matchups=matchups,
        starters={
            roster.team_id: [
                entry.player.player_id
                for entry in roster.entries
                if entry.lineup_slot_id in plan.seats
            ]
            for roster in reads.rosters
        },
        plan=plan,
        games={one.game.game_id: one for one in inputs},
        clubs=names,
        # The draw and the plan have to agree on who sits.
        sits={player: chance for one in inputs for player, chance in one.sits.items()}
        | dict(planned.sits),
    )


def _start(
    history: SqliteHistory, game: GameInput, *, season: int, at: float
) -> _Start:
    """The game as it stood at a time, or at the last moment before it that the
    model can go on from."""
    kickoff = game.game.kickoff
    moments = chain(
        (at,),
        history.play_times(season=season, game_id=game.game.game_id, by=at),
        () if kickoff is None else (kickoff.timestamp() - 1,),
    )
    held = None
    for moment in moments:
        found = live_start(history, game, season=season, now=_moment(moment))
        if isinstance(found, LiveStart):
            return _Start(moment, found, held)
        held = held or found
    raise ValueError(held)


@cache
def _version() -> str:
    code = fingerprint(
        _read_league,
        _start,
        LiveWeek.advance,
        LiveWeek._draws,
        LiveWeek._points,
        KeptWeek,
        ScoredBatch,
    )
    parts = code, game_model_version()
    return digest(parts)[:12]


class LiveWeek:
    """Follows the week for the queue, and plays it out when its turn comes.

    A state holds the moments to read the history at, so it gives the same
    answer in another process.
    """

    def __init__(self) -> None:
        self.kind = week_runner.week_kind(self)
        self._installation: Installation | None = None
        self._seen = 0
        """The latest attempt looked at."""

        self._polled = 0
        """The poll the league was last read as of, whatever came of it."""

        self._week: _Week | None = None
        self._kept: tuple[tuple[int, int, int], KeptWeek[_Inputs]] | None = None
        self._drawn: _Week | None = None

    def version(self) -> str:
        return _version()

    def look(self) -> None:
        """Queue the week again where a poll was kept since the last look, or a
        game had a play, a changed stat, or a change of status. A clock that
        only ran down queues nothing."""
        installation = read_installation()
        if installation != self._installation:
            self._installation, self._week = installation, None
            self._seen = self._polled = 0
        with closing(open_history(readonly=True)) as history:
            latest = history.latest_attempt()
            polled = history.latest_attempt(but=LIVE)
            if latest is None or polled is None:
                return
            settled = time.time() - polled.finished_at >= SETTLED
            due = settled and polled.attempt_id != self._polled
            week = self._week
            moved: set[int] = set()
            restated: set[int] = set()
            if week is not None and latest.attempt_id != self._seen:
                moved, restated = history.live_changes(
                    season=installation.season,
                    game_ids=week.league.games,
                    after=self._seen,
                    until=latest.attempt_id,
                )
            at = latest.finished_at
            league = None if week is None else week.league
            attempt = self._polled
            found: _League | _Refused | None = None
            if due or restated:
                # A kickoff locks its players, and a poll can change anything.
                attempt = polled.attempt_id if settled else self._polled
                found = _read_league(history, installation, attempt=attempt, at=at)
                league = found if isinstance(found, _League) else league
            if isinstance(found, _Refused):
                self._refuse(found, installation, at)
                week = None
            elif league is not None and (due or moved or restated):
                week = self._follow(history, league, moved | restated, at)
            # Last, so that a look that failed is made again.
            self._week, self._polled, self._seen = week, attempt, latest.attempt_id

    def _refuse(self, refused: _Refused, installation: Installation, at: float) -> None:
        self._submit({"refused": refused.reason}, installation, refused.period, at)

    def _follow(
        self,
        history: SqliteHistory,
        league: _League,
        changed: AbstractSet[int],
        at: float,
    ) -> _Week | None:
        """Queue the week with each changed game as it stands at `at`. A game in
        progress that did not change stays where it was, clock included, since
        moving it would have it drawn again."""
        installation = league.installation
        season = installation.season
        before = {} if self._week is None else self._week.starts
        starts = {}
        for game_id, game in league.games.items():
            was = before.get(game_id)
            again = (
                was is not None
                and game_id not in changed
                and was.start.snapshot.state is not None
            )
            try:
                start = _start(
                    history, game, season=season, at=was.at if was and again else at
                )
            except ValueError as reason:
                refused = _Refused(league.period, f"{league.name(game_id)}: {reason}")
                self._refuse(refused, installation, at)
                return None
            starts[game_id] = replace(start, held=was.held) if was and again else start
        state = {
            "season": season,
            "league": installation.league_id,
            "team": installation.team_id,
            "attempt": league.attempt,
            "at": league.at,
            "games": {str(game_id): one.at for game_id, one in starts.items()},
            "held": self._held(history, league, starts, at),
        }
        if self._week is not None and self._week.state == state:
            return self._week
        self._submit(state, installation, league.period, at)
        return _Week(state, league, starts)

    def _held(
        self,
        history: SqliteHistory,
        league: _League,
        starts: Mapping[int, _Start],
        at: float,
    ) -> dict[str, str]:
        """Why each game not simulated from where it stands now is not."""
        latest = history.latest_attempt()
        assert latest is not None
        heard = history.last_kept(
            source=LIVE, season=league.installation.season, at=latest.attempt_id
        )
        quiet = heard is None or at - heard.finished_at > QUIET
        held = {}
        for game_id, one in starts.items():
            under_way = (
                one.start.snapshot.state is not None
                and one.start.up_next != Next.NOTHING
            )
            if one.held and at - one.at > PASSING:
                held[league.name(game_id)] = one.held
            elif under_way and quiet:
                held[league.name(game_id)] = "ESPN's live feed has gone quiet"
        return held

    def _submit(
        self,
        state: Mapping[str, Any],
        installation: Installation,
        period: int,
        at: float,
    ) -> None:
        week_runner.submit(
            self.kind,
            state,
            season=installation.season,
            league=installation.league_id,
            period=period,
            state_at=datetime.fromtimestamp(at, UTC),
        )

    def _read(self, state: Mapping[str, Any]) -> _Week:
        if self._week is not None and self._week.state == state:
            return self._week
        if self._drawn is not None and self._drawn.state == state:
            return self._drawn
        installation = Installation(
            season=state["season"], league_id=state["league"], team_id=state["team"]
        )
        with closing(open_history(readonly=True)) as history:
            league = _read_league(
                history, installation, attempt=state["attempt"], at=state["at"]
            )
            if league is None or isinstance(league, _Refused):
                raise ValueError("the league is no longer recorded as it was")
            starts = {
                game_id: _start(
                    history,
                    game,
                    season=installation.season,
                    at=state["games"][str(game_id)],
                )
                for game_id, game in league.games.items()
            }
        return _Week(state, league, starts)

    def _draws(self, week: _Week, seed: int) -> KeptWeek[_Inputs]:
        league = week.league
        season = league.installation.season
        key = season, league.week, seed
        if self._kept is None or self._kept[0] != key:

            def prepare(inputs: _Inputs) -> Forecast:
                start, clubs = inputs
                return Forecast(
                    start.snapshot,
                    season=season,
                    week=league.week,
                    clubs=clubs,
                    receives_second=start.receives_second,
                    running=start.running,
                    play_clock=start.play_clock,
                    up_next=start.up_next,
                )

            self._kept = key, KeptWeek(league.week, seed=seed, prepare=prepare)
            self._drawn = None
        kept = self._kept[1]
        if self._drawn is not week:
            games = {}
            for game_id, one in week.starts.items():
                home, away = (
                    _NFLVERSE.get(club, club) for club in league.clubs[game_id]
                )
                games[str(game_id)] = one.start, (home, away)
            kept.update(games, sits=league.sits, rules=league.plan.rules)
            self._drawn = week
        return kept

    def _points(self, week: _Week) -> dict[int, float]:
        """What each team has scored in the matchup period."""
        league, plan = week.league, week.league.plan
        scored: dict[int, float] = {}
        for one in week.starts.values():
            snapshot = one.start.snapshot
            if snapshot.state is not None:
                scored |= points_so_far(
                    snapshot.recorded, snapshot.positions, plan.rules
                )
        return {
            team: round(
                plan.scored.get((league.period, team), 0.0)
                + sum(scored.get(player, 0.0) for player in starters),
                2,
            )
            for team, starters in league.starters.items()
        }

    def advance(
        self,
        state: Mapping[str, Any],
        *,
        seed: int,
        done: int,
        saved: Any,
        runs: int,
        deadline: float,
    ) -> tuple[int, Any, Any]:
        """What each run leaves for the next slice is the margin each home team
        finishes ahead by, since percentiles of slices cannot be combined."""
        if "refused" in state:
            raise ValueError(state["refused"])
        week = self._read(state)
        league, plan = week.league, week.league.plan
        kept = self._draws(week, seed)
        kept.draw(done, runs, deadline=deadline)
        margins = [
            [np.frombuffer(b64decode(one), np.float32)]
            for one in saved or [""] * len(league.matchups)
        ]
        for block in kept.ready(done):
            points = block.replay(plan).points
            for (home, away), found in zip(league.matchups, margins, strict=True):
                margin = points[league.period, home] - points[league.period, away]
                found.append(margin.round(4).astype(np.float32))
            done += BLOCK
            if done >= runs or time.monotonic() >= deadline:
                break
        if not done:
            return done, None, None
        drawn = [np.concatenate(found) for found in margins]
        return (
            done,
            [b64encode(one.tobytes()).decode() for one in drawn],
            {
                "matchups": [
                    {
                        "home": home,
                        "away": away,
                        "win_chance": round(
                            float(
                                np.mean(one > 0)
                                + tie_share(plan.season, league.period, home, away)
                                * np.mean(one == 0)
                            ),
                            4,
                        ),
                        "margins": np.percentile(one, PERCENTILES).round(2).tolist(),
                    }
                    for (home, away), one in zip(league.matchups, drawn, strict=True)
                ],
                "points": self._points(week),
                "held": state["held"],
                "uncovered": [
                    stat_name(stat) for stat in uncovered(plan.rules, SUPPLIED)
                ],
            },
        )
