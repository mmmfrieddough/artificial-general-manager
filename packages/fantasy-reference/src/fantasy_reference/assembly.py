"""The canonical state one outer turn is oriented from, and how it answered.

Assembly rebuilds the league, its rosters, and every player's figures from the
recorder's history, and reads live only the headlines, the NFL's transactions,
the official inactives, and how far each game has gone. It calls no MCP.
"""

import asyncio
import sqlite3
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, NamedTuple

import httpx
from espn_fantasy import (
    ActivityTopic,
    League,
    LeagueSchedule,
    MatchupSide,
    NflGame,
    NflSeasonSchedule,
    Player,
    Roster,
    RosterEntry,
    StatLine,
    Team,
    TeamWeekKind,
    Transaction,
)
from espn_fantasy.games_feed import read_games_played
from espn_fantasy.transport import (
    EspnTransportError,
)
from fantasy_data import (
    Headline,
    InactiveGame,
    InactiveState,
    NflTransaction,
    PageClient,
    SourceError,
    current_state,
    games_for,
    read_current_inactives,
    read_headlines,
    read_nfl_transactions,
)
from fantasy_data.playing import lines_before_pulled, roster_health
from fantasy_engine import (
    PeriodResult,
    SeasonOdds,
    Starter,
    WeekGame,
    WinChance,
    largest_surprises,
    season_odds,
    starter_in_week,
    win_chance,
)
from fantasy_state import (
    ACTIVITY,
    LEAGUE,
    MATCHUPS,
    NFL_SCHEDULE,
    POLL_INTERVAL,
    POSITIONS,
    ROSTERS,
    SEASON_RUNS,
    SEASON_SEED,
    TEMPLATE,
    WAIVERS,
    Attempt,
    Installation,
    Participation,
    SeasonReads,
    SqliteHistory,
    activity_at,
    espn_availability,
    espn_participation,
    latest_read,
    league_at,
    model_version,
    nfl_schedule_at,
    pending_at,
    played_out_weeks,
    players_at,
    projections_moved,
    rosters_at,
    schedule_at,
    scoring,
    season_stages,
    teams_at,
    transactions_at,
    turnover,
    under_review,
    unsupported,
)

from .tape import WINDOW, Tape, material

PLAYER_FIGURES = "player figures"
OFFICIAL_INACTIVES = "official inactives"
NFL_HEADLINES = "NFL headlines"
NFL_MOVES = "NFL transactions"
GAMES_PLAYED = "games played"

ACTIVITY_FEED = "league activity feed"
FANTASY_SCHEDULE = "fantasy schedule"

RECORDED_CURRENT = 2 * POLL_INTERVAL
"""Seconds within which the recorder's latest read of the league is current. It
reads the league every poll, so one poll running late is not news."""

RECORDED_LIMIT = 86400.0
"""Seconds past which what the recorder last read is too old to show."""

BUDGET = 10.0
"""Seconds the sources are given before whatever has not answered is left out.
The plugin running this stops it at a longer budget of its own, which has to
leave room for starting it and rendering on top of this."""

OUT_OF_TIME = "not answered within this turn's budget"


@dataclass(frozen=True, slots=True)
class SourceNote:
    """One dataset not shown as it stands now, and why."""

    dataset: str
    detail: str
    retrieved_at: datetime | None = None
    """When what is shown in its place was read, and nothing where nothing is
    shown."""


def _stored(notes: Sequence[SourceNote], dataset: str) -> bool:
    return any(
        note.dataset == dataset and note.retrieved_at is not None for note in notes
    )


@dataclass(frozen=True, slots=True)
class Inactives:
    """The official game-day lists as far as this turn could read them.

    `state` is the whole answer and `games` only what it found. Nothing
    published and nothing readable are both unknown, and a caller that reads an
    empty `games` without reading `state` turns either into every player being
    available.
    """

    state: InactiveState
    games: tuple[InactiveGame, ...]


@dataclass(frozen=True, slots=True)
class Surprise:
    player: Player
    result: PeriodResult


@dataclass(frozen=True, slots=True)
class RecentSurprises:
    """The players furthest from their projection in the last finished period."""

    scoring_period: int
    above: tuple[Surprise, ...]
    below: tuple[Surprise, ...]


@dataclass(frozen=True, slots=True)
class SeasonOutlook:
    odds: SeasonOdds | None
    unavailable: str | None
    """Why there are no odds this turn, and nothing where there are."""

    model: str | None = None
    """The version of the model that computed the odds."""


@dataclass(frozen=True)
class Snapshot:
    """One outer turn's view of the league.

    A dataset is nothing where it could not be read, and `notes` says why.
    """

    run_at: datetime
    installation: Installation | None
    league: League | None = None
    teams: tuple[Team, ...] | None = None
    nfl: NflSeasonSchedule | None = None
    roster: Roster | None = None
    figures: Mapping[int, Player] | None = None
    """Every player by id, with his projections and latest results."""

    schedule: LeagueSchedule | None = None
    pending: tuple[Transaction, ...] | None = None
    inactives: Inactives | None = None
    tape: Tape | None = None
    headlines: tuple[Headline, ...] | None = None
    nfl_moves: tuple[NflTransaction, ...] | None = None
    surprises: RecentSurprises | None = None
    win_chance: WinChance | None = None
    """That this installation's team wins the period in progress, calculated
    from the spread around ESPN's projections."""

    season: SeasonOutlook | None = None
    """Every team's season odds, or why there are none this turn. Nothing where
    the league itself was not read."""

    notes: tuple[SourceNote, ...] = ()
    projection_changes: Mapping[int, datetime] = field(default_factory=dict)
    """When the projection a player on this team carries now was first read, by
    player id."""

    @property
    def figures_stored(self) -> bool:
        """Whether the figures are older than the recorder's latest polls."""
        return _stored(self.notes, PLAYER_FIGURES)


class _Recorded(NamedTuple):
    """What the turn reads from the history, each part nothing where it could
    not be read."""

    league: League | None = None
    teams: tuple[Team, ...] | None = None
    pending: tuple[Transaction, ...] | None = None
    history: tuple[Transaction, ...] | None = None
    feed: tuple[ActivityTopic, ...] | None = None
    schedule: LeagueSchedule | None = None
    nfl: NflSeasonSchedule | None = None
    figures: Mapping[int, Player] | None = None
    rosters: tuple[Roster, ...] | None = None
    changes: Mapping[int, datetime] = {}


def _window_periods(league: League) -> range:
    """Every period the tape's window can reach, a period being a week."""
    reach = WINDOW // timedelta(weeks=1) + 1
    current = league.current_scoring_period
    return range(max(league.first_scoring_period, current - reach + 1), current + 1)


def _recorded(
    notes: list[SourceNote],
    history: SqliteHistory | None,
    installation: Installation,
    *,
    now: datetime,
) -> _Recorded:
    """The league, its standings, transactions, activity feed, schedule, and
    rosters, the NFL's schedule, and every player's figures, as the recorder
    last kept them, with a note for each one it has not read lately."""
    league_datasets = (
        WAIVERS,
        PLAYER_FIGURES,
        ROSTERS,
        "league settings",
        "standings",
        "outstanding transactions",
        "transaction history",
        ACTIVITY_FEED,
        FANTASY_SCHEDULE,
    )
    datasets = (NFL_SCHEDULE, *league_datasets)

    def unshown(unread: Sequence[str], detail: str) -> None:
        notes.extend(SourceNote(dataset, detail) for dataset in unread)

    def current(
        read: Attempt | None, source: str, given: Sequence[str]
    ) -> Attempt | None:
        """The read where it is recent enough to show, and otherwise nothing,
        with a note on each dataset it would have given."""
        if read is None:
            unshown(given, f"the recorder has not read {source} yet")
        elif now.timestamp() - read.finished_at > RECORDED_LIMIT:
            unshown(given, f"the recorder has not read {source} in over a day")
        else:
            return read
        return None

    if history is None:
        unshown(datasets, "the recorder's history could not be opened")
        return _Recorded()
    season = installation.season
    try:
        latest = history.latest_attempt()
        at = 0 if latest is None else latest.attempt_id
        where: dict[str, Any] = {
            "season": season,
            "league_id": installation.league_id,
            "at": at,
        }
        recorded = league_at(history, **where)
        fed = latest_read(history, source=ACTIVITY, **where)
        scored = latest_read(history, source=MATCHUPS, **where)
        rostered = latest_read(history, source=LEAGUE, part=ROSTERS, **where)
        waived = latest_read(history, source=LEAGUE, part=WAIVERS, **where)
        figured = history.last_kept(source=TEMPLATE, season=season, at=at)
        template = history.last_kept(
            source=TEMPLATE, season=season, at=at, part=NFL_SCHEDULE
        )
    except (sqlite3.Error, KeyError, TypeError, ValueError) as failure:
        unshown(datasets, f"what the recorder kept could not be read: {failure!r}")
        return _Recorded()

    def part[T](
        dataset: str, read: Attempt | None, rebuild: Callable[[], T | None]
    ) -> T | None:
        """What `read` gave, with a note where it is not recent, and nothing
        where there was no such read or it cannot be rebuilt."""
        read = current(read, "it", [dataset])
        if read is None:
            return None
        try:
            rebuilt = rebuild()
        except (sqlite3.Error, KeyError, TypeError, ValueError) as failure:
            unshown([dataset], f"what the recorder kept could not be read: {failure!r}")
            return None
        if rebuilt is None:
            unshown([dataset], "the recorder has not read it yet")
        elif now.timestamp() - read.finished_at > RECORDED_CURRENT:
            notes.append(
                SourceNote(
                    dataset,
                    "the recorder has not read it since",
                    retrieved_at=datetime.fromtimestamp(read.finished_at, UTC),
                )
            )
        return rebuilt

    nfl = part(
        NFL_SCHEDULE,
        template,
        lambda: nfl_schedule_at(history, season=season, at=at),
    )
    league_read = current(
        None if recorded is None else recorded.read, "the league", league_datasets
    )
    if recorded is None or league_read is None:
        return _Recorded(nfl=nfl)

    league = recorded.league
    periods = _window_periods(league)
    waivers = part(
        WAIVERS, waived, lambda: history.league_state(**where, kind="waiver")
    )
    figures = part(
        PLAYER_FIGURES,
        figured,
        lambda: players_at(history, league=league, waivers=waivers or {}, **where),
    )
    rosters = None
    if figures is None:
        unshown([ROSTERS], f"the {PLAYER_FIGURES} were not read")
    else:
        rosters = part(
            ROSTERS,
            rostered,
            lambda: rosters_at(
                history, players=figures, week=league.current_scoring_period, **where
            ),
        )
    changes: Mapping[int, datetime] = {}
    if rosters is not None and nfl is not None:
        changes = projections_moved(
            history,
            season=season,
            league=league,
            players=[
                entry.player
                for roster in rosters
                if roster.team_id == installation.team_id
                for entry in roster.entries
            ],
            since=turnover(nfl, league.current_scoring_period - 1),
            at=at,
        )
    return _Recorded(
        league=part("league settings", league_read, lambda: league),
        teams=part("standings", league_read, lambda: teams_at(history, **where)),
        pending=part(
            "outstanding transactions",
            league_read,
            lambda: pending_at(history, **where),
        ),
        history=part(
            "transaction history",
            league_read,
            lambda: tuple(
                record
                for record in transactions_at(history, **where)
                if record.scoring_period in periods
            ),
        ),
        feed=part(
            ACTIVITY_FEED,
            fed,
            lambda: activity_at(history, **where),
        ),
        schedule=part(
            FANTASY_SCHEDULE,
            scored,
            lambda: schedule_at(history, **where),
        ),
        nfl=nfl,
        figures=figures,
        rosters=rosters,
        changes=changes,
    )


async def _answered[T](
    notes: list[SourceNote],
    deadline: float,
    dataset: str,
    read: Awaitable[T],
    refusals: tuple[type[Exception], ...],
) -> T | None:
    """What a source with no stored copy answers in time, or a note saying why
    it did not."""
    try:
        async with asyncio.timeout_at(deadline):
            return await read
    except TimeoutError:
        detail = OUT_OF_TIME
    except refusals as refused:
        detail = str(refused)
    notes.append(SourceNote(dataset, detail))
    return None


_FOOTBALL_REFUSALS = (SourceError, OSError, sqlite3.Error)


async def _official_inactives(
    notes: list[SourceNote],
    deadline: float,
    client: PageClient,
    *,
    season: int,
    week: int,
) -> Inactives | None:
    """Every club's list for this week, or a note saying the source refused.

    Scoped to the week before anything else sees it: an article for a wave that
    has been played stays in the provider's index for days, and its lists stay
    true about the games they were filed for and about no others.
    """
    reports = await _answered(
        notes,
        deadline,
        OFFICIAL_INACTIVES,
        read_current_inactives(client, observed_at=datetime.now(UTC)),
        _FOOTBALL_REFUSALS,
    )
    if reports is None:
        return None
    return Inactives(
        state=current_state(reports),
        games=games_for(reports, season=season, week=week),
    )


async def _headlines(
    notes: list[SourceNote], deadline: float, client: PageClient
) -> tuple[Headline, ...] | None:
    read = await _answered(
        notes, deadline, NFL_HEADLINES, read_headlines(client), _FOOTBALL_REFUSALS
    )
    return None if read is None else read.items


async def _nfl_moves(
    notes: list[SourceNote], deadline: float, client: PageClient, *, run_at: datetime
) -> tuple[NflTransaction, ...] | None:
    read = await _answered(
        notes,
        deadline,
        NFL_MOVES,
        read_nfl_transactions(client, now=run_at),
        _FOOTBALL_REFUSALS,
    )
    return None if read is None else read.items


def _projected(player: Player, *, season: int, scoring_period: int) -> float | None:
    line = player.pregame_projection(season=season, scoring_period=scoring_period)
    return None if line is None else line.points


def _period_result(
    player: Player, *, season: int, scoring_period: int
) -> PeriodResult | None:
    position = POSITIONS.get(player.default_position_id)
    projection = _projected(player, season=season, scoring_period=scoring_period)
    actual = player.weekly_result(season=season, scoring_period=scoring_period)
    if (
        position is None
        or projection is None
        or actual is None
        or actual.points is None
    ):
        return None
    return PeriodResult(
        player_id=player.player_id,
        position=position,
        projection=projection,
        actual=actual.points,
    )


def _surprises(
    figures: Mapping[int, Player], *, season: int, period: int
) -> RecentSurprises | None:
    """The finished period's largest surprises, and nothing where no player has
    both a projection and a result for it, as before its results are read."""
    results = [
        result
        for player in figures.values()
        if (result := _period_result(player, season=season, scoring_period=period))
        is not None
    ]
    if not results:
        return None
    chosen = largest_surprises(results)
    return RecentSurprises(
        scoring_period=period,
        above=tuple(Surprise(figures[one.player_id], one) for one in chosen.above),
        below=tuple(Surprise(figures[one.player_id], one) for one in chosen.below),
    )


def _starting(roster: Roster, starting: Mapping[int, int]) -> list[RosterEntry]:
    return [entry for entry in roster.entries if entry.lineup_slot_id in starting]


def _games(
    entries: Iterable[RosterEntry], nfl: NflSeasonSchedule, *, week: int
) -> list[NflGame]:
    return [
        game
        for entry in entries
        if (game := nfl.team_week(entry.player.pro_team_id, week).game) is not None
    ]


def _points(line: StatLine | None) -> float | None:
    return None if line is None else line.points


def _starter(
    entry: RosterEntry,
    nfl: NflSeasonSchedule,
    played: Mapping[int, float],
    *,
    week: int,
    now: datetime,
) -> Starter | None:
    player = entry.player
    position = POSITIONS.get(player.default_position_id)
    team_week = nfl.team_week(player.pro_team_id, week)
    if position is None or team_week.kind is TeamWeekKind.UNKNOWN:
        return None
    game = team_week.game
    return starter_in_week(
        position,
        projection=_points(entry.projection),
        points=_points(entry.result),
        ruled_out=espn_participation(espn_availability(player, observed_at=now).status)
        is Participation.EXCLUDED,
        game=None
        if game is None
        else WeekGame(
            club=player.pro_team_id,
            facing=game.opponent_of(player.pro_team_id),
            share_played=played.get(game.game_id),
        ),
    )


def _lineup(
    roster: Roster,
    starting: Mapping[int, int],
    nfl: NflSeasonSchedule,
    played: Mapping[int, float],
    *,
    week: int,
    now: datetime,
) -> list[Starter] | None:
    starters = []
    for entry in _starting(roster, starting):
        starter = _starter(entry, nfl, played, week=week, now=now)
        if starter is None:
            return None
        starters.append(starter)
    return starters


def _matchup_chance(
    yours: Roster,
    theirs: Roster,
    sides: tuple[MatchupSide, MatchupSide],
    *,
    starting: Mapping[int, int],
    nfl: NflSeasonSchedule,
    week: int,
    played: Mapping[int, float],
    now: datetime,
) -> WinChance | None:
    """The chance `yours` wins, centred on ESPN's live projection for each
    of `sides`, or nothing where either side's figures are incomplete."""
    side_points, opponent_points = (side.projected_points for side in sides)
    if side_points is None or opponent_points is None:
        return None
    side = _lineup(yours, starting, nfl, played, week=week, now=now)
    opponent = _lineup(theirs, starting, nfl, played, week=week, now=now)
    if side is None or opponent is None:
        return None
    return win_chance(
        side, opponent, side_points=side_points, opponent_points=opponent_points
    )


async def _your_win_chance(
    notes: list[SourceNote],
    deadline: float,
    site: httpx.AsyncClient,
    installation: Installation,
    *,
    league: League,
    schedule: LeagueSchedule,
    nfl: NflSeasonSchedule,
    yours: Roster,
    rosters: Sequence[Roster],
    now: datetime,
) -> WinChance | None:
    """Calculated for a period covering one week, the week the league is on.

    A period covering two would need both weeks' lineups, and nothing says
    whether ESPN's live projection for one spans them.
    """
    week = league.current_scoring_period
    sides = schedule.meeting(installation.team_id, scoring_period=week)
    if sides is None:
        return None
    theirs = next(
        (roster for roster in rosters if roster.team_id == sides[1].team_id), None
    )
    if theirs is None:
        return None
    starting = league.roster.starting_slot_counts
    entries = [*_starting(yours, starting), *_starting(theirs, starting)]
    played = await _answered(
        notes,
        deadline,
        GAMES_PLAYED,
        read_games_played(site, _games(entries, nfl, week=week), now=now),
        (EspnTransportError, OSError),
    )
    if played is None:
        return None
    return _matchup_chance(
        yours,
        theirs,
        sides,
        starting=starting,
        nfl=nfl,
        week=week,
        played=played,
        now=now,
    )


def _season(
    deadline: float,
    *,
    league: League,
    schedule: LeagueSchedule,
    teams: Sequence[Team],
    nfl: NflSeasonSchedule,
    rosters: Sequence[Roster] | None,
    pending: Sequence[Transaction] | None,
    now: datetime,
) -> SeasonOutlook:
    """Played out from every roster, every trade under review, and every
    remaining week's projections."""
    refused = unsupported(league)
    if refused is not None:
        return SeasonOutlook(None, refused)
    if rosters is None:
        return SeasonOutlook(None, f"the {ROSTERS} were not read")
    if pending is None:
        return SeasonOutlook(None, "the outstanding transactions were not read")

    # The calculation is a second or two of work nothing can interrupt, so it
    # starts only while the turn still has the time it was budgeted.
    if asyncio.get_running_loop().time() > deadline:
        return SeasonOutlook(None, OUT_OF_TIME)
    held = [entry for roster in rosters for entry in roster.entries]
    players = [entry.player for entry in held]
    health = roster_health(
        rosters,
        players,
        schedule=nfl,
        season=league.season,
        period=league.current_scoring_period,
        now=now,
    )
    before = lines_before_pulled(
        [
            player
            for player in players
            if (his := health.get(player.player_id)) is not None
            and his.absence is not None
        ],
        season=league.season,
        weeks=played_out_weeks(schedule),
        rules=scoring(league.scoring_rules),
    )
    try:
        stages = season_stages(
            SeasonReads(
                league=league,
                schedule=schedule,
                teams=teams,
                rosters=rosters,
                figures=players,
                nfl=nfl,
                now=now,
                if_plays={key: week.stats for key, week in before.items()},
                health=health,
                trades=under_review(pending),
            )
        )
        odds = season_odds(stages.season, runs=SEASON_RUNS, seed=SEASON_SEED)
    except ValueError as failure:
        return SeasonOutlook(None, str(failure))
    return SeasonOutlook(odds, None, model_version())


async def assemble(
    installation: Installation,
    football: PageClient | None = None,
    site: httpx.AsyncClient | None = None,
    recorded: SqliteHistory | None = None,
) -> Snapshot:
    """The league as the recorder last kept it, with what is still read live,
    without letting one refusal cost the rest."""
    # One clock for the turn, so the tape's window and the assembled time cannot
    # disagree about when this snapshot is.
    run_at = datetime.now(UTC)
    deadline = asyncio.get_running_loop().time() + BUDGET
    notes: list[SourceNote] = []

    (
        league,
        teams,
        pending,
        history,
        feed,
        schedule,
        nfl,
        figures,
        rosters,
        changes,
    ) = _recorded(notes, recorded, installation, now=run_at)
    roster = next(
        (one for one in rosters or () if one.team_id == installation.team_id), None
    )
    tape = None if history is None else material(history, feed or (), now=run_at)

    official = None
    if football is not None and league is not None:
        official = await _official_inactives(
            notes,
            deadline,
            football,
            season=installation.season,
            week=league.current_scoring_period,
        )

    headlines = (
        None if football is None else await _headlines(notes, deadline, football)
    )
    nfl_moves = (
        None
        if football is None
        else await _nfl_moves(notes, deadline, football, run_at=run_at)
    )
    surprises = None
    if (
        league is not None
        and figures is not None
        and league.current_scoring_period > league.first_scoring_period
    ):
        surprises = _surprises(
            figures,
            season=installation.season,
            period=league.current_scoring_period - 1,
        )

    chance = None
    # The time left in each game is read live. Beside points and projections from
    # earlier in the games, it would make an undecided matchup look settled.
    read_lately = not any(
        _stored(notes, dataset)
        for dataset in (FANTASY_SCHEDULE, PLAYER_FIGURES, ROSTERS)
    )
    if (
        league
        and schedule
        and read_lately
        and nfl
        and roster
        and rosters
        and site is not None
    ):
        chance = await _your_win_chance(
            notes,
            deadline,
            site,
            installation,
            league=league,
            schedule=schedule,
            nfl=nfl,
            yours=roster,
            rosters=rosters,
            now=run_at,
        )

    season = None
    if league is not None:
        if teams is None or schedule is None or nfl is None:
            missing = next(
                dataset
                for dataset, read in (
                    ("standings", teams),
                    (FANTASY_SCHEDULE, schedule),
                    (NFL_SCHEDULE, nfl),
                )
                if read is None
            )
            season = SeasonOutlook(None, f"the {missing} was not read")
        else:
            season = _season(
                deadline,
                league=league,
                schedule=schedule,
                teams=teams,
                nfl=nfl,
                rosters=rosters,
                pending=pending,
                now=run_at,
            )

    return Snapshot(
        run_at=run_at,
        installation=installation,
        league=league,
        teams=teams,
        nfl=nfl,
        roster=roster,
        figures=figures,
        schedule=schedule,
        pending=pending,
        inactives=official,
        tape=tape,
        headlines=headlines,
        nfl_moves=nfl_moves,
        surprises=surprises,
        win_chance=chance,
        season=season,
        notes=tuple(notes),
        projection_changes=changes,
    )
