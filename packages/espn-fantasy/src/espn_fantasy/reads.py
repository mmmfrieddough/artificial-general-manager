"""Semantic reads, and the ESPN addresses and views behind them."""

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from .activity import ActivityTopic, _instant, activity_filter, parse_activity
from .draft import (
    DraftRecord,
    DraftSchedule,
    parse_draft_board,
    parse_draft_record,
    parse_draft_schedule,
)
from .league import League, parse_league
from .matchups import (
    BoxScore,
    LeagueSchedule,
    parse_box_scores,
    parse_league_schedule,
)
from .nfl_games import (
    NflScheduleRecords,
    NflSeasonSchedule,
    parse_nfl_schedule_records,
    parse_nfl_season_schedule,
)
from .players import (
    _NO_RANKINGS,
    _SOURCE_IDS,
    _SPLIT_IDS,
    Player,
    StatHorizon,
    StatKind,
    StatLine,
    _stat_line,
    parse_players,
    player_stat_filter,
)
from .rosters import Roster, parse_roster, parse_rosters
from .teams import Team, parse_teams, simulation_odds
from .transactions import (
    Transaction,
    parse_pending_transactions,
    parse_transactions,
)
from .transport import EspnHttpClient, EspnUnreadableError
from .transport.client import Answer

READS_BASE = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl"
ACTIVITY = "activity"
BOX_SCORES = "box_scores"
DRAFT_BOARD = "draft_board"
DRAFT_RECORD = "draft_record"
DRAFT_SCHEDULE = "draft_schedule"
LEAGUE = "league"
LEAGUE_SCHEDULE = "league_schedule"
NFL_SCHEDULE = "nfl_schedule"
PENDING_TRANSACTIONS = "pending_transactions"
PLAYERS = "players"
ROSTER = "roster"
ROSTERS = "rosters"
SEASON_SIMULATION = "season_simulation"
SEASON_STATE = "season_state"
TEAMS = "teams"
TEMPLATE_PROJECTIONS = "template_projections"
TEMPLATE_SEASON = "template_season"
TRANSACTIONS = "transactions"

DEFAULT_RECENT_RESULTS = 4
"""Recent enough to show a trend without reaching back past a role change."""

LAST_PROJECTED_WEEK = 18
"""The furthest week ESPN carries a weekly figure for, past the final period a
league of its own sets. Beyond it a read comes back carrying none, which reads
exactly like a player ESPN forecasts nothing for."""

NFL_SCHEDULE_MAX_AGE = 21600.0
"""Six hours, in the seconds `max_age` takes. The season document carries the
pro-team abbreviation, the bye week, and the game a team plays in a week. A
flexed kickoff is the only one of the three that moves inside a season, and it
moves days ahead of the game rather than hours."""

WEEK_PROJECTIONS_MAX_AGE = 900.0
"""Seconds a later week's projections are used for before they are asked for
again, since ESPN moves those in batches rather than minute by minute."""

DEFAULT_POOL_LIMIT = 50
"""A filter carrying no bound returns the entire pool, several megabytes of it."""

DEFAULT_ACTIVITY_LIMIT = 25
"""The feed writes one topic per event, so this bounds events rather than the
transactions behind them."""

DEFAULT_MAX_AGE = 60.0
"""Seconds a read will reuse a cached answer for. Long enough that one turn
asking for the same dataset twice asks ESPN once, short enough that a lineup
set or a claim filed a minute ago is not missed. A caller needing otherwise
names its own."""

_ONLY_SIMULATION = json.dumps(
    {
        "players": {"filterIds": {"value": [0]}},
        "schedule": {"filterMatchupPeriodIds": {"value": [0]}},
    }
)
"""No player has id 0 and no matchup has period 0, which leaves the league's
players and schedule, most of the widest view, out of a read for its
simulation."""

BEFORE_WRITE_MAX_AGE = 0.0
"""What the draft's own state is read at, since it decides whether a board
write may go at all. ESPN has been seen opening a draft ahead of its scheduled
start, so a value read a minute ago says nothing about now."""


@dataclass(frozen=True)
class PlayerRead:
    """The players a read returned, and how current their figures are."""

    players: tuple[Player, ...]
    scoring_period: int
    """The week the projection was asked for. A player carrying no projection
    is no evidence of which week was missing one."""

    age_seconds: float
    """Seconds since ESPN last confirmed these figures, zero where this read is
    what asked."""


def _league_url(season: int, league_id: int) -> str:
    return f"{READS_BASE}/seasons/{season}/segments/0/leagues/{league_id}"


def _parsed[T](operation: str, payload: Any, parse: Callable[[Any], T]) -> T:
    """Every parse fails the same way, so callers only ever see a transport error."""
    try:
        return parse(payload)
    except (AttributeError, LookupError, TypeError, ValueError) as exc:
        raise EspnUnreadableError(operation, f"unusable body: {exc}") from exc


async def read_draft_board(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    max_age: float = BEFORE_WRITE_MAX_AGE,
) -> tuple[int, ...]:
    """The board ESPN has stored for one team, in the order it holds it.

    ESPN scopes the field to the reading session's own team and reports every
    other team's as empty, so this answers for the account whose credentials
    the client carries and reports an empty board for any other team rather
    than refusing the read.
    """
    answer = await http.get_json(
        operation=DRAFT_BOARD,
        url=f"{_league_url(season, league_id)}/teams/{team_id}",
        params={"view": "mTeam"},
        max_age=max_age,
    )
    board = _parsed(DRAFT_BOARD, answer.payload, parse_draft_board)
    return () if board is None else board


async def read_draft_record(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    max_age: float = DEFAULT_MAX_AGE,
) -> DraftRecord:
    """Every pick of the draft, once the draft has finished.

    ESPN fills the record when the draft ends and not before, so there is no
    partial state to read and nothing to poll for. What it reports afterwards
    is what the draft did, and a later trade or drop moves the player without
    moving the pick.
    """
    answer = await http.get_json(
        operation=DRAFT_RECORD,
        url=_league_url(season, league_id),
        params={"view": "mDraftDetail"},
        max_age=max_age,
    )
    return _parsed(DRAFT_RECORD, answer.payload, parse_draft_record)


async def read_draft_schedule(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    max_age: float = BEFORE_WRITE_MAX_AGE,
) -> DraftSchedule:
    """When the draft is, and whether it has started or finished.

    The date is the owner's to move until the room opens, and ESPN's to
    delete when the league is not full an hour ahead, so a value read earlier
    may no longer hold.
    """
    answer = await http.get_json(
        operation=DRAFT_SCHEDULE,
        url=_league_url(season, league_id),
        params={"view": ["mSettings", "mDraftDetail"]},
        max_age=max_age,
    )
    return _parsed(DRAFT_SCHEDULE, answer.payload, parse_draft_schedule)


async def read_league(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    max_age: float = DEFAULT_MAX_AGE,
) -> League:
    """The league's identity, where its season stands, and the rules it enforces.

    This view drops `teams` and `members`, which the view-less body returns, so
    naming a team or its owner takes a second read.
    """
    answer = await http.get_json(
        operation=LEAGUE,
        url=_league_url(season, league_id),
        params={"view": "mSettings"},
        max_age=max_age,
    )
    return _parsed(LEAGUE, answer.payload, parse_league)


async def read_league_schedule(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    max_age: float = DEFAULT_MAX_AGE,
) -> LeagueSchedule:
    """Every matchup of the season, with the period in progress scored."""
    answer = await http.get_json(
        operation=LEAGUE_SCHEDULE,
        url=_league_url(season, league_id),
        params={"view": ["mMatchupScore", "mSettings"]},
        max_age=max_age,
    )
    return _parsed(LEAGUE_SCHEDULE, answer.payload, parse_league_schedule)


async def read_box_scores(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    scoring_period: int,
    max_age: float = DEFAULT_MAX_AGE,
) -> tuple[BoxScore, ...]:
    """Every matchup of the period covering one week, each side's lineup slot
    by slot as it stood that week, with each player's projection and points
    for it.

    A week still to come answers with the lineups as they stand now. The
    schedule goes unfiltered because the period covering the week is read
    from this same body; the other periods' matchups carry no lineups and
    cost a few kilobytes each.
    """
    answer = await http.get_json(
        operation=BOX_SCORES,
        url=_league_url(season, league_id),
        params={
            "view": ["mBoxscore", "mMatchupScore"],
            "scoringPeriodId": scoring_period,
        },
        max_age=max_age,
    )
    return _parsed(
        BOX_SCORES,
        answer.payload,
        lambda payload: parse_box_scores(
            payload, season=season, scoring_period=scoring_period
        ),
    )


async def _nfl_schedule_document(
    http: EspnHttpClient, *, season: int, max_age: float
) -> Any:
    answer = await http.get_json(
        operation=NFL_SCHEDULE,
        url=f"{READS_BASE}/seasons/{season}",
        params={"view": "proTeamSchedules_wl"},
        max_age=max_age,
    )
    return answer.payload


async def read_nfl_season_schedule(
    http: EspnHttpClient, *, season: int, max_age: float = DEFAULT_MAX_AGE
) -> NflSeasonSchedule:
    """Kickoffs, byes, and lock eligibility for the whole NFL season."""
    payload = await _nfl_schedule_document(http, season=season, max_age=max_age)
    return _parsed(NFL_SCHEDULE, payload, parse_nfl_season_schedule)


async def read_nfl_schedule_records(
    http: EspnHttpClient, *, season: int, max_age: float = DEFAULT_MAX_AGE
) -> NflScheduleRecords:
    """The same document as `read_nfl_season_schedule`, each club's record and
    each game's as ESPN gives them."""
    payload = await _nfl_schedule_document(http, season=season, max_age=max_age)
    return _parsed(NFL_SCHEDULE, payload, parse_nfl_schedule_records)


async def read_players(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    scoring_period: int,
    player_ids: Sequence[int] | None = None,
    pool_statuses: Sequence[str] | None = None,
    slot_ids: Sequence[int] | None = None,
    limit: int | None = DEFAULT_POOL_LIMIT,
    recent_results: int = DEFAULT_RECENT_RESULTS,
    results_of: Sequence[int] = (),
    max_age: float = DEFAULT_MAX_AGE,
) -> PlayerRead:
    """Players with the week's projection and their most recent results.

    `scoring_period` selects the projected week: ESPN returns that one and no
    other, and nothing past `LAST_PROJECTED_WEEK`. `player_ids` names an exact
    set and supersedes `limit`; without it the read is bounded, and ordered by
    how widely a player is owned. `slot_ids` narrows the pool to players
    eligible at those lineup slots. `results_of` names NFL games whose results
    come too.
    """
    answer = await http.get_json(
        operation=PLAYERS,
        url=_league_url(season, league_id),
        params={"view": "kona_player_info", "scoringPeriodId": scoring_period},
        fantasy_filter=json.dumps(
            player_stat_filter(
                season=season,
                scoring_period=scoring_period,
                recent_results=recent_results,
                player_ids=player_ids,
                pool_statuses=pool_statuses,
                slot_ids=slot_ids,
                limit=limit,
                results_of=results_of,
            )
        ),
        max_age=max_age,
    )
    return PlayerRead(
        players=_parsed(PLAYERS, answer.payload, parse_players),
        scoring_period=scoring_period,
        age_seconds=answer.age,
    )


async def read_season_projections(
    http: EspnHttpClient,
    *,
    season: int,
    weeks: Sequence[int],
    player_ids: Iterable[int],
    max_age: float = WEEK_PROJECTIONS_MAX_AGE,
) -> tuple[Player, ...]:
    """These players' projected stat lines for each of `weeks`, in one read of
    the league template. Their points are PPR's whatever the league scores, so
    a caller scores the stats by the league's own rules."""
    if not weeks:
        return ()
    read = await read_template_players(
        http,
        season=season,
        scoring_period=weeks[0],
        also_projected=weeks[1:],
        recent_results=1,
        player_ids=sorted(set(player_ids)),
        max_age=max_age,
    )
    return read.players


async def read_template_players(
    http: EspnHttpClient,
    *,
    season: int,
    scoring_period: int,
    also_projected: Sequence[int],
    recent_results: int,
    player_ids: Sequence[int] | None = None,
    results_of: Sequence[int] = (),
    max_age: float = DEFAULT_MAX_AGE,
) -> PlayerRead:
    """Every player, from ESPN's PPR league template rather than a league.

    A league answers with the projection for `scoring_period` alone, whatever
    else the filter names, so this is the one read carrying several weeks'
    projections at once: `scoring_period` and each week in `also_projected`.
    Its points are PPR's whatever a league scores, while the stat components
    behind them are the same in every league. It needs no login, and answers
    for past seasons too. `player_ids` names an exact set, and `results_of`
    names NFL games whose results come too.
    """
    answer = await http.get_json(
        operation=PLAYERS,
        url=f"{READS_BASE}/seasons/{season}/segments/0/leaguedefaults/3",
        params={"view": "kona_player_info", "scoringPeriodId": scoring_period},
        fantasy_filter=json.dumps(
            player_stat_filter(
                season=season,
                scoring_period=scoring_period,
                recent_results=recent_results,
                player_ids=player_ids,
                pool_statuses=None,
                slot_ids=None,
                limit=None,
                also_projected=also_projected,
                results_of=results_of,
            )
        ),
        max_age=max_age,
    )
    return PlayerRead(
        players=_parsed(PLAYERS, answer.payload, parse_players),
        scoring_period=scoring_period,
        age_seconds=answer.age,
    )


@dataclass(frozen=True, slots=True)
class SeasonState:
    """The season and week ESPN is on, which it serves without a login."""

    season: int
    scoring_period: int


async def read_season_state(
    http: EspnHttpClient, *, max_age: float = DEFAULT_MAX_AGE
) -> SeasonState:
    answer = await http.get_json(
        operation=SEASON_STATE, url=READS_BASE, max_age=max_age
    )
    return _parsed(SEASON_STATE, answer.payload, _season_state)


def _season_state(payload: Any) -> SeasonState:
    current = payload["currentSeason"]
    return SeasonState(
        season=int(current["id"]),
        scoring_period=int(current["currentScoringPeriod"]["id"]),
    )


type ProjectionLine = Mapping[str, Any] | None
"""A player's projected stat components as ESPN sent them, keyed by stat id,
and nothing where ESPN projects nothing."""


@dataclass(frozen=True, slots=True)
class TemplatePlayer:
    name: str | None
    pro_team_id: int | None
    position_id: int | None
    eligible_slots: tuple[int, ...]
    injury_status: str | None
    """ESPN's `injuryStatus`, and nothing where it carries none."""

    last_news_at: float | None
    """When ESPN last had news on the player, and nothing where it has none."""

    ownership: Mapping[str, Any] | None
    """ESPN's `ownership` across every league as it sent it: the share owning
    and starting the player, the day's change, and the draft averages."""


@dataclass(frozen=True, slots=True)
class TemplateProjections:
    """Every player's projections from ESPN's PPR league template, in one read.

    The stat components are every league's, and the player details and
    ownership come with them.
    """

    weeks: Mapping[int, Mapping[int, ProjectionLine]]
    """By week, from the one asked for to `LAST_PROJECTED_WEEK`, then player id."""

    season: Mapping[int, ProjectionLine]
    rest_of_season: Mapping[int, ProjectionLine]
    """ESPN's own rest-of-season record, which it has left unchanged for weeks
    at a time."""

    players: Mapping[int, TemplatePlayer]


async def read_template_projections(
    http: EspnHttpClient, *, season: int, first_week: int
) -> TemplateProjections:
    """Every week's projections from `first_week` on, the season's and the rest
    of the season's, which the template answers in one read where a league
    answers only the week asked for. It needs no login."""
    # Source 1 (projected), then the split and its id: split 1 a week, 0 the
    # season, 2 the rest of it.
    weeks = {
        week: f"11{season}{week}" for week in range(first_week, LAST_PROJECTED_WEEK + 1)
    }
    season_id, rest_id = f"10{season}", f"12{season}"
    # ESPN refuses a recent-results window of zero, and naming the projections
    # is what keeps them in a response the window otherwise fills.
    fantasy_filter = {
        "players": {
            "filterStatsForTopScoringPeriodIds": {
                "value": 1,
                "additionalValue": [*weeks.values(), season_id, rest_id],
            },
            **_NO_RANKINGS,
        }
    }
    answer = await http.get_json(
        operation=TEMPLATE_PROJECTIONS,
        url=f"{READS_BASE}/seasons/{season}/segments/0/leaguedefaults/3",
        params={"view": "kona_player_info", "scoringPeriodId": first_week},
        fantasy_filter=json.dumps(fantasy_filter),
    )

    def parse(payload: Any) -> TemplateProjections:
        players = [entry["player"] for entry in payload["players"]]
        return TemplateProjections(
            weeks={week: _lines(players, stat_id) for week, stat_id in weeks.items()},
            season=_lines(players, season_id),
            rest_of_season=_lines(players, rest_id),
            players={player["id"]: _template_player(player) for player in players},
        )

    return _parsed(TEMPLATE_PROJECTIONS, answer.payload, parse)


def _lines(players: Iterable[Any], stat_id: str) -> dict[int, ProjectionLine]:
    """Each player's line under `stat_id`. A record with no stat components
    carries a total of zero that means no projection rather than a projected
    zero."""
    lines: dict[int, ProjectionLine] = {}
    for player in players:
        record = next(
            (line for line in player.get("stats") or () if line["id"] == stat_id),
            None,
        )
        lines[player["id"]] = record["stats"] if record and record["stats"] else None
    return lines


@dataclass(frozen=True, slots=True)
class TemplateSeason:
    """Every result ESPN keeps for one season in its PPR league template."""

    players: Mapping[int, TemplatePlayer]
    results: Mapping[tuple[int, int], StatLine]
    """By player and week, what each player did in each week played."""

    totals: Mapping[int, StatLine]
    """By player, his results summed over the season's weeks played."""


async def read_template_season(
    http: EspnHttpClient, *, season: int, max_age: float
) -> TemplateSeason:
    """Every player's stored results for `season`, which may be a past one:
    tens of megabytes for a season under way, since the template answers every
    week's results and projections at once. It needs no login."""
    answer = await http.get_json(
        operation=TEMPLATE_SEASON,
        url=f"{READS_BASE}/seasons/{season}/segments/0/leaguedefaults/3",
        params={"view": "kona_player_info"},
        fantasy_filter=json.dumps(
            {
                "players": {
                    "filterStatus": {"value": ["FREEAGENT", "WAIVERS", "ONTEAM"]},
                    **_NO_RANKINGS,
                }
            }
        ),
        max_age=max_age,
    )

    def parse(payload: Any) -> TemplateSeason:
        players: dict[int, TemplatePlayer] = {}
        results: dict[tuple[int, int], StatLine] = {}
        totals: dict[int, StatLine] = {}
        for entry in payload["players"]:
            player = entry["player"]
            players[player["id"]] = _template_player(player)
            for record in player.get("stats") or ():
                if (
                    record.get("seasonId") != season
                    or not record.get("stats")
                    or record.get("statSourceId") != _SOURCE_IDS[StatKind.ACTUAL]
                    or record.get("statSplitTypeId") not in _SPLIT_IDS.values()
                ):
                    continue
                line = _stat_line(record)
                week = line.surface.scoring_period
                if line.surface.horizon is StatHorizon.SEASON:
                    totals[player["id"]] = line
                elif week:
                    results[(player["id"], week)] = line
        return TemplateSeason(players, results, totals)

    return _parsed(TEMPLATE_SEASON, answer.payload, parse)


def _template_player(player: Mapping[str, Any]) -> TemplatePlayer:
    news = player.get("lastNewsDate")
    return TemplatePlayer(
        name=player.get("fullName"),
        pro_team_id=player.get("proTeamId"),
        position_id=player.get("defaultPositionId"),
        eligible_slots=tuple(player.get("eligibleSlots") or ()),
        injury_status=player.get("injuryStatus"),
        # ESPN sends milliseconds.
        last_news_at=None if news is None else news / 1000,
        ownership=player.get("ownership"),
    )


@dataclass(frozen=True, slots=True)
class SimulationRun:
    run_at: float
    teams: Mapping[int, Mapping[str, Any]]
    """Each team's results as ESPN sent them, by team id."""


@dataclass(frozen=True, slots=True)
class SeasonSimulation:
    """ESPN's own simulation of the league's season, playoffs included."""

    current: SimulationRun | None
    """The latest run, and nothing where ESPN sent none."""

    draft_day: SimulationRun | None
    """The run made at the league's draft, which stands unchanged beside it."""


async def read_season_simulation(
    http: EspnHttpClient, *, season: int, league_id: int
) -> SeasonSimulation:
    """ESPN's season simulation, which only the league's widest view carries,
    megabytes of it. A private league serves it only to a member."""
    answer = await http.get_json(
        operation=SEASON_SIMULATION,
        url=_league_url(season, league_id),
        params={"view": "allon"},
        fantasy_filter=_ONLY_SIMULATION,
    )

    def parse(payload: Any) -> SeasonSimulation:
        runs = payload.get("scheduleSimulations") or {}
        return SeasonSimulation(
            current=_simulation_run(runs.get("currentResults")),
            draft_day=_simulation_run(runs.get("draftDayResults")),
        )

    return _parsed(SEASON_SIMULATION, answer.payload, parse)


def _simulation_run(run: Any) -> SimulationRun | None:
    if not run:
        return None
    teams = {team["id"]: team for team in run["teams"]}
    # Here, so a run whose odds cannot be read fails the read rather than being
    # kept for every later reader to fail on.
    for results in teams.values():
        simulation_odds(results)
    return SimulationRun(
        # ESPN sends milliseconds.
        run_at=run["creationInfo"]["date"] / 1000,
        teams=teams,
    )


async def read_teams(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    max_age: float = DEFAULT_MAX_AGE,
) -> tuple[Team, ...]:
    """Every team, with its owners, its standing, and ESPN's playoff outlook."""
    answer = await http.get_json(
        operation=TEAMS,
        url=_league_url(season, league_id),
        params={"view": ["mTeam", "mStandings"]},
        max_age=max_age,
    )
    return _parsed(TEAMS, answer.payload, parse_teams)


async def read_roster(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    scoring_period: int | None = None,
    max_age: float = DEFAULT_MAX_AGE,
) -> Roster:
    """One team's roster, as it currently stands.

    `X-Fantasy-Filter` has no teams collection, so this sub-resource is the
    only way to ask for a single roster rather than every roster in the league.
    It answers for any team in the league rather than the reading account's
    own. `scoring_period` is the week whose attached projection is kept.
    """
    answer = await http.get_json(
        operation=ROSTER,
        url=f"{_league_url(season, league_id)}/teams/{team_id}",
        params={"view": "mRoster"},
        max_age=max_age,
    )
    return _parsed(
        ROSTER,
        answer.payload,
        lambda payload: parse_roster(
            payload, season=season, scoring_period=scoring_period
        ),
    )


async def read_lineup(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    team_id: int,
    max_age: float = DEFAULT_MAX_AGE,
) -> Roster:
    """One team's roster as `read_roster` gives it with no week named, through
    the matchup view at a tenth of the bytes on the wire: the same entries,
    each player without his ownership or draft ranks.

    Where the matchup view carries no roster, as it may outside the regular
    season, the roster view answers instead.
    """
    answer = await http.get_json(
        operation=ROSTER,
        url=f"{_league_url(season, league_id)}/teams/{team_id}",
        params={"view": "mMatchup"},
        max_age=max_age,
    )
    if not isinstance(answer.payload, dict) or "roster" not in answer.payload:
        return await read_roster(
            http, season=season, league_id=league_id, team_id=team_id, max_age=max_age
        )
    return _parsed(
        ROSTER, answer.payload, lambda payload: parse_roster(payload, season=season)
    )


async def read_rosters(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    scoring_period: int | None = None,
    max_age: float = DEFAULT_MAX_AGE,
) -> tuple[Roster, ...]:
    """Every team's roster, several times the size of a single one."""
    answer = await http.get_json(
        operation=ROSTERS,
        url=_league_url(season, league_id),
        params={"view": "mRoster"},
        max_age=max_age,
    )
    return _parsed(
        ROSTERS,
        answer.payload,
        lambda payload: parse_rosters(
            payload, season=season, scoring_period=scoring_period
        ),
    )


async def read_recent_activity(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    limit: int = DEFAULT_ACTIVITY_LIMIT,
    offset: int = 0,
    max_age: float = DEFAULT_MAX_AGE,
) -> tuple[ActivityTopic, ...]:
    """What the league has done lately, newest first.

    Every member sees the same feed, unlike the transaction views, except that
    an offer reaches only its two teams. It carries what happened to rosters and
    trades, and changes to the league's settings. A waiver claim waiting to
    process writes nothing here for anyone, including the team that filed it,
    and neither does a declined or withdrawn offer.
    """
    answer = await _activity_page(
        http,
        season=season,
        league_id=league_id,
        limit=limit,
        offset=offset,
        max_age=max_age,
    )
    return _parsed(ACTIVITY, answer.payload, parse_activity)


async def _activity_page(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    limit: int,
    offset: int,
    max_age: float,
) -> Answer:
    return await http.get_json(
        operation=ACTIVITY,
        url=f"{_league_url(season, league_id)}/communication/",
        params={"view": "kona_league_communication"},
        fantasy_filter=json.dumps(activity_filter(limit=limit, offset=offset)),
        max_age=max_age,
    )


FEED_START = datetime.fromtimestamp(0, UTC)
"""Covering a feed from here is holding all of it."""


@dataclass(frozen=True, slots=True)
class HeldFeed:
    """What a store already holds of one league's feed."""

    topics: Mapping[str, Mapping[str, Any]]
    """ESPN's topics by id, as it sent them."""

    covered_from: datetime | None
    """Every topic posted from then on is among `topics`."""


class ActivityStore(Protocol):
    """Topics already read from a league's feed.

    ESPN does not edit a topic once it is posted: a trade's acceptance, veto or
    decline is a topic of its own, and every topic carries its creation date as
    its edit date.
    """

    def held(self, *, season: int, league_id: int) -> HeldFeed: ...

    def hold(
        self,
        *,
        season: int,
        league_id: int,
        topics: Iterable[Mapping[str, Any]],
        covered_from: datetime,
    ) -> None: ...


def _raw_topics(payload: Any) -> list[Mapping[str, Any]]:
    """The page's topics as ESPN sent them, once every one of them parses."""
    parse_activity(payload)
    return list(payload["topics"])


def _posted(topic: Mapping[str, Any]) -> datetime:
    return _instant(topic.get("date")) or FEED_START


async def _held_activity_since(
    http: EspnHttpClient,
    store: ActivityStore,
    *,
    season: int,
    league_id: int,
    since: datetime | None,
    max_age: float,
) -> tuple[ActivityTopic, ...]:
    """The feed back to `since`, asking ESPN only for what the store does not
    already hold.

    The feed runs newest first, so once a page ends on a topic held exactly as
    ESPN sends it now, every topic after it is held too.
    """
    reach = since or FEED_START
    known = store.held(season=season, league_id=league_id)
    joins = (
        known.covered_from
        if known.covered_from is not None and known.covered_from <= reach
        else None
    )
    read: dict[str, Mapping[str, Any]] = {}
    while True:
        answer = await _activity_page(
            http,
            season=season,
            league_id=league_id,
            limit=DEFAULT_ACTIVITY_LIMIT,
            offset=len(read),
            max_age=max_age,
        )
        # A page stored from before the one ahead of it was read would skip
        # whatever the topics posted between them pushed past its offset.
        max_age = min(max_age, answer.age)
        page = _parsed(ACTIVITY, answer.payload, _raw_topics)
        # A topic filed while paging shifts the next page by one, repeating
        # the last topic of this one.
        before = len(read)
        read |= {topic["id"]: topic for topic in page}
        if len(page) < DEFAULT_ACTIVITY_LIMIT:
            covered_from = FEED_START
            break
        oldest = page[-1]
        if joins is not None and known.topics.get(oldest["id"]) == oldest:
            covered_from = joins
            break
        if len(read) == before or _posted(oldest) < reach:
            covered_from = min(_posted(topic) for topic in read.values())
            break
    store.hold(
        season=season,
        league_id=league_id,
        topics=read.values(),
        covered_from=covered_from,
    )
    held = {**known.topics, **read}
    return parse_activity(
        {
            "topics": sorted(
                (topic for topic in held.values() if _posted(topic) >= reach),
                key=_posted,
                reverse=True,
            )
        }
    )


async def read_activity_until(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    reached: Callable[[Sequence[ActivityTopic]], bool],
    max_age: float = DEFAULT_MAX_AGE,
) -> tuple[ActivityTopic, ...]:
    """The feed newest first, a page at a time, up to the first page `reached`
    accepts or the feed's end."""
    topics: dict[str, ActivityTopic] = {}
    while True:
        page = await read_recent_activity(
            http,
            season=season,
            league_id=league_id,
            offset=len(topics),
            max_age=max_age,
        )
        # A topic filed while paging shifts the next page by one, repeating
        # the last topic of this one.
        before = len(topics)
        topics |= {topic.topic_id: topic for topic in page}
        stalled = len(topics) == before
        if len(page) < DEFAULT_ACTIVITY_LIMIT or stalled or reached(page):
            return tuple(topics.values())


async def read_activity_since(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    since: datetime | None,
    max_age: float = DEFAULT_MAX_AGE,
    store: ActivityStore | None = None,
) -> tuple[ActivityTopic, ...]:
    """The feed back to `since`, or all of it where that is nothing.

    With a store, only what it does not hold is read, and nothing posted before
    `since` is returned. Without one the last page read can reach past `since`.
    """
    if store is not None:
        return await _held_activity_since(
            http,
            store,
            season=season,
            league_id=league_id,
            since=since,
            max_age=max_age,
        )

    def reached(page: Sequence[ActivityTopic]) -> bool:
        oldest = page[-1].occurred_at
        return since is not None and oldest is not None and oldest < since

    return await read_activity_until(
        http, season=season, league_id=league_id, reached=reached, max_age=max_age
    )


async def read_transactions(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    scoring_period: int | None = None,
    max_age: float = DEFAULT_MAX_AGE,
) -> tuple[Transaction, ...]:
    """The transactions the reading session may see in one scoring period,
    oldest first.

    ESPN answers for one period per request: the current one, or the one
    `scoring_period` names. Given several periods it answers for the first
    alone, and it ignores a period set in the fantasy filter, so reading
    several weeks takes a read per week.

    This is one account's history rather than the league's: another team's
    pending claim is absent here even when the reading account created the
    league.
    """
    params: dict[str, Any] = {"view": "mTransactions2"}
    if scoring_period is not None:
        params["scoringPeriodId"] = scoring_period
    answer = await http.get_json(
        operation=TRANSACTIONS,
        url=_league_url(season, league_id),
        params=params,
        max_age=max_age,
    )
    return _parsed(TRANSACTIONS, answer.payload, parse_transactions)


async def read_pending_transactions(
    http: EspnHttpClient,
    *,
    season: int,
    league_id: int,
    max_age: float = DEFAULT_MAX_AGE,
    claim_order: bool = False,
) -> tuple[Transaction, ...]:
    """What is still outstanding for the reading session.

    The league address is the one that answers this view; the transactions
    sub-resource returns a zero-byte body for it even where items exist. An
    empty result is the one dependable sign that nothing is outstanding, the
    history view having left every resolved record reading as pending.

    `claim_order` asks for the teams beside it, which is what makes ESPN fill
    in each claim's place in its team's order, at the cost of a larger answer;
    the pending view alone reports none.
    """
    views = ["mPendingTransactions", "mTeam"] if claim_order else "mPendingTransactions"
    answer = await http.get_json(
        operation=PENDING_TRANSACTIONS,
        url=_league_url(season, league_id),
        params={"view": views},
        max_age=max_age,
    )
    return _parsed(PENDING_TRANSACTIONS, answer.payload, parse_pending_transactions)
