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
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Literal

from espn_fantasy import (
    NFL_SCHEDULE_MAX_AGE,
    NflSeasonSchedule,
    TemplatePlayer,
    read_template_season,
)
from espn_fantasy.game_summaries import GameSummary, read_game_summary, read_scoreboard
from espn_fantasy.transport import EspnHttpClient, EspnTransportError
from fantasy_engine.coming_projections import Coming, coming_lines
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
from fantasy_engine.projection_steps import Ratings
from fantasy_engine.projection_update import Game, Kick, Passing, Stats
from fantasy_engine.promoted_line import CARRIES, FUMBLES, RECEPTIONS
from fantasy_state import POLL_INTERVAL, SqliteHistory

GAP = 3 * POLL_INTERVAL
"""Two polls missed in a row, since polls run a little more than an interval
apart: one failed read is ordinary and dates a change no worse than ten
minutes, while a stretch past this is the installation down or ESPN refusing
it."""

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


def taken_in(coming: Coming, nfl: NflSeasonSchedule, now: float) -> bool:
    """A fully updated week can be reused until the next kickoff."""
    return (
        all(
            g.scoring_period <= coming.week
            or g.kickoff is None
            or g.kickoff.timestamp() > now
            for g in nfl.games.values()
        )
        and set(coming.pending)
        == {club for club, week in nfl.games if week == coming.week}
        and all(
            steps is not None and not steps.to_come for steps in coming.pending.values()
        )
    )


def worst(verdicts: Iterable[Freshness]) -> Freshness:
    found = set(verdicts)
    return "stale" if "stale" in found else "unknown" if "unknown" in found else "fresh"


type _State = Literal["fresh", "to come", "in play", "unknown"]


@dataclass(frozen=True, slots=True)
class ProjectionStatus:
    freshness: Freshness
    source: Literal["espn", "predicted"] | None
    live_opponent: int | None = None


def projection_status(
    coming: Coming | None, nfl: NflSeasonSchedule, now: datetime
) -> Callable[[int, int], ProjectionStatus]:
    """For each later week, distinguish the player's own game from the game
    his opponent that week is playing. Each result needs both clubs' steps."""
    played = played_week(nfl, now)
    pending = coming.pending if coming is not None else {}

    def game_states(team: int, week: int) -> set[_State]:
        game = nfl.team_week(team, week).game
        if game is None or game.kickoff is None or game.kickoff > now:
            return {"fresh"}
        if coming is None or coming.week != week:
            return {"unknown"}
        if team in coming.in_play or (
            coming.as_of is not None and game.kickoff.timestamp() > coming.as_of
        ):
            if coming.as_of is not None and now.timestamp() - coming.as_of > GAP:
                return {"unknown"}
            return {"in play"}
        states: set[_State] = set()
        for side in (team, game.opponent_of(team)):
            steps = pending.get(side)
            states.add(
                "unknown" if steps is None else "to come" if steps.to_come else "fresh"
            )
        return states

    def status(week: int, team: int) -> ProjectionStatus:
        if played is None or week <= played:
            return ProjectionStatus("fresh", "espn")
        own = game_states(team, played)
        game = nfl.team_week(team, week).game
        opponent = game.opponent_of(team) if game is not None else None
        other = game_states(opponent, played) if opponent is not None else set()
        seen = own | other
        if "unknown" in seen:
            stale = seen & {"to come", "in play"}
            return ProjectionStatus("stale" if stale else "unknown", None)
        if "in play" in own:
            return ProjectionStatus("stale", None)
        if "in play" in other:
            # Only a finished team keeps its estimate. A bye or a game yet
            # to start also reads as fresh, but has no entry in pending.
            if team not in pending:
                return ProjectionStatus("stale", None)
            return ProjectionStatus(
                "stale", "predicted" if "to come" in own else "espn", opponent
            )
        if "to come" in seen:
            return ProjectionStatus("stale", "predicted")
        return ProjectionStatus("fresh", "espn")

    return status


def freshness_of(
    status: Callable[[int, int], ProjectionStatus],
) -> Callable[[int], FreshnessOf]:
    """A week's pregame projection stays fresh. Later weeks also depend on
    whether ESPN has taken in that week's opponent's latest game."""
    return lambda week: lambda team: status(week, team).freshness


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
"""How far back the history is read for ESPN's passes, from now or from where
the chain goes on if that is earlier: past the last pass that re-rated the
league before the played week's games, or the last pass before where the
chain goes on."""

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
    over by `now`, the time of the history's latest read. A game in progress
    contributes its status alone."""
    started = {
        g.game_id: g
        for g in nfl.games.values()
        if g.kickoff is not None and g.kickoff.timestamp() <= now
    }
    if not started:
        return None
    week = max(g.scoring_period for g in started.values())
    # Revalidate both feeds each poll to avoid pairing a final summary
    # with player results cached during the game.
    template, neutral = await asyncio.gather(
        read_template_season(http, season=season, max_age=0.0),
        _neutral_sites(http, season, sorted({w for _, w in nfl.games})),
    )
    model_season = Season(_season_file(season, nfl, template.players, neutral))
    quarterbacks = {
        p for p, player in template.players.items() if player.position_id == QB
    }
    summaries = await asyncio.gather(
        *(
            game_summary(http, g.game_id, quarterbacks, settled=g.scoring_period < week)
            for g in started.values()
        )
    )
    games: dict[int, dict[int, Game]] = {}
    passing: dict[tuple[int, int], Passing] = {}
    in_play: set[int] = set()
    kickoffs: dict[float, set[int]] = {}
    for g, summary in zip(started.values(), summaries, strict=True):
        if summary is None:
            continue
        clubs = {g.home_team_id, g.away_team_id}
        end = summary.ended_at
        if g.scoring_period == week and (
            summary.in_play or (end is not None and end > now)
        ):
            in_play.update(clubs)
        if end is None or end > now:
            continue
        for club in clubs:
            model_season.finals[club, g.scoring_period] = end
        if g.scoring_period == week and g.kickoff is not None:
            kickoffs.setdefault(g.kickoff.timestamp(), set()).update(clubs)
        # A side with no drives leaves the summary short of a whole game.
        if any(side.drives <= 0 for side in summary.clubs.values()):
            continue
        for club, side in summary.clubs.items():
            games.setdefault(club, {})[g.scoring_period] = Game(
                week=g.scoring_period,
                opponent=side.opponent,
                over_at=end,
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
    if not kickoffs:
        return Coming(
            week=week, lines={}, pending={}, in_play=frozenset(in_play), as_of=now
        )
    results = {
        key: (line.pro_team_id, dict(line.components))
        for key, line in template.results.items()
        if key[1] <= week and line.pro_team_id
    }
    # Each player's projection for the played week as it stood at his club's
    # kickoff, which the history keeps: ESPN's stored projection for the week
    # is the one it last wrote, often after kickoff.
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
    fumbles = await _fumble_history(http, season)

    resume = chain.resumes_at(anchor_at(model_season))
    since = (now if resume is None else min(now, resume)) - REWRITES_SINCE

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

    coming = coming_lines(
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
    return (
        None
        if coming is None
        else replace(coming, in_play=frozenset(in_play), as_of=now)
    )


async def game_summary(
    http: EspnHttpClient, game_id: int, quarterbacks: Collection[int], *, settled: bool
) -> GameSummary | None:
    """A game's summary, or nothing where ESPN will not serve one that reads.
    One from a settled week is kept for good once it shows the game final."""
    try:
        if settled:
            kept = await read_game_summary(
                http, game_id, quarterbacks, max_age=SETTLED_MAX_AGE
            )
            if kept.ended_at is not None:
                return kept
        return await read_game_summary(http, game_id, quarterbacks, max_age=0.0)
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
        *(game_summary(http, game, (), settled=True) for game in finals)
    )
    for summary in playoffs:
        if summary is None:
            continue
        for player, touched in summary.touches.items():
            mine = counts.setdefault(player, [0.0, 0.0])
            mine[0] += touched.carries + touched.receptions
            mine[1] += touched.fumbles
    return {player: (c[0], c[1]) for player, c in counts.items()}
