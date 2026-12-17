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
from datetime import datetime, timedelta
from typing import Literal

from espn_fantasy import (
    NFL_SCHEDULE_MAX_AGE,
    NflGame,
    NflSeasonSchedule,
    TemplatePlayer,
    read_template_season,
)
from espn_fantasy.game_summaries import GameSummary, read_game_summary, read_scoreboard
from espn_fantasy.transport import EspnHttpClient, EspnTransportError
from fantasy_engine.coming_projections import Coming, coming_lines, readable
from fantasy_engine.projection_chain import Chain, anchor_at
from fantasy_engine.projection_model import (
    DST,
    QB,
    K,
    Season,
    SeasonFile,
    State,
    Team,
    dst_points,
    kicker_points,
    skill_points,
)
from fantasy_engine.projection_steps import OVER, Ratings
from fantasy_engine.projection_update import Game, Kick, Passing, Stats
from fantasy_engine.promoted_line import CARRIES, FUMBLES, RECEPTIONS
from fantasy_state import SqliteHistory

type Freshness = Literal["fresh", "stale", "unknown"]
"""Whether ESPN's projection has taken in every game already played that it
depends on: `stale` while ESPN still owes it a step of its update, `unknown`
where the history cannot tell or nothing could be read."""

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


def over(nfl: NflSeasonSchedule, now: float) -> list[tuple[NflGame, float]]:
    """Each game over by `now`, once, with its kickoff."""
    found: dict[int, tuple[NflGame, float]] = {}
    for g in nfl.games.values():
        if g.kickoff is not None and g.kickoff.timestamp() + OVER <= now:
            found[g.game_id] = (g, g.kickoff.timestamp())
    return list(found.values())


def taken_in(coming: Coming, nfl: NflSeasonSchedule, now: float) -> bool:
    """Whether every club's update for the week `coming` takes in had landed
    once all its games were over, with no game ended since: until one ends,
    nothing it says can change."""
    return (
        max((g.scoring_period for g, _ in over(nfl, now)), default=None) == coming.week
        and set(coming.pending)
        == {club for club, week in nfl.games if week == coming.week}
        and all(
            steps is not None and not steps.to_come for steps in coming.pending.values()
        )
    )


def _fresh(team: int) -> Freshness:
    return "fresh"


def worst(verdicts: Iterable[Freshness]) -> Freshness:
    found = set(verdicts)
    return "stale" if "stale" in found else "unknown" if "unknown" in found else "fresh"


type _State = Literal["fresh", "to come", "in play", "unknown"]


def _states(
    coming: Coming | None, nfl: NflSeasonSchedule, now: datetime
) -> tuple[int, Callable[[int, int], set[_State]]] | None:
    """The played week, and for a later week and a player's club, the state of
    every game whose clubs' lines his projection for that week reads: his
    club's and that week's opponent's."""
    played = played_week(nfl, now)
    if played is None:
        return None

    def club(team: int) -> _State:
        game = nfl.team_week(team, played).game
        if game is None or game.kickoff is None or game.kickoff > now:
            return "fresh"
        if game.kickoff.timestamp() + OVER > now.timestamp():
            return "in play"
        if coming is None:
            return "unknown"
        # Unknown where the game ended after the history's latest read.
        steps = coming.pending.get(team) if coming.week == played else None
        if steps is None:
            return "unknown"
        return "to come" if steps.to_come else "fresh"

    def with_opponent(team: int) -> list[int]:
        game = nfl.team_week(team, played).game
        return [team] if game is None else [team, game.opponent_of(team)]

    def states(week: int, team: int) -> set[_State]:
        clubs = with_opponent(team)
        game = nfl.team_week(team, week).game
        if game is not None:
            clubs += with_opponent(game.opponent_of(team))
        return {club(c) for c in clubs}

    return played, states


def freshness_of(
    coming: Coming | None, nfl: NflSeasonSchedule, now: datetime
) -> Callable[[int], FreshnessOf]:
    """For each week, whether a player's projection for it has taken in every
    game already played that it depends on. A week's own projection is the one
    in force before its games, so only a week after the played one can be
    stale: from the kickoff of his club's game or that week's opponent's until
    ESPN has run every step of its update for it."""
    found = _states(coming, nfl, now)
    if found is None:
        return lambda week: _fresh
    played, states = found

    def in_week(week: int) -> FreshnessOf:
        def of(team: int) -> Freshness:
            seen = states(week, team)
            if seen & {"to come", "in play"}:
                return "stale"
            return "unknown" if "unknown" in seen else "fresh"

        return of

    return lambda week: in_week(week) if week > played else _fresh


def predicted_whole(
    coming: Coming | None, nfl: NflSeasonSchedule, now: datetime
) -> Callable[[int], Callable[[int], bool]]:
    """For a week and a player's club, whether the coming line holds every game
    his projection reads: none of them still in play or unknown."""
    found = _states(coming, nfl, now)
    if found is None:
        return lambda week: lambda team: True
    _, states = found
    return lambda week: lambda team: states(week, team) <= {"fresh", "to come"}


def over_weeks(
    fresh: Callable[[int], FreshnessOf], weeks: Iterable[int]
) -> FreshnessOf:
    """A projection's freshness over several weeks: stale if any is."""
    covered = list(weeks)
    return lambda team: worst(fresh(week)(team) for week in covered)


type Moment = tuple[int, float]
"""A played week, and a time the lines after it were read back at."""


KEPT_MOMENTS = 48
"""Moments whose ratings are kept: more than the passes found within
`REWRITES_SINCE`."""


class Recent(MutableMapping[Moment, Ratings | None]):
    """Ratings read back at the latest moments asked about, the oldest let go:
    each call of `coming_projections` reads the same few passes again."""

    def __init__(self) -> None:
        self._held: OrderedDict[Moment, Ratings | None] = OrderedDict()

    def __getitem__(self, at: Moment) -> Ratings | None:
        self._held.move_to_end(at)
        return self._held[at]

    def __setitem__(self, at: Moment, ratings: Ratings | None) -> None:
        self._held[at] = ratings
        self._held.move_to_end(at)
        while len(self._held) > KEPT_MOMENTS:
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
"""How far back the history is read for ESPN's passes, from now or from the
moment the chain anchors at if that is earlier: past the last one that
re-rated the league before the played week's games."""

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
    kept: MutableMapping[Moment, Ratings | None],
    chain: Chain,
) -> Coming | None:
    """What ESPN can be expected to publish once it has taken in every game
    over by `now`, the time of the history's latest read, or nothing before
    any game of the season is over or where its lines do not read back into
    the model. Too near the season's end to read the model's inputs back from
    its lines, it holds only the steps still to come."""
    ended = over(nfl, now)
    if not ended:
        return None
    week = max(g.scoring_period for g, _ in ended)
    template, neutral = await asyncio.gather(
        read_template_season(http, season=season, max_age=PLAYED_MAX_AGE),
        _neutral_sites(http, season, sorted({w for _, w in nfl.games})),
    )
    model_season = Season(_season_file(season, nfl, template.players, neutral))
    quarterbacks = {
        p for p, player in template.players.items() if player.position_id == QB
    }
    summaries = await asyncio.gather(
        *(
            _summary(http, g.game_id, quarterbacks, settled=g.scoring_period < week)
            for g, _ in ended
        )
    )
    games: dict[int, dict[int, Game]] = {}
    passing: dict[tuple[int, int], Passing] = {}
    for (g, kickoff), summary in zip(ended, summaries, strict=True):
        # A side with no drives leaves the summary short of a whole game.
        if summary is None or any(side.drives <= 0 for side in summary.clubs.values()):
            continue
        for club, side in summary.clubs.items():
            games.setdefault(club, {})[g.scoring_period] = Game(
                week=g.scoring_period,
                opponent=side.opponent,
                over_at=kickoff + OVER,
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
                field_goal_attempts=side.field_goal_attempts,
                field_goals=tuple(
                    Kick(k.kicker, k.distance, k.made) for k in side.field_goals
                ),
            )
        for player, counts in summary.passers.items():
            passing[(player, g.scoring_period)] = Passing(
                attempts=counts.attempts,
                completions=counts.completions,
                dropbacks=counts.dropbacks,
                scrambles=counts.scrambles,
                targets=counts.targets,
            )
    results = {
        key: (line.pro_team_id, dict(line.components))
        for key, line in template.results.items()
        if key[1] <= week and line.pro_team_id
    }
    # The pregame projections and the fumbles serve only the estimate.
    estimating = readable(model_season, week)
    # Each player's projection for the played week as it stood at his club's
    # kickoff, which the history keeps: ESPN's stored projection for the week
    # is the one it last wrote, often after kickoff.
    kickoffs: dict[float, set[int]] = {}
    for g, kickoff in ended:
        if estimating and g.scoring_period == week:
            kickoffs.setdefault(kickoff, set()).update((g.home_team_id, g.away_team_id))
    pregame: dict[int, tuple[int, Stats]] = {}
    for kickoff, clubs in kickoffs.items():
        for (player, _), line in history.weekly_lines(
            season=season, at=kickoff, weeks=range(week, week + 1)
        ).items():
            if line.pro_team_id in clubs:
                pregame[player] = (
                    line.pro_team_id,
                    {s: float(v) for s, v in line.stats.items()},
                )
    fumbles = await _fumble_history(http, season) if estimating else {}

    anchor = anchor_at(model_season)
    since = (now if anchor is None else min(now, anchor)) - REWRITES_SINCE

    def state_at(at: float, weeks: range) -> State | None:
        lines = history.weekly_lines(season=season, at=at, weeks=weeks)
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

    return coming_lines(
        model_season,
        week,
        now,
        history.weekly_rewrites(season=season, since=since, until=now),
        state_at,
        games=games,
        passing=passing,
        results=results,
        pregame=pregame,
        fumble_history=fumbles,
        kept=kept,
        chain=chain,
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
                http,
                season=season,
                season_type=2,
                week=w,
                max_age=NFL_SCHEDULE_MAX_AGE,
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
            mine[0] += line.components.get(CARRIES, 0.0) + line.components.get(
                RECEPTIONS, 0.0
            )
            mine[1] += line.components.get(FUMBLES, 0.0)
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
    playoffs = await asyncio.gather(
        *(_summary(http, game, (), settled=True) for game in finals)
    )
    for summary in playoffs:
        if summary is None:
            continue
        for player, touched in summary.touches.items():
            mine = counts.setdefault(player, [0.0, 0.0])
            mine[0] += touched.carries + touched.receptions
            mine[1] += touched.fumbles
    return {player: (c[0], c[1]) for player, c in counts.items()}
