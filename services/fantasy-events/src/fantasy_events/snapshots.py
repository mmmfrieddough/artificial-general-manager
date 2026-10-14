"""The coming weeks' projected roles of each game's players, read as the game
ends and before ESPN takes it into them, so a freshness check can see what
has moved since."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from espn_fantasy import (
    LAST_PROJECTED_WEEK,
    NFL_SCHEDULE_MAX_AGE,
    NflGame,
    read_nfl_season_schedule,
    read_template_players,
)
from espn_fantasy.games_feed import read_game_stages
from espn_fantasy.transport import EspnHttpClient
from fantasy_state import ProjectionSnapshot, SnapshotPlayer, SqliteProjectionSnapshots

WATCHED_FOR = timedelta(hours=6)
"""How long after kickoff a game is watched for its end. The longest seen ran
3.8 hours."""

COMING_WEEKS = 2
"""The weeks after a game's own whose roles are kept, which is what the
freshness check compares."""

EASTERN = ZoneInfo("America/New_York")
"""The games feed files each game under its US Eastern date."""


class Snapshots:
    """Takes a game's snapshot on the first poll that finds it over after the
    poll before found it in play, which places its end within one poll. A game
    that ended unseen, while the service was down, gets none: a snapshot taken
    after ESPN's batch would read the game as never absorbed."""

    def __init__(
        self,
        store: SqliteProjectionSnapshots,
        site: httpx.AsyncClient,
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._store = store
        self._site = site
        self._now = now
        self._in_play: set[int] = set()

    async def aclose(self) -> None:
        await self._site.aclose()
        self._store.close()

    async def poll(self, http: EspnHttpClient, *, season: int) -> None:
        now = self._now()
        nfl = await read_nfl_season_schedule(
            http, season=season, max_age=NFL_SCHEDULE_MAX_AGE
        )
        watched = {
            game.game_id: game
            for game in nfl.games.values()
            if game.kickoff is not None
            and game.kickoff <= now < game.kickoff + WATCHED_FOR
        }
        if not watched:
            self._in_play = set()
            return
        dates = [
            game.kickoff.astimezone(EASTERN).date()
            for game in watched.values()
            if game.kickoff is not None
        ]
        stages = await read_game_stages(self._site, first=min(dates), last=max(dates))
        ended = [
            game
            for game_id, game in watched.items()
            if game_id in self._in_play and stages.get(game_id) == "post"
        ]
        self._in_play = {game_id for game_id in watched if stages.get(game_id) == "in"}
        for week in sorted({game.scoring_period for game in ended}):
            await self._take(
                http,
                season=season,
                week=week,
                games=[game for game in ended if game.scoring_period == week],
                ended_at=now,
            )

    async def _take(
        self,
        http: EspnHttpClient,
        *,
        season: int,
        week: int,
        games: list[NflGame],
        ended_at: datetime,
    ) -> None:
        coming = range(week + 1, min(week + COMING_WEEKS, LAST_PROJECTED_WEEK) + 1)
        if not coming:
            return
        read = await read_template_players(
            http,
            season=season,
            scoring_period=coming[0],
            also_projected=coming[1:],
            recent_results=1,
            max_age=0.0,
        )
        taken_at = self._now()
        for game in games:
            teams = {game.home_team_id, game.away_team_id}
            players = {}
            for player in read.players:
                if player.pro_team_id not in teams:
                    continue
                weeks = {}
                for later in coming:
                    line = player.pregame_projection(
                        season=season, scoring_period=later
                    )
                    if (
                        line is not None
                        and line.targets is not None
                        and line.carries is not None
                        and line.points is not None
                    ):
                        weeks[later] = (line.targets, line.carries, line.points)
                if weeks:
                    players[player.player_id] = SnapshotPlayer(
                        team=player.pro_team_id,
                        position=player.default_position_id,
                        weeks=weeks,
                    )
            self._store.record(
                season=season,
                snapshot=ProjectionSnapshot(
                    game_id=game.game_id,
                    ended_at=ended_at.timestamp(),
                    taken_at=taken_at.timestamp(),
                    players=players,
                ),
            )
