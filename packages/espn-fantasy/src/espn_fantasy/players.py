"""Players, the figures ESPN publishes for them, and which surface each is on.

ESPN separates a projection from a result, and a week from a season, only by
two numeric fields on each stat record, so the surface is reconstructed here
and kept beside the value.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any


class StatKind(Enum):
    """Whether ESPN measured a figure or forecast it."""

    ACTUAL = "actual"
    PROJECTION = "projection"


class StatHorizon(Enum):
    """The span a figure covers."""

    SEASON = "season"
    WEEK = "week"


_SOURCE_IDS = {StatKind.ACTUAL: 0, StatKind.PROJECTION: 1}
"""ESPN's `statSourceId`, which is also the leading digit of a stat id."""

_SPLIT_IDS = {StatHorizon.SEASON: 0, StatHorizon.WEEK: 1}
"""ESPN's `statSplitTypeId`, and the digit after it."""

_KIND_BY_SOURCE_ID = {source: kind for kind, source in _SOURCE_IDS.items()}
_HORIZON_BY_SPLIT_ID = {split: horizon for horizon, split in _SPLIT_IDS.items()}

POSITION_NAMES: Mapping[int, str] = {
    1: "QB",
    2: "RB",
    3: "WR",
    4: "TE",
    5: "K",
    16: "D/ST",
}
"""ESPN's `defaultPositionId` for the positions a football league fields, which
is a different id space from the lineup slots a player may occupy."""


@dataclass(frozen=True, slots=True)
class StatSurface:
    """Which figure this is: a projection or a result, over a week or a season.

    The season is part of the identity because a request for recent results
    crosses the season boundary to fill its window, so a week number alone
    names two different games.
    """

    kind: StatKind
    horizon: StatHorizon
    season: int
    scoring_period: int | None
    """The week, and nothing on a season record."""

    @property
    def is_weekly_result(self) -> bool:
        return self.kind is StatKind.ACTUAL and self.horizon is StatHorizon.WEEK

    def stat_id(self) -> str:
        """The id ESPN keys this surface by, which is also how one is requested."""
        if self.is_weekly_result:
            raise ValueError("a weekly result is keyed by its NFL game id")
        external = (
            str(self.season)
            if self.horizon is StatHorizon.SEASON
            else f"{self.season}{self.scoring_period}"
        )
        return f"{_SOURCE_IDS[self.kind]}{_SPLIT_IDS[self.horizon]}{external}"


@dataclass(frozen=True, slots=True)
class StatLine:
    surface: StatSurface
    points: float | None
    """ESPN's applied total, or nothing where ESPN published no figure.

    A record ESPN has no data for still arrives with `appliedTotal: 0.0`, and
    its emptiness shows only in the component map. Reading the total alone
    scores an unplayed week as a genuine zero.
    """

    average: float | None
    """Per-game, and populated on season records alone. Unknown on the same
    terms as `points`."""

    component_count: int
    """How many raw stats back the total. Zero is what makes `points` unknown
    rather than zero."""

    game_id: int | None
    """The NFL game a weekly result was scored in. Projections carry none."""

    pro_team_id: int | None
    """The club a weekly result was scored for, which is not his club today if
    he has moved since. Projections carry none."""

    components: Mapping[int, float] = field(default_factory=dict)
    """Every stat behind the total, by ESPN's stat id. ESPN leaves a zero out,
    so a stat absent from a line that carries any is zero."""

    @property
    def targets(self) -> float | None:
        """Passes thrown his way, projected or seen, and unknown only where the
        line carries no stats at all."""
        return self.components.get(TARGETS, 0.0) if self.components else None

    @property
    def carries(self) -> float | None:
        """Rushing attempts, on the same terms as `targets`."""
        return self.components.get(CARRIES, 0.0) if self.components else None


@dataclass(frozen=True, slots=True)
class Player:
    player_id: int
    """Negative for a defence, so a positive-id filter drops every one of them."""

    name: str
    default_position_id: int
    eligible_slots: tuple[int, ...]
    pro_team_id: int
    injury_status: str | None
    """ESPN sends none for a defence, and none for a player it publishes no
    designation for, so an absent one is unknown rather than healthy."""

    injured: bool
    pool_status: str
    """ESPN's own token. `ONTEAM`, `FREEAGENT` and `WAIVERS` are observed."""

    waiver_clears_at: datetime | None
    """The waiver run a player on waivers clears to free agency at, which is
    also the run a claim on him processes at. Nothing on any other status."""

    on_team_id: int
    lineup_locked: bool
    roster_locked: bool
    trade_locked: bool
    droppable: bool
    """False for a player on ESPN's undroppable list, which ESPN changes during
    the season."""

    draft_ranks: Mapping[str, int]
    """ESPN's own pre-draft ordering, keyed by the scoring it was drawn for.
    `PPR` and `STANDARD` are the two a one-quarterback league chooses between,
    and which one applies is a question about the league's scoring rules rather
    than about the player. It is the market's ordering of who goes when and
    never a forecast; a player ESPN publishes no rank for is one it expects the
    draft to leave."""

    percent_owned: float | None
    """The share of ESPN leagues rostering him, across every league rather
    than this one."""

    stats: tuple[StatLine, ...]

    def line(self, surface: StatSurface) -> StatLine | None:
        for line in self.stats:
            if line.surface == surface:
                return line
        return None

    def pregame_projection(
        self, *, season: int, scoring_period: int
    ) -> StatLine | None:
        """What ESPN projects for one week, under this league's scoring rules."""
        return self.line(
            StatSurface(
                kind=StatKind.PROJECTION,
                horizon=StatHorizon.WEEK,
                season=season,
                scoring_period=scoring_period,
            )
        )

    def season_projection(self, *, season: int) -> StatLine | None:
        """A multi-week total allowing nothing for injuries still to come.

        ESPN sums the weekly projections for the weeks still to come, through
        the NFL's last week. A defence's is not that sum, because ESPN projects
        its points and yards allowed over the stretch.
        """
        return self.line(
            StatSurface(
                kind=StatKind.PROJECTION,
                horizon=StatHorizon.SEASON,
                season=season,
                scoring_period=None,
            )
        )

    def season_result(self, *, season: int) -> StatLine | None:
        return self.line(
            StatSurface(
                kind=StatKind.ACTUAL,
                horizon=StatHorizon.SEASON,
                season=season,
                scoring_period=None,
            )
        )

    def weekly_result(self, *, season: int, scoring_period: int) -> StatLine | None:
        """What he has scored in one week so far."""
        return self.line(
            StatSurface(
                kind=StatKind.ACTUAL,
                horizon=StatHorizon.WEEK,
                season=season,
                scoring_period=scoring_period,
            )
        )

    def recent_results(
        self, *, season: int, scoring_period: int
    ) -> tuple[StatLine, ...]:
        """This season's weekly results before the week named, most recent first.

        ESPN fills its window from last season where this one has too few
        weeks, and those games describe a player who may since have changed
        team or role.
        """
        weekly = [
            line
            for line in self.stats
            if line.surface.is_weekly_result
            and line.surface.season == season
            and (line.surface.scoring_period or 0) < scoring_period
        ]
        weekly.sort(key=lambda line: line.surface.scoring_period or 0, reverse=True)
        return tuple(weekly)


def _surface(payload: Mapping[str, Any]) -> StatSurface:
    horizon = _HORIZON_BY_SPLIT_ID[payload["statSplitTypeId"]]
    return StatSurface(
        kind=_KIND_BY_SOURCE_ID[payload["statSourceId"]],
        horizon=horizon,
        season=payload["seasonId"],
        scoring_period=(
            payload["scoringPeriodId"] if horizon is StatHorizon.WEEK else None
        ),
    )


TARGETS = 58
CARRIES = 23


def _stat_line(payload: Mapping[str, Any]) -> StatLine:
    surface = _surface(payload)
    components = payload.get("stats") or {}
    return StatLine(
        surface=surface,
        points=payload.get("appliedTotal") if components else None,
        average=payload.get("appliedAverage") if components else None,
        component_count=len(components),
        # `externalId` carries the game only on a weekly result; every other
        # surface puts a season or a week in the same field.
        game_id=int(payload["externalId"]) if surface.is_weekly_result else None,
        # ESPN serves 0 on every projection.
        pro_team_id=payload.get("proTeamId") or None
        if surface.is_weekly_result
        else None,
        components={int(stat): value for stat, value in components.items()},
    )


def _instant(value: Any) -> datetime | None:
    return None if value is None else datetime.fromtimestamp(value / 1000, UTC)


def parse_player(entry: Mapping[str, Any], *, stats: bool = True) -> Player:
    """Build a player from a pool entry, the shape a roster entry nests too.

    A read that no filter applies to passes `stats=False`: which surfaces
    arrive is ESPN's choice there, including shapes nobody has observed, so
    `Player.stats` keeps meaning the set a read asked for.
    """
    player = entry["player"]
    return Player(
        player_id=player["id"],
        name=player["fullName"],
        default_position_id=player["defaultPositionId"],
        eligible_slots=tuple(player["eligibleSlots"]),
        pro_team_id=player["proTeamId"],
        injury_status=player.get("injuryStatus"),
        injured=player["injured"],
        pool_status=entry["status"],
        waiver_clears_at=_instant(entry.get("waiverProcessDate")),
        on_team_id=entry["onTeamId"],
        lineup_locked=entry["lineupLocked"],
        roster_locked=entry["rosterLocked"],
        trade_locked=entry["tradeLocked"],
        droppable=player["droppable"],
        draft_ranks={
            rank_type: entry_for["rank"]
            for rank_type, entry_for in (
                player.get("draftRanksByRankType") or {}
            ).items()
            if entry_for.get("rank") is not None
        },
        percent_owned=(player.get("ownership") or {}).get("percentOwned"),
        stats=(
            tuple(_stat_line(stat) for stat in player.get("stats") or ())
            if stats
            else ()
        ),
    )


def weekly_projection(
    entry: Mapping[str, Any], *, season: int, scoring_period: int
) -> StatLine | None:
    """The projection ESPN attached to a pool entry for one week.

    A view taking no `X-Fantasy-Filter` carries whichever surfaces ESPN
    chooses, so the one wanted is picked out by the id ESPN keys it under
    rather than by a shape this would have to recognize: another week's
    figure, and a record built on ids nothing here decodes, are both passed
    over instead of answering for the week that was asked about.
    """
    wanted = StatSurface(
        kind=StatKind.PROJECTION,
        horizon=StatHorizon.WEEK,
        season=season,
        scoring_period=scoring_period,
    ).stat_id()
    for stat in entry["player"].get("stats") or ():
        if stat.get("id") == wanted:
            return _stat_line(stat)
    return None


def weekly_result(
    entry: Mapping[str, Any], *, season: int, scoring_period: int
) -> StatLine | None:
    """What a pool entry has scored in one week, where ESPN attached it.

    A weekly result is keyed by its NFL game rather than by the week, so it is
    found by the fields that place it instead of by an id built here.
    """
    for stat in entry["player"].get("stats") or ():
        if (
            stat.get("statSourceId") == _SOURCE_IDS[StatKind.ACTUAL]
            and stat.get("statSplitTypeId") == _SPLIT_IDS[StatHorizon.WEEK]
            and stat.get("seasonId") == season
            and stat.get("scoringPeriodId") == scoring_period
        ):
            return _stat_line(stat)
    return None


def parse_players(payload: Any) -> tuple[Player, ...]:
    """Build player records from `kona_player_info`.

    ESPN answers an unrecognized view with a body that simply omits it, so a
    missing `players` key is a read that never happened rather than a league
    with no players.
    """
    entries = (payload or {}).get("players")
    if entries is None:
        raise ValueError("no players")
    return tuple(parse_player(entry) for entry in entries)


_NO_RANKINGS = {"filterRanksForScoringPeriodIds": {"value": [99]}}
"""A player pool filter naming a scoring period no season reaches, so that no
player comes with his `rankings`, most of his record. Nothing here reads them."""


def player_stat_filter(
    *,
    season: int,
    scoring_period: int,
    recent_results: int,
    player_ids: Sequence[int] | None,
    pool_statuses: Sequence[str] | None,
    slot_ids: Sequence[int] | None,
    limit: int | None,
    also_projected: Sequence[int] = (),
    results_of: Sequence[int] = (),
) -> dict[str, Any]:
    """The `X-Fantasy-Filter` body selecting players and the surfaces wanted.

    Asking for recent results replaces the stat set rather than adding to it,
    so every other surface has to be named by id alongside or it is dropped
    from the response without any sign that it was.

    `slot_ids` selects players eligible at any of those lineup slots, which is
    a wider question than the position a player is listed at.

    The recent results are each player's latest, whatever week the read is
    for, so a week's results are asked for by naming its NFL games in
    `results_of`.
    """
    surfaces = [
        *(
            StatSurface(
                kind=StatKind.PROJECTION,
                horizon=StatHorizon.WEEK,
                season=season,
                scoring_period=week,
            )
            for week in (scoring_period, *also_projected)
        ),
        StatSurface(
            kind=StatKind.PROJECTION,
            horizon=StatHorizon.SEASON,
            season=season,
            scoring_period=None,
        ),
        StatSurface(
            kind=StatKind.ACTUAL,
            horizon=StatHorizon.SEASON,
            season=season,
            scoring_period=None,
        ),
    ]
    weekly_result = f"{_SOURCE_IDS[StatKind.ACTUAL]}{_SPLIT_IDS[StatHorizon.WEEK]}"
    players: dict[str, Any] = {
        "filterStatsForTopScoringPeriodIds": {
            "value": recent_results,
            "additionalValue": [
                *(surface.stat_id() for surface in surfaces),
                *(f"{weekly_result}{game}" for game in results_of),
            ],
        },
        **_NO_RANKINGS,
    }
    if pool_statuses is not None:
        players["filterStatus"] = {"value": list(pool_statuses)}
    if slot_ids is not None:
        # A key ESPN does not recognize is dropped rather than refused, so a
        # filter that silently did nothing looks like one that matched
        # everything. The name is observed rather than published.
        players["filterSlotIds"] = {"value": list(slot_ids)}
    if player_ids is not None:
        players["filterIds"] = {"value": list(player_ids)}
    elif limit is not None:
        players["limit"] = limit
        # ESPN rejects a limit with no sort.
        players["sortPercOwned"] = {"sortPriority": 1, "sortAsc": False}
    return {"players": players}
