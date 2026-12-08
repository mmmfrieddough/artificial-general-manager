"""ESPN's coming projections, assembled from the projection history and what
ESPN serves without a login: the season's stored lines, each game's summary,
and the scoreboards."""

import asyncio
import math
from collections import OrderedDict
from collections.abc import (
    Callable,
    Collection,
    Iterable,
    Iterator,
    Mapping,
    MutableMapping,
)
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Literal

from espn_fantasy import (
    NflSeasonSchedule,
    StoredLine,
    TemplatePlayer,
    read_template_season,
)
from espn_fantasy.game_summaries import GameSummary, read_game_summary, read_scoreboard
from espn_fantasy.transport import EspnHttpClient, EspnTransportError
from fantasy_engine.coming_projections import Coming, coming_lines
from fantasy_engine.projection_model import (
    DST,
    Inversion,
    K,
    Season,
    SeasonFile,
    State,
    Team,
    dst_points,
    kicker_points,
    skill_points,
)
from fantasy_engine.projection_steps import OVER, Change
from fantasy_engine.projection_update import Game, Passing, Pending, Stats
from fantasy_state import SqliteHistory

type Freshness = Literal[
    "not played", "stale", "likely stale", "settled", "unclear", "unchecked"
]
"""Whether a projection has taken in its player's latest game: `not played`
before his club's game, `stale` while it is in play, `likely stale` while a
step of ESPN's update for it is still to come, `unclear` where the history
cannot tell, `unchecked` where nothing could be read."""

type FreshnessOf = Callable[[int], Freshness]
"""A projection's freshness from its player's NFL team."""


def played_week(nfl: NflSeasonSchedule, now: datetime) -> int | None:
    """The latest week with a game already kicked off."""
    return max(
        (
            g.scoring_period
            for g in nfl.games.values()
            if g.kickoff is not None and g.kickoff <= now
        ),
        default=None,
    )


def to_come(steps: Pending) -> bool:
    return steps.shares or steps.rates or steps.typed_level or steps.typed_defence


def settled(coming: Coming, nfl: NflSeasonSchedule, now: float) -> bool:
    """Whether every club's update for the week `coming` takes in had landed
    once all its games were over, with no game ended since: until one ends,
    nothing it says can change."""
    over = [
        g
        for g in nfl.games.values()
        if g.kickoff is not None and g.kickoff.timestamp() + OVER <= now
    ]
    return (
        max((g.scoring_period for g in over), default=None) == coming.week
        and set(coming.pending)
        == {club for club, week in nfl.games if week == coming.week}
        and all(
            steps is not None and not to_come(steps)
            for steps in coming.pending.values()
        )
    )


def freshness_of(
    coming: Coming | None, nfl: NflSeasonSchedule, played: int, now: datetime
) -> FreshnessOf:
    """Each club's verdict on its game in the played week. A club without one
    last played the week before, which settled first."""

    def of(team: int) -> Freshness:
        game = nfl.team_week(team, played).game
        if game is None:
            return "settled"
        if game.kickoff is None or game.kickoff > now:
            return "not played"
        if game.kickoff.timestamp() + OVER > now.timestamp():
            return "stale"
        if coming is None:
            return "unchecked"
        # Nothing where the game ended after the history's latest read.
        steps = coming.pending.get(team) if coming.week == played else None
        if steps is None:
            return "unclear"
        return "likely stale" if to_come(steps) else "settled"

    return of


type Moment = tuple[int, float]
"""A played week, and a time the lines after it were read back at."""


class Recent(MutableMapping[Moment, Inversion | None]):
    """The inputs read back at the latest moments asked about, the oldest let
    go: the gate reads the same few passes over and over, and each read of the
    history's latest lines is asked about once."""

    def __init__(self, capacity: int = 48) -> None:
        self._held: OrderedDict[Moment, Inversion | None] = OrderedDict()
        self._capacity = capacity

    def __getitem__(self, at: Moment) -> Inversion | None:
        self._held.move_to_end(at)
        return self._held[at]

    def __setitem__(self, at: Moment, inputs: Inversion | None) -> None:
        self._held[at] = inputs
        self._held.move_to_end(at)
        while len(self._held) > self._capacity:
            self._held.popitem(last=False)

    def __delitem__(self, at: Moment) -> None:
        del self._held[at]

    def __iter__(self) -> Iterator[Moment]:
        return iter(self._held)

    def __len__(self) -> int:
        return len(self._held)


FUMBLE_SEASONS = 4
"""Seasons before this one whose fumbles ESPN's fumble rate weighs. One season
showed four, and whether the window rolls forward or stays where it began is
unknown until a later season shows it."""

PLAYOFF_ROUNDS = (1, 2, 3, 5)
"""The playoff rounds' weeks on the scoreboard: the wild-card round to the
conference finals, then the final. Week 4 is the all-star game."""

REWRITES_SINCE = 10 * 86400.0
"""How far back the history is read for ESPN's passes: past the last one that
re-rated the league before the played week's games."""

SCHEDULE_MAX_AGE = 6 * 3600.0
PLAYED_MAX_AGE = 900.0
"""A finished game's summary and the season's results move for a while after
the final whistle, as ESPN revises its record."""

SETTLED_MAX_AGE = math.inf
"""An earlier week's game summaries and an earlier season's lines, which ESPN
has stopped revising: read again only once the cache lets them go."""


async def coming_projections(
    http: EspnHttpClient,
    history: SqliteHistory,
    *,
    season: int,
    nfl: NflSeasonSchedule,
    now: float,
    inversions: MutableMapping[tuple[int, float], Inversion | None],
) -> Coming | None:
    """What ESPN can be expected to publish once it has taken in every game
    over by `now`, the time of the history's latest read, or nothing before
    any game of the season is over or where its lines do not read back into
    the model."""
    kicked = [
        g
        for g in nfl.games.values()
        if g.kickoff is not None and g.kickoff.timestamp() + OVER <= now
    ]
    if not kicked:
        return None
    week = max(g.scoring_period for g in kicked)
    template, neutral = await asyncio.gather(
        read_template_season(http, season=season, max_age=PLAYED_MAX_AGE),
        _neutral_sites(http, season, sorted({w for _, w in nfl.games})),
    )
    positions = {p: player.position_id or 0 for p, player in template.players.items()}
    model_season = Season(_season_file(season, nfl, template.players, neutral))
    quarterbacks = {p for p, position in positions.items() if position == 1}
    played = list({g.game_id: g for g in kicked}.values())
    summaries = await asyncio.gather(
        *(
            _summary(http, g.game_id, quarterbacks, settled=g.scoring_period < week)
            for g in played
        )
    )
    over = {
        g.game_id: g.kickoff.timestamp() + OVER for g in kicked if g.kickoff is not None
    }
    week_of = {g.game_id: g.scoring_period for g in kicked}
    games: dict[int, dict[int, Game]] = {}
    passing: dict[tuple[int, int], Passing] = {}
    unread: set[int] = set()
    for g, summary in zip(played, summaries, strict=True):
        if summary is None:
            unread.update((g.home_team_id, g.away_team_id))
            continue
        played_week = week_of[summary.game_id]
        for club, side in summary.clubs.items():
            games.setdefault(club, {})[played_week] = Game(
                week=played_week,
                opponent=side.opponent,
                over_at=over[summary.game_id],
                drives=side.drives,
                passing_tds=side.passing_tds,
                rushing_tds=side.rushing_tds,
                other_tds=side.other_tds,
                two_point_tries=side.two_point_tries,
                attempts=side.attempts,
                completions=side.completions,
                carries=side.carries,
                passing_yards=side.passing_yards,
                rushing_yards=side.rushing_yards,
                interceptions=side.interceptions,
                scrimmage_plays=side.scrimmage_plays,
            )
        for player, counts in summary.passers.items():
            passing[(player, played_week)] = Passing(
                attempts=counts.attempts,
                completions=counts.completions,
                dropbacks=counts.dropbacks,
                scrambles=counts.scrambles,
                targets=counts.targets,
            )
    results = {
        key: _line(stored)
        for key, stored in template.results.items()
        if key[1] <= week and stored.pro_team_id
    }
    # Each player's projection for the played week as it stood at his club's
    # kickoff, which the history keeps: ESPN's stored projection for the week
    # is the one it last wrote, often after kickoff.
    kickoffs: dict[float, set[int]] = {}
    for g in kicked:
        if g.scoring_period == week and g.kickoff is not None:
            kickoffs.setdefault(g.kickoff.timestamp(), set()).update(
                (g.home_team_id, g.away_team_id)
            )
    pregame: dict[int, tuple[int, Stats]] = {}
    for kickoff, clubs in kickoffs.items():
        for (player, w), line in history.weekly_lines(
            season=season, at=kickoff, after_week=week - 1
        ).items():
            if w == week and line.pro_team_id in clubs:
                pregame[player] = (
                    line.pro_team_id,
                    {s: float(v) for s, v in line.stats.items()},
                )
    fumbles = await _fumble_history(http, season)
    rewrites = [
        Change(r.player_id, r.week, r.seen_at)
        for r in history.weekly_rewrites(
            season=season, since=now - REWRITES_SINCE, until=now
        )
    ]

    def state_at(at: float) -> State | None:
        lines = history.weekly_lines(season=season, at=at, after_week=week)
        if not lines:
            return None
        state: State = {}
        for (player, w), line in lines.items():
            stats = {stat: float(value) for stat, value in line.stats.items()}
            position = model_season.pos(player)
            scorer = (
                dst_points
                if position == DST
                else kicker_points
                if position == K
                else skill_points
            )
            state[(player, w)] = (scorer(stats), line.pro_team_id, stats, line.seen_at)
        return state

    coming = coming_lines(
        model_season,
        week,
        now,
        rewrites,
        state_at,
        games=games,
        passing=passing,
        results=results,
        pregame=pregame,
        fumble_history=fumbles,
        inversions=inversions,
    )
    if coming is None or not unread:
        return coming
    # A club missing a game has steps the arithmetic cannot run.
    return replace(
        coming,
        pending={
            club: None if club in unread else steps
            for club, steps in coming.pending.items()
        },
    )


async def _summary(
    http: EspnHttpClient, game_id: int, quarterbacks: Collection[int], *, settled: bool
) -> GameSummary | None:
    """A game's summary, or nothing where ESPN will not serve one that reads.
    One from a settled week is kept for good once it shows the game final."""
    try:
        if settled:
            kept = await read_game_summary(
                http, game_id, quarterbacks, max_age=SETTLED_MAX_AGE
            )
            if kept.final:
                return kept
        return await read_game_summary(
            http, game_id, quarterbacks, max_age=PLAYED_MAX_AGE
        )
    except EspnTransportError:
        return None


def _line(stored: StoredLine) -> tuple[int, Stats]:
    return int(stored.pro_team_id or 0), {
        int(stat): float(value) for stat, value in stored.stats.items()
    }


def _season_file(
    season: int,
    nfl: NflSeasonSchedule,
    players: Mapping[int, TemplatePlayer],
    neutral: Collection[int],
) -> SeasonFile:
    """The model's season: its clubs' games week by week, and each player's
    position."""
    teams: dict[str, Team] = {}
    by_week: dict[int, list[datetime]] = {}
    for game in nfl.games.values():
        if game.kickoff is not None:
            by_week.setdefault(game.scoring_period, []).append(game.kickoff)
    # The model places a game by its week alone, so a kickoff not yet set goes
    # in at its week's middle one, or a whole number of weeks after the last
    # week with any set.
    middle = {week: sorted(kicks)[len(kicks) // 2] for week, kicks in by_week.items()}
    for (club, week), game in nfl.games.items():
        kickoff = game.kickoff
        if kickoff is None:
            earlier = [w for w in middle if w <= week]
            if not earlier:
                continue
            kickoff = middle[max(earlier)] + timedelta(weeks=week - max(earlier))
        team = teams.setdefault(
            str(club),
            {
                "abbrev": nfl.teams[club].abbrev if club in nfl.teams else str(club),
                "games": {},
            },
        )
        team["games"].setdefault(str(week), []).append(
            (
                kickoff.timestamp() * 1000.0,
                game.home_team_id,
                game.away_team_id,
                game.game_id in neutral,
            )
        )
    roster: dict[str, tuple[str, int]] = {}
    for player, details in players.items():
        if details.position_id:
            roster[str(player)] = (details.name or str(player), details.position_id)
    return {"season": season, "players": roster, "rows": [], "teams": teams}


async def _neutral_sites(
    http: EspnHttpClient, season: int, weeks: Iterable[int]
) -> set[int]:
    boards = await asyncio.gather(
        *(
            read_scoreboard(
                http, season=season, season_type=2, week=w, max_age=SCHEDULE_MAX_AGE
            )
            for w in weeks
        )
    )
    return {game.game_id for board in boards for game in board if game.neutral_site}


async def _fumble_history(
    http: EspnHttpClient, season: int
) -> dict[int, tuple[float, float]]:
    """Each player's touches and fumbles over the window's earlier seasons,
    playoffs included: the regular season from ESPN's stored totals, the
    playoffs from each game's box score."""
    years = range(season - FUMBLE_SEASONS, season)
    seasons = await asyncio.gather(
        *(read_template_season(http, season=y, max_age=SETTLED_MAX_AGE) for y in years)
    )
    counts: dict[int, list[float]] = {}
    for stored in seasons:
        for player, line in stored.totals.items():
            mine = counts.setdefault(player, [0.0, 0.0])
            mine[0] += float(line.stats.get("23", 0.0)) + float(
                line.stats.get("53", 0.0)
            )
            mine[1] += float(line.stats.get("68", 0.0))
    boards = await asyncio.gather(
        *(
            read_scoreboard(
                http, season=y, season_type=3, week=r, max_age=SETTLED_MAX_AGE
            )
            for y in years
            for r in PLAYOFF_ROUNDS
        )
    )
    finals = sorted({g.game_id for board in boards for g in board if g.final})
    playoffs: list[GameSummary] = await asyncio.gather(
        *(read_game_summary(http, game, (), max_age=SETTLED_MAX_AGE) for game in finals)
    )
    for summary in playoffs:
        for player, touched in summary.touches.items():
            mine = counts.setdefault(player, [0.0, 0.0])
            mine[0] += touched.carries + touched.receptions
            mine[1] += touched.fumbles
    return {player: (c[0], c[1]) for player, c in counts.items()}
