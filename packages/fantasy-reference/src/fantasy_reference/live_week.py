"""The league's current week as it stands, queued as it changes and played out
by the season model on simulated NFL games."""

import time
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from functools import cache, partial
from itertools import chain
from typing import Any

import numpy as np
from espn_fantasy import stat_name
from fantasy_data.game_inputs import GameInput, game_inputs
from fantasy_data.live_starts import SAFETY, LiveStart, live_start
from fantasy_data.play_words import describe
from fantasy_data.playing import roster_health
from fantasy_engine.game_season import (
    GameSeason,
    Week,
    points_so_far,
    tie_share,
)
from fantasy_engine.kept_week import KeptWeek
from fantasy_engine.nfl_draws import Branch, GameDraws, SplitForecast
from fantasy_engine.nfl_model import Next, Snapshot, Team
from fantasy_engine.nfl_scoring import uncovered
from fantasy_engine.play_by_play import SUPPLIED, Forecast
from fantasy_engine.play_by_play.simulation import BLOCK
from fantasy_engine.workers import Workers
from fantasy_state import (
    LIVE,
    PLAYS,
    SIMULATION,
    WEATHER,
    Attempt,
    Installation,
    SqliteHistory,
    open_history,
    read_installation,
    week_runner,
)
from fantasy_state.engine_terms import league_points, scoring
from fantasy_state.game_season import game_plan
from fantasy_state.model_version import fingerprint, game_model_version
from fantasy_state.pickups import Pool
from fantasy_state.runner import digest
from fantasy_state.season_model import SEASON_SEED

from . import play_effects
from .assembly import recorded_league, scores_behind, season_reads
from .play_effects import Counted, PlayEffects, repeated

SETTLED = 1.0
"""Seconds since the last poll kept anything before the league is read again. A
poll keeps a dozen reads one after the other."""

STANDS = 1800.0
"""Seconds a read of the league is reused for while nothing it uses is kept. Time
alone can change it: a player's chance of sitting turns on how near his kickoff is."""

UNUSED = (LIVE, PLAYS, SIMULATION, WEATHER)
"""The sources nothing in a read of the league comes from. Each game's own starting
point has the plays and the live state."""

PASSING = 60.0
"""Seconds a game can stand still before it is named. The moments between two
plays that the model cannot go on from pass sooner."""

QUIET = 120.0
"""Seconds without a word from ESPN's push before the games in progress are named.
The recorder keeps one at least every half minute while a game is on."""

PERCENTILES = (5, 25, 50, 75, 95)

STEP = 1_000
"""How many more runs a game, on average, make it worth counting the odds again once
every game has `WEEK_REFINED_RUNS`."""

SPREAD = 512
"""How many outcomes of each part of a margin, evenly spaced by rank, its
percentiles are taken from. Pairing 100,000 with 100,000 would be ten billion."""

ALL_BUT_OUT = 0.9
"""The chance of sitting from which a player is expected to score nothing, since the
few runs where he plays say little of his week."""

type _Sides = tuple[Team, Team]
type _Inputs = tuple[LiveStart, tuple[str, str], tuple[Branch[_Sides], ...]]
"""A game's starting point, its clubs with the home one first, and both clubs' other
lines by who plays."""


@dataclass(frozen=True)
class _League:
    """What a poll or a kickoff can change, as against a play."""

    installation: Installation
    read: Attempt
    """The poll it was read as of."""

    polled: Attempt
    """The latest poll it stands for: `read`, or a later one that kept nothing it
    uses."""

    at: float
    """When the latest attempt of any source finished, which can be a play later than
    the poll."""

    period: int
    week: int
    matchups: Sequence[tuple[int, int]]
    """The home and away team of each one still undecided that can be played."""

    unplayed: Mapping[int, str]
    """Why a team's matchup has no odds: somebody who could count for it is in a
    game that cannot be simulated."""

    starters: Mapping[int, Sequence[int]]
    """Who each team has in a starting slot, whose points count for it."""

    lineups: Mapping[int, Sequence[tuple[int, int, str]]]
    """The same with each one's slot and name."""

    projected: Mapping[int, float]
    """What ESPN projected each of them for, as last read before his kickoff."""

    tags: Mapping[int, tuple[str, str | None]]
    """ESPN's injury status of each who is not active, and the injury where its
    listings name one."""

    plan: GameSeason
    games: Mapping[int, GameInput]
    """Those that can be simulated."""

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


class _Refused(Exception):
    """Why the model cannot play a week that is under way."""

    def __init__(self, period: int, reason: str) -> None:
        super().__init__(reason)
        self.period = period


@dataclass(frozen=True)
class _Week:
    state: Mapping[str, Any]
    league: _League
    starts: Mapping[int, _Start]

    def for_draw(self) -> _League:
        """A return can beat the next poll clearing the Out tag. Keep the
        plan and the shared draws in agreement without changing that poll."""
        league = self.league
        back = {
            pid
            for one in self.starts.values()
            for pid in one.start.snapshot.returned
            if league.sits.get(pid)
        }
        if not back:
            return league
        (week,) = league.plan.weeks
        chances = dict.fromkeys(back, 0.0)
        return replace(
            league,
            plan=replace(league.plan, weeks=[_with_sits(week, chances)]),
            sits={**league.sits, **chances},
        )


@dataclass(frozen=True)
class Drawn:
    """The newest state's games, and what they rest on."""

    league: _League
    kept: KeptWeek[_Inputs]
    basis: Mapping[str, Any]


def _with_sits(week: Week, chances: Mapping[int, float]) -> Week:
    """The week with these chances of sitting in place of its own."""
    rosters = {
        team: [
            replace(player, sits=chances.get(player.player_id, player.sits))
            for player in roster
        ]
        for team, roster in week.rosters.items()
    }
    return replace(week, rosters=rosters, sits={**week.sits, **chances})


def _moment(at: float) -> datetime:
    """The time an attempt finished, for a read as of it. A datetime holds whole
    microseconds, and rounded down it would leave the attempt itself out."""
    return datetime.fromtimestamp(at, UTC) + timedelta(microseconds=1)


def _read_league(
    history: SqliteHistory, installation: Installation, *, attempt: int, at: float
) -> _League | None:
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
    if (figures := recorded.figures) is None:
        raise _Refused(period, "the player figures were not read")
    if not matchups or week not in weeks:
        return None
    if week != max(weeks):
        raise _Refused(
            period,
            f"This round runs through week {max(weeks)}, and only the current week"
            " can be simulated so far.",
        )
    try:
        reads = season_reads(recorded, now=now)
        inputs = game_inputs(history, season=installation.season, week=week, now=now)
        names = {
            one.game.game_id: (
                nfl.teams[one.game.home_team_id].abbrev,
                nfl.teams[one.game.away_team_id].abbrev,
            )
            for one in inputs
        }
        plan = game_plan(
            reads,
            lines={
                (player_id, week): line
                for one in inputs
                for side in one.sides
                for player_id, line in side.items()
            },
            through=period,
            pool=Pool(
                figures,
                history.projections_at(
                    season=installation.season,
                    player_ids=figures,
                    weeks=range(week + 1, league.final_scoring_period + 1),
                    at=attempt,
                ),
                roster_health(
                    (),
                    (),
                    unrostered=[
                        player
                        for player_id, player in figures.items()
                        if player_id not in reads.health
                    ],
                    schedule=nfl,
                    season=installation.season,
                    period=week,
                    now=now,
                    at=attempt,
                ),
            ),
        )
    except ValueError as reason:
        raise _Refused(period, str(reason)) from reason
    (planned,) = plan.weeks
    simulated = {
        player: one.sits.get(player, 0.0)
        for one in inputs
        if one.incomplete is None
        for player in one.positions
    }
    free = tuple(one for one in planned.clock.free if one.player_id in simulated)
    planned = _with_sits(
        replace(planned, clock=replace(planned.clock, free=free)),
        {one.player_id: simulated[one.player_id] for one in free}
        | {player: one.sits[player] for one in inputs for player in one.backups},
    )
    stuck: dict[int, str] = {}
    for one in inputs:
        if one.incomplete is None:
            continue
        gap = "{1} at {0}: {2}".format(*names[one.game.game_id], one.incomplete)
        clubs = one.game.home_team_id, one.game.away_team_id
        # One who has since changed clubs stays in the game he had a line for.
        stuck |= {
            player.player_id: gap
            for roster in planned.rosters.values()
            for player in roster
            if player.player_id in one.positions or player.starter.club in clubs
        }
    unplayed = {
        team: stuck[player.player_id]
        for team, roster in planned.rosters.items()
        for player in roster
        if player.player_id in stuck and (player.locked or player.sits < 1)
    }
    # Nobody left in such a game can count, and a replay needs everyone's points.
    rosters = {
        team: [player for player in roster if player.player_id not in stuck]
        for team, roster in planned.rosters.items()
        if team not in unplayed
    }
    polled = history.attempt(attempt)
    assert polled is not None
    lineups = {
        roster.team_id: [
            (entry.player.player_id, entry.lineup_slot_id, entry.player.name)
            for entry in roster.entries
            if entry.lineup_slot_id in plan.seats
        ]
        for roster in reads.rosters
    }
    rules = scoring(reads.league.scoring_rules)
    lines = {
        player: line
        for one in inputs
        for side in one.sides
        for player, line in side.items()
    }
    # Everyone on the club, since a lineup question can name a player added to a
    # roster after this read.
    branches = tuple(
        Branch(
            other.playing,
            other.sitting,
            {
                player: league_points(line, rules, one.positions[player])
                for player, line in other.value.items()
            },
        )
        for one in inputs
        for side in one.branches
        for other in side
    )
    statuses = {
        entry.player.player_id: entry.player.injury_status
        for roster in reads.rosters
        for entry in roster.entries
        if entry.player.injury_status not in (None, "ACTIVE")
    }
    listings = history.injury_listings_at(
        season=installation.season, player_ids=statuses, at=attempt
    )
    return _League(
        installation=installation,
        read=polled,
        polled=polled,
        at=at,
        period=period,
        week=week,
        matchups=[pair for pair in matchups if not unplayed.keys() & set(pair)],
        unplayed=unplayed,
        starters={team: [one for one, _, _ in row] for team, row in lineups.items()},
        lineups=lineups,
        projected={
            entry.player.player_id: league_points(
                lines[entry.player.player_id], rules, entry.player.default_position_id
            )
            for roster in reads.rosters
            for entry in roster.entries
            if entry.player.player_id in lines
        },
        tags={
            player: (status, listings.get(player, {}).get("injury"))
            for player, status in statuses.items()
            if status is not None
        },
        plan=replace(
            plan, weeks=[replace(planned, rosters=rosters, branches=branches)]
        ),
        games={one.game.game_id: one for one in inputs if one.incomplete is None},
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


def _unlocked(week: Week, games: Mapping[str, GameDraws]) -> list[str]:
    """The games with a player some team has yet to settle on starting."""
    free = {
        one.player_id
        for players in (*week.rosters.values(), week.clock.free)
        for one in players
        if not one.locked
    }
    return [key for key, game in games.items() if free & game.positions.keys()]


def _seated(week: Week) -> list[tuple[int, int]]:
    """Each team's players locked into its lineup, whose points count whatever else
    happens."""
    return [
        (team, one.player_id)
        for team, roster in week.rosters.items()
        for one in roster
        if one.locked and one.slots
    ]


def _odds(open_: np.ndarray, locked: np.ndarray, tie: float) -> dict[str, Any]:
    """The home team's odds with every outcome of the one part of its margin
    beside every outcome of the other."""
    open_, locked = np.sort(open_), np.sort(locked)
    thin = [
        part[((np.arange(SPREAD) + 0.5) * len(part) / SPREAD).astype(int)]
        for part in (open_, locked)
    ]
    margins = np.add.outer(*thin)
    return {
        # Rounded, one that is nearly certain would read as certain.
        "win_chance": float(np.mean(play_effects.wins(locked, open_, tie))),
        "margins": np.percentile(margins, PERCENTILES).round(2).tolist(),
    }


@cache
def _version() -> str:
    return digest((fingerprint(LiveWeek), game_model_version()))[:12]


def _other_sides(game: GameInput) -> tuple[Branch[_Sides], ...]:
    """Both clubs' lines in every combination but the one the game itself has."""
    home, away = (
        (*branches, Branch(frozenset(), frozenset(), side))
        for branches, side in zip(game.branches, game.sides, strict=True)
    )
    every = tuple(
        Branch(
            one.playing | other.playing,
            one.sitting | other.sitting,
            (one.value, other.value),
        )
        for one in home
        for other in away
    )
    return every[:-1]


def _prepare(season: int, week: int, inputs: _Inputs) -> Forecast | SplitForecast:
    start, clubs, others = inputs

    def forecast(snapshot: Snapshot) -> Forecast:
        return Forecast(
            snapshot,
            season=season,
            week=week,
            clubs=clubs,
            receives_second=start.receives_second,
            running=start.running,
            play_clock=start.play_clock,
            up_next=start.up_next,
        )

    drawn = forecast(start.snapshot)
    if not others:
        return drawn
    return SplitForecast(
        tuple(
            Branch(
                one.playing,
                one.sitting,
                forecast(replace(start.snapshot, sides=one.value)),
            )
            for one in others
        ),
        drawn,
    )


class LiveWeek:
    """Follows the week for the queue, and plays it out when its turn comes.

    A state holds the moments to read the history at, so it settles on the same
    answer in another process.
    """

    def __init__(self, workers: Workers | None = None) -> None:
        self._workers = workers
        self.kind = week_runner.week_kind(self)
        self._installation: Installation | None = None
        self._seen = 0
        """The latest attempt looked at."""

        self._polled = 0
        """The poll the league was last brought up to, whatever came of it."""

        self._owed = False
        """Whether the last read of the league gave nothing, which leaves an older one
        in use."""

        self._week: _Week | None = None
        self._kept: tuple[tuple[int, int, int], KeptWeek[_Inputs]] | None = None
        self._drawn: _Week | None = None
        """The week the kept draws were last brought up to."""

        self._open: list[tuple[frozenset[GameDraws], Mapping[int, np.ndarray]]] = []
        """By block, the draws of the games where somebody is not locked, and what
        each team scores outside the games where everyone is."""

        self._plan: GameSeason | None = None
        """The lineups `_open` was played with."""

        self._means: dict[
            str, tuple[Any, dict[int, tuple[float, float]], dict[int, float]]
        ] = {}
        """By game, what its starters are expected to score, and again over the runs
        where each plays, with what those were taken from."""

        self._effects = PlayEffects()

    def version(self) -> str:
        return _version()

    def look(self) -> None:
        """Queue the week again where a poll was kept since the last look, or a
        game had a play, a changed stat, or a change of status. A clock that
        only ran down queues nothing."""
        installation = read_installation()
        if installation != self._installation:
            self._installation, self._week = installation, None
            self._effects = PlayEffects()
            self._seen = self._polled = 0
        with closing(open_history(readonly=True)) as history:
            latest = history.latest_attempt()
            polled = history.latest_attempt(but=LIVE)
            if latest is None or polled is None:
                return
            week = self._week
            attempt, owed = self._polled, self._owed
            if time.time() - polled.finished_at >= SETTLED:
                attempt = polled.attempt_id
            due = attempt != self._polled
            moved: set[int] = set()
            turned: AbstractSet[int] = frozenset()
            if week is not None and latest.attempt_id != self._seen:
                moved, turned = history.live_changes(
                    season=installation.season,
                    game_ids=week.league.games,
                    after=self._seen,
                    until=latest.attempt_id,
                )
            if week is not None and due:
                # A new Questionable tag can change a live forecast even
                # though it leaves the pregame projections and sits alone.
                playing = {
                    pid: game_id
                    for game_id, start in week.starts.items()
                    if start.start.snapshot.state is not None
                    and start.start.up_next != Next.NOTHING
                    for pid in start.start.snapshot.positions
                }
                if playing:
                    moved.update(
                        playing[change.player_id]
                        for change in history.player_changes(
                            season=installation.season,
                            player_ids=playing,
                            after=self._polled,
                            until=attempt,
                        )
                    )
            if due or moved or turned:
                league = None if week is None else week.league
                try:
                    if (
                        due
                        and league
                        and not turned
                        and self._stands(league, history, polled)
                    ):
                        league = replace(league, polled=polled, at=latest.finished_at)
                    elif due or turned:
                        # A kickoff locks its players.
                        found = _read_league(
                            history,
                            installation,
                            attempt=attempt,
                            at=latest.finished_at,
                        )
                        owed = found is None
                        league = found or league
                    if league is not None:
                        week = self._follow(history, league, moved | turned, latest)
                except _Refused as refused:
                    week = None
                    self._submit({}, installation, latest, refused.period, str(refused))
            # Last, so that a look that failed is made again.
            self._week, self._polled, self._seen = week, attempt, latest.attempt_id
            self._owed = owed

    @property
    def question(self) -> tuple[int, int, int] | None:
        """The season, league, and period queued last."""
        if self._week is None:
            return None
        state = self._week.state
        return state["season"], state["league"], self._week.league.period

    def _stands(self, league: _League, history: SqliteHistory, polled: Attempt) -> bool:
        """Whether reading the league as of this poll would give it as it is."""
        return (
            not self._owed
            and polled.finished_at - league.read.finished_at < STANDS
            and not history.kept_between(
                league.read.attempt_id, polled.attempt_id, but=UNUSED
            )
            and not scores_behind(history, league.installation, at=polled.attempt_id)
        )

    def _follow(
        self,
        history: SqliteHistory,
        league: _League,
        changed: AbstractSet[int],
        latest: Attempt,
    ) -> _Week:
        """Queue the week with each changed game as it stands now. A game in
        progress that did not change stays where it was, clock included, since
        moving it would have it drawn again. One yet to start is always read
        again, to notice a kickoff that ESPN's push never showed."""
        installation = league.installation
        starts = {}
        for game_id, game in league.games.items():
            was = None if self._week is None else self._week.starts.get(game_id)
            if was and (game_id in changed or was.start.snapshot.state is None):
                was = None
            if self._week and was and game == self._week.league.games[game_id]:
                starts[game_id] = was
                continue
            try:
                start = _start(
                    history,
                    game,
                    season=installation.season,
                    at=was.at if was else latest.finished_at,
                )
            except ValueError as reason:
                named = f"{league.name(game_id)}: {reason}"
                raise _Refused(league.period, named) from reason
            starts[game_id] = replace(start, held=was.held) if was else start
        state = {
            "season": installation.season,
            "league": installation.league_id,
            "team": installation.team_id,
            "attempt": league.polled.attempt_id,
            "at": league.at,
            "games": {str(game_id): one.at for game_id, one in starts.items()},
            "held": self._held(history, league, starts, latest),
        }
        if self._week is not None and self._week.state == state:
            return self._week
        self._submit(
            state,
            installation,
            latest,
            league.period,
            runs=self._enough(starts),
        )
        return _Week(state, league, starts)

    def _enough(self, starts: Mapping[int, _Start]) -> int:
        """How many runs a new state's first answer takes: fewer where some game has
        `WEEK_REFINED_RUNS` and no more than half changed since the week last drawn."""
        if self._kept is None or self._drawn is None:
            return week_runner.WEEK_RUNS
        kept = self._kept[1]
        before = self._drawn.starts
        changed = sum(
            game_id not in before or one.start != before[game_id].start
            for game_id, one in starts.items()
        )
        if max(
            kept.held().values()
        ) >= week_runner.WEEK_REFINED_RUNS and 2 * changed <= len(starts):
            return week_runner.WEEK_CHANGED_RUNS
        return week_runner.WEEK_RUNS

    def _held(
        self,
        history: SqliteHistory,
        league: _League,
        starts: Mapping[int, _Start],
        latest: Attempt,
    ) -> dict[str, str]:
        """Each game simulated from an earlier moment than it may have reached,
        and why."""
        at = latest.finished_at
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
        latest: Attempt,
        period: int,
        failure: str | None = None,
        *,
        runs: int = week_runner.WEEK_RUNS,
    ) -> None:
        week_runner.submit(
            self.kind,
            state,
            season=installation.season,
            league=installation.league_id,
            period=period,
            state_at=datetime.fromtimestamp(latest.finished_at, UTC),
            runs=runs,
            refined=week_runner.WEEK_MOST_RUNS,
            failure=failure,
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
            if league is None:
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

    def _draws(self, week: _Week, league: _League, seed: int) -> KeptWeek[_Inputs]:
        season = league.installation.season
        key = season, league.week, seed
        if self._kept is None or self._kept[0] != key:
            prepare = partial(_prepare, season, league.week)
            self._kept = (
                key,
                KeptWeek(
                    league.week, seed=seed, prepare=prepare, workers=self._workers
                ),
            )
            self._drawn = None
            self._open.clear()
            self._means.clear()
            self._effects = PlayEffects()
        kept = self._kept[1]
        if self._drawn is not week:
            games = {
                str(game_id): (
                    one.start,
                    league.clubs[game_id],
                    _other_sides(league.games[game_id]),
                )
                for game_id, one in week.starts.items()
            }
            kept.update(games, sits=league.sits, rules=league.plan.rules)
            self._drawn = week
        return kept

    def drawn(self, runs: int, *, deadline: float) -> Drawn | None:
        """The newest state with at least `runs` of every game, or nothing where
        there are more to draw."""
        if (week := self._week) is None:
            raise ValueError("this week's games cannot be simulated as they stand")
        league = week.for_draw()
        kept = self._draws(week, league, SEASON_SEED)
        kept.draw(0, runs, deadline=deadline)
        if min(kept.held().values()) < runs:
            return None
        return Drawn(league, kept, {"games": self._games(week), **self._rests_on(week)})

    def _rests_on(self, week: _Week) -> dict[str, Any]:
        league = week.league
        return {
            "polled_at": league.polled.finished_at,
            "held": week.state["held"],
            "uneven": [
                league.name(game_id)
                for game_id, game in league.games.items()
                if game.uneven and week.starts[game_id].start.up_next != Next.NOTHING
            ],
            "uncovered": [
                stat_name(stat) for stat in uncovered(league.plan.rules, SUPPLIED)
            ],
        }

    def _replay(
        self, league: _League, kept: KeptWeek[_Inputs], *, deadline: float
    ) -> bool:
        """Play the lineups out over the games that still have some to be set, for as
        many runs as all of those games have, or up to `WEEK_REFINED_RUNS`, as many as
        any of them has. Past `deadline` it stops, but only after those first runs and
        one block more. Returns whether it got through them all."""
        (week,) = league.plan.weeks
        if self._plan != league.plan:
            self._open.clear()
            # Kept where it is equal, for the choices already worked out with it.
            self._plan = league.plan
        plan = self._plan
        held = kept.held()
        still = _unlocked(week, kept.filled(0, held))
        runs = [held[key] for key in still] or [BLOCK]
        first = min(max(runs), week_runner.WEEK_REFINED_RUNS)
        blocks = -(-max(min(runs), first) // BLOCK)
        del self._open[blocks:]
        more = False
        for index in range(blocks):
            drawn = kept.filled(index, held)
            source = frozenset(drawn[key] for key in still)
            if index < len(self._open) and self._open[index][0] == source:
                continue
            if index * BLOCK >= first:
                if more and time.monotonic() >= deadline:
                    del self._open[index:]
                    return False
                more = True
            block = kept.scored(index, held)
            points = block.replay(plan).points
            rest = {team: points[league.period, team] for team in week.rosters}
            for team, player in _seated(week):
                for game in drawn.values():
                    if game not in source and player in game.positions:
                        rest[team] = rest[team] - block.points[game][player]
            # Subtracting leaves roundoff that depends on the other games' draws.
            rest = {team: values.round(10) for team, values in rest.items()}
            self._open[index : index + 1] = [(source, rest)]
        return True

    def _expected(
        self, league: _League, kept: KeptWeek[_Inputs], games: Mapping[str, GameDraws]
    ) -> dict[str, dict[int, tuple[float, float]]]:
        """By game, what each starter scores on average, and the variance of that from
        its runs. At most `play_effects.KEPT` of them are used."""
        starting = {one for starters in league.starters.values() for one in starters}
        held = kept.held()
        for key, game in games.items():
            players = frozenset(starting & game.positions.keys())
            blocks = min(held[key], play_effects.KEPT) // BLOCK
            source = game, blocks, players, league.plan.rules
            was = self._means.get(key)
            if was and was[0][0] is game and was[0][1:] == source[1:]:
                continue
            scores = kept.scores(key)[:blocks]
            means, playing = {}, {}
            for player in players:
                scored = np.concatenate([block[player] for block in scores])
                variance = float(scored.var()) / len(scored)
                means[player] = float(scored.mean()), variance
                playing[player] = means[player][0]
                if not (sits := game.chances.get(player)):
                    continue
                if sits >= ALL_BUT_OUT:
                    playing[player] = 0.0
                    continue
                absent = np.concatenate(
                    [
                        kept.filled(index, {key: held[key]})[key].absent[player]
                        for index in range(blocks)
                    ]
                )
                playing[player] = float(scored[~absent].mean())
            self._means[key] = source, means, playing
        # A game can stop being one that can be simulated.
        self._means = {key: self._means[key] for key in games}
        return {key: means for key, (_, means, _) in self._means.items()}

    def _matchups(
        self, stood: _Week, league: _League, kept: KeptWeek[_Inputs]
    ) -> tuple[list[dict[str, Any]], dict[int, dict[int, float]], Counted]:
        """Each matchup's odds and its teams' average scores, home first, how far each
        game can still move them, and what they were counted from. Scores come in two
        parts: what the games where everyone is locked add, and the rest. Only the rest
        needs lineups set, so it is kept through a play in one of those games."""
        (week,) = league.plan.weeks
        held = kept.held()
        games = kept.filled(0, held)
        still = _unlocked(week, games)
        parts: dict[int, list[np.ndarray]] = {team: [] for team in week.rosters}
        added: dict[str, dict[int, np.ndarray]] = {}
        for key in games.keys() - set(still):
            blocks = kept.scores(key)
            adds = added[key] = {}
            for team, player in _seated(week):
                if player in games[key].positions:
                    scored = np.concatenate([block[player] for block in blocks])
                    adds[team] = adds.get(team, 0.0) + scored[: play_effects.KEPT]
                    # A game that is over says the same in every run.
                    parts[team].append(scored if np.ptp(scored) else scored[:1])
        runs = max((len(one) for found in parts.values() for one in found), default=1)
        locked = {
            team: sum((repeated(one, runs) for one in found), np.zeros(runs))
            for team, found in parts.items()
        }
        rest = [part for _, part in self._open]
        margins = {
            home: np.concatenate([block[home] - block[away] for block in rest])
            for home, away in league.matchups
        }
        rules = league.plan.rules
        means = self._expected(league, kept, games)
        counted = Counted(
            games={
                int(key): play_effects.Game(
                    start=stood.starts[int(key)].start,
                    given=(
                        league.games[int(key)],
                        rules,
                        [
                            one
                            for one in _seated(week)
                            if one[1] in games[key].positions
                        ],
                        {p: stood.league.sits.get(p) for p in games[key].positions},
                    ),
                    margins={
                        home: adds.get(home, np.zeros(1)) - adds.get(away, np.zeros(1))
                        for home, away in league.matchups
                        if home in adds or away in adds
                    },
                    runs=held[key],
                    points=means[key],
                )
                for key, adds in added.items()
            },
            rest={
                # A slice alone would hold every run in memory.
                home: found[: play_effects.KEPT].copy()
                for home, found in margins.items()
            },
            rest_runs=min(
                (held[key] for key in still), default=week_runner.WEEK_MOST_RUNS
            ),
            ties={
                home: tie_share(league.plan.season, league.period, home, away)
                for home, away in league.matchups
            },
        )
        swings = {
            home: play_effects.swings(counted, home) for home, _ in league.matchups
        }
        found = [
            {
                "home": home,
                "projected": [
                    round(
                        float(
                            np.mean([block[team] for block in rest])
                            + locked[team].mean()
                        ),
                        2,
                    )
                    for team in (home, away)
                ],
                **_odds(margins[home], locked[home] - locked[away], counted.ties[home]),
                "error": round(swings[home][0], 4),
            }
            for home, away in league.matchups
        ]
        moves = {
            home: {game_id: round(by, 4) for game_id, by in found_.items()}
            for home, (_, found_) in swings.items()
        }
        return found, moves, counted

    @staticmethod
    def _scored(week: _Week) -> dict[int, float]:
        """What each player has scored in the games that have kicked off."""
        scored: dict[int, float] = {}
        for one in week.starts.values():
            snapshot = one.start.snapshot
            if snapshot.state is not None:
                scored |= points_so_far(
                    snapshot.recorded, snapshot.positions, week.league.plan.rules
                )
        return scored

    @staticmethod
    def _points(week: _Week, scored: Mapping[int, float]) -> dict[int, float]:
        """What each team has scored in the matchup period."""
        league, plan = week.league, week.league.plan
        return {
            team: round(
                plan.scored.get((league.period, team), 0.0)
                + sum(scored.get(player, 0.0) for player in starters),
                2,
            )
            for team, starters in league.starters.items()
            if team not in league.unplayed
        }

    def _lineup(
        self,
        week: _Week,
        drawn: _League,
        lineup: Sequence[tuple[int, int, str]],
        scored: Mapping[int, float],
    ) -> list[dict[str, Any]]:
        """Each starter's points and what he is expected to end with. Until his game
        kicks off that is over the runs where he plays, beside the chance he does."""
        found = []
        for player, slot, name in lineup:
            one: dict[str, Any] = {
                "id": player,
                "slot": slot,
                "name": name,
                "game": None,
                "points": round(scored.get(player, 0.0), 2),
                "expected": None,
                "plays": None,
                "projected": None,
                "tag": None,
                "injury": None,
            }
            for key, (_, means, playing) in self._means.items():
                if player not in means:
                    continue
                one["game"] = int(key)
                one["plays"] = round(1 - drawn.sits.get(player, 0.0), 2)
                waiting = week.starts[int(key)].start.snapshot.state is None
                mean = playing[player] if waiting else means[player][0]
                one["expected"] = round(mean, 2)
            if player in week.league.projected:
                one["projected"] = round(week.league.projected[player], 2)
            if player in week.league.tags:
                one["tag"], one["injury"] = week.league.tags[player]
            found.append(one)
        return found

    def _games(self, week: _Week) -> list[dict[str, Any]]:
        """Each game in progress as it is counted here, with the fantasy teams that
        start somebody in it and what its last play did."""
        games = []
        for game_id, one in week.starts.items():
            snapshot = one.start.snapshot
            if snapshot.state is None or one.start.up_next == Next.NOTHING:
                continue
            state = snapshot.state
            games.append(
                {
                    **self._game(week.league, game_id),
                    "score": snapshot.score,
                    "clock": one.start.clock,
                    "next": self._next(one.start),
                    # Who has the ball, 0 for the home side, and where.
                    "ball": snapshot.offense,
                    "down": state.down,
                    "distance": state.distance,
                    "yardline": state.yardline,
                    **self._last(one.start, game_id),
                }
            )
        return games

    def _rest(self, week: _Week) -> list[dict[str, Any]]:
        """The games yet to start and those that are over."""
        rest = []
        for game_id, one in week.starts.items():
            start = one.start
            over = start.up_next == Next.NOTHING
            if start.snapshot.state is not None and not over:
                continue
            rest.append(
                {
                    **self._game(week.league, game_id),
                    "over": over,
                    "score": start.snapshot.score,
                    **(self._last(start, game_id) if over and start.plays else {}),
                }
            )
        return rest

    def _game(self, league: _League, game_id: int) -> dict[str, Any]:
        home, away = league.clubs[game_id]
        kickoff = league.games[game_id].game.kickoff
        return {
            "id": game_id,
            "home": home,
            "away": away,
            "kickoff": None if kickoff is None else kickoff.timestamp(),
        }

    @staticmethod
    def _next(start: LiveStart) -> str:
        # The free kick after a safety is modeled as a first down.
        assert start.latest is not None
        if start.latest["type"]["id"] == SAFETY:
            return Next.KICKOFF.name
        return start.up_next.name

    def _last(self, start: LiveStart, game_id: int) -> dict[str, Any]:
        """A game's last play and what it did."""
        latest = start.latest
        assert latest is not None
        return {
            "last_play": start.last_play,
            "said": describe(latest),
            "who": sorted({one["athlete"] for one in latest.get("participants", ())}),
            "play": start.plays[-1],
            "before": start.plays[-2] if len(start.plays) > 1 else None,
            "played_at": start.clock,
            **self._effects.of(game_id),
        }

    @staticmethod
    def _starting(league: _League, game_id: int) -> list[int]:
        """The fantasy teams that start somebody in a game."""
        playing = league.games[game_id].positions.keys()
        return [
            team
            for team, starters in league.starters.items()
            if playing & set(starters)
        ]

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
        """Draws from the first run whatever `done` is, since a restart loses the
        draws it counts. Nothing is left for the next slice, since they are kept."""
        week = self._read(state)
        league = week.for_draw()
        kept = self._draws(week, league, seed)
        kept.draw(0, min(runs, week_runner.WEEK_REFINED_RUNS), deadline=deadline)
        ready = min(kept.held().values())
        if ready < week_runner.WEEK_REFINED_RUNS:
            if ready <= done:
                return done, None, None
            self._replay(league, kept, deadline=deadline)
        else:
            whole = self._replay(league, kept, deadline=deadline)
            if whole:
                kept.extend(runs, deadline=deadline)
                whole = self._replay(league, kept, deadline=deadline)
            held = kept.held().values()
            ready = sum(held) // len(held)
            if not whole or min(held) < week_runner.WEEK_MOST_RUNS:
                # The last answer has to count every run of every game.
                ready = min(ready, week_runner.WEEK_MOST_RUNS - 1)
            if ready < min(done + STEP, runs):
                return done, None, None
        matchups, swings, counted = self._matchups(week, league, kept)
        # Until its first target an answer is not shown. The last target is only
        # asked for once an earlier one was met.
        if ready >= runs or runs >= week_runner.WEEK_MOST_RUNS:
            self._effects.show(counted)
        scored = self._scored(week)
        return (
            ready,
            None,
            {
                "matchups": matchups,
                "points": self._points(week, scored),
                "games": self._games(week),
                "rest": self._rest(week),
                "swings": swings,
                "lineups": {
                    team: self._lineup(week, league, lineup, scored)
                    for team, lineup in week.league.lineups.items()
                },
                "counted": [
                    {
                        "id": game_id,
                        "at": one.at,
                        "teams": self._starting(week.league, game_id),
                    }
                    for game_id, one in week.starts.items()
                    if one.start.up_next != Next.NOTHING
                ],
                "unplayed": league.unplayed,
                **self._rests_on(week),
            },
        )
