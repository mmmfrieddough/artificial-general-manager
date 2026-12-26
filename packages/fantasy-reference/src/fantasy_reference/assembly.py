"""The canonical state one outer turn is oriented from, and how it answered.

Assembly rebuilds the league, its rosters, every player's figures, and the NFL's
news from the recorder's history alone.
"""

import sqlite3
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, NamedTuple

from espn_fantasy import (
    ActivityTopic,
    League,
    LeagueSchedule,
    NflSeasonSchedule,
    Player,
    Roster,
    Team,
    Transaction,
)
from fantasy_data import (
    Headline,
    NflTransaction,
    recorded_headline,
    transaction_days,
)
from fantasy_data.playing import lines_before_pulled, roster_health
from fantasy_engine import (
    PeriodResult,
    SeasonOdds,
    largest_surprises,
)
from fantasy_state import (
    ACTIVITY,
    HEADLINES,
    HEADLINES_EVERY,
    INACTIVES,
    LEAGUE,
    LIVE,
    MATCHUPS,
    MISSED,
    NFL_SCHEDULE,
    NFL_TRANSACTIONS,
    NFL_TRANSACTIONS_EVERY,
    POLL_INTERVAL,
    POSITIONS,
    ROSTERS,
    SEASON_RUNS,
    TEMPLATE,
    WAIVERS,
    Attempt,
    Installation,
    SeasonReads,
    SqliteHistory,
    activity_at,
    latest_read,
    league_at,
    nfl_schedule_at,
    pending_at,
    played_out_weeks,
    players_at,
    projections_moved,
    rosters_at,
    schedule_at,
    scoring,
    season_runner,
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

ACTIVITY_FEED = "league activity feed"
FANTASY_SCHEDULE = "fantasy schedule"

RECORDED_LIMIT = 86400.0
"""Seconds past which what the recorder last read is too old to show."""


@dataclass(frozen=True, slots=True)
class SourceNote:
    """One dataset not shown as it stands now, and why."""

    dataset: str
    detail: str
    retrieved_at: datetime | None = None
    """When what is shown in its place was read, and nothing where nothing is
    shown."""


@dataclass(frozen=True, slots=True)
class Inactives:
    """The official game-day lists read for the week. A club with none is
    unknown, and not a club whose every player is available."""

    lists: Mapping[str, Sequence[Sequence[str]]]
    """Each player's name and position, by ESPN's abbreviation for the club."""

    unreadable: bool = False
    """Whether the latest look for lists failed, in whole or for one of them."""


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
    unavailable: str | None
    """Why there are no odds, and nothing where there are."""

    current: season_runner.Snapshot | None = None
    previous: season_runner.Snapshot | None = None
    changed: tuple[str, ...] = ()
    preliminary: bool = False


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
    season: SeasonOutlook | None = None
    """Every team's season odds, or why there are none. Nothing where
    the league itself was not read."""

    notes: tuple[SourceNote, ...] = ()
    projection_changes: Mapping[int, datetime] = field(default_factory=dict)
    """When the projection a player on this team carries now was first read, by
    player id."""

    matchups_behind: bool = False
    """Whether the league was read again since its matchups were, as it is for
    the moment between the two reads of a poll."""

    @property
    def figures_stored(self) -> bool:
        """Whether the figures are older than the recorder's latest polls."""
        return any(
            note.dataset == PLAYER_FIGURES and note.retrieved_at is not None
            for note in self.notes
        )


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
    headlines: tuple[Headline, ...] | None = None
    nfl_moves: tuple[NflTransaction, ...] | None = None
    inactives: Inactives | None = None
    matchups_behind: bool = False
    attempt: int = 0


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
    at: int | None = None,
) -> _Recorded:
    """The league, its standings, transactions, activity feed, schedule, and
    rosters, the NFL's schedule and news, and every player's figures, as the
    recorder last kept them, or as of attempt `at`, with a note for each one it
    has not read lately."""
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
        OFFICIAL_INACTIVES,
    )
    datasets = (NFL_SCHEDULE, NFL_HEADLINES, NFL_MOVES, *league_datasets)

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
        # The season odds are shown only for the attempt they were prepared
        # for, which a live game kept since does not replace.
        if at is None:
            latest = history.latest_attempt(but=LIVE)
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
        ranked = history.last_kept(source=HEADLINES, season=season, at=at)
        filed = history.last_kept(source=NFL_TRANSACTIONS, season=season, at=at)
        # Whatever came of it: most of the week there is no list to read, and
        # those kept stand whether or not the latest look read another.
        looked = history.last_attempt(source=INACTIVES, at=at)
        behind = scores_behind(history, installation, at=at)
    except (sqlite3.Error, KeyError, TypeError, ValueError) as failure:
        unshown(datasets, f"what the recorder kept could not be read: {failure!r}")
        return _Recorded()

    def part[T](
        dataset: str,
        read: Attempt | None,
        rebuild: Callable[[], T | None],
        *,
        every: int = POLL_INTERVAL,
    ) -> T | None:
        """What `read` gave, with a note where it is not recent for a source
        read `every` so many seconds, and nothing where there was no such read
        or it cannot be rebuilt."""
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
        elif now.timestamp() - read.finished_at > MISSED * every:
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
    headlines = part(
        NFL_HEADLINES,
        ranked,
        lambda: tuple(
            recorded_headline(headline_id, record)
            for headline_id, record in history.headlines_at(season=season, at=at)
        ),
        every=HEADLINES_EVERY,
    )
    nfl_moves = part(
        NFL_MOVES,
        filed,
        lambda: tuple(
            NflTransaction(date.fromisoformat(day), club_id, club, description)
            for day, club_id, club, description in history.nfl_transactions_at(
                season=season, since=transaction_days(now)[0].isoformat(), at=at
            )
        ),
        every=NFL_TRANSACTIONS_EVERY,
    )
    league_read = current(
        None if recorded is None else recorded.read, "the league", league_datasets
    )
    if recorded is None or league_read is None:
        return _Recorded(nfl=nfl, headlines=headlines, nfl_moves=nfl_moves)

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
            # Shown without its locks, every player would read as unlocked.
            lambda: (
                rosters_at(
                    history,
                    players=figures,
                    week=league.current_scoring_period,
                    **where,
                )
                if history.league_state(**where, kind="locks")
                else None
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
        headlines=headlines,
        nfl_moves=nfl_moves,
        inactives=part(
            OFFICIAL_INACTIVES,
            looked,
            lambda: Inactives(
                {
                    club: versions[-1]
                    for club, versions in history.inactive_lists(
                        season=season, week=league.current_scoring_period, at=at
                    ).items()
                },
                unreadable=looked is not None and looked.outcome == "failed",
            ),
        ),
        attempt=at,
        matchups_behind=behind,
    )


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


def season_reads(recorded: _Recorded, *, now: datetime) -> SeasonReads:
    """What the season model plays the league out from, as `recorded_league` gives
    it. One it cannot play out is refused."""
    league, schedule, teams, nfl = (
        recorded.league,
        recorded.schedule,
        recorded.teams,
        recorded.nfl,
    )
    assert league is not None
    assert schedule is not None
    assert teams is not None
    assert nfl is not None
    refused = unsupported(league)
    if refused is not None:
        raise ValueError(refused)
    if recorded.rosters is None:
        raise ValueError(f"the {ROSTERS} were not read")
    if recorded.pending is None:
        raise ValueError("the outstanding transactions were not read")

    players = [entry.player for roster in recorded.rosters for entry in roster.entries]
    health = roster_health(
        recorded.rosters,
        players,
        schedule=nfl,
        season=league.season,
        period=league.current_scoring_period,
        now=now,
        at=recorded.attempt,
    )
    before = lines_before_pulled(
        players,
        health=health,
        season=league.season,
        weeks=played_out_weeks(schedule),
        rules=scoring(league.scoring_rules),
        at=recorded.attempt,
    )
    return SeasonReads(
        league=league,
        schedule=schedule,
        teams=teams,
        rosters=recorded.rosters,
        figures=players,
        nfl=nfl,
        now=now,
        if_plays={key: week.stats for key, week in before.items()},
        health=health,
        trades=under_review(recorded.pending),
    )


def scores_behind(
    history: SqliteHistory, installation: Installation, *, at: int
) -> bool:
    """Whether the league was asked for since its matchups were last read. Each read
    of the league is followed by one of its matchups."""
    asked = history.last_attempt(source=LEAGUE, at=at)
    scored = latest_read(
        history,
        source=MATCHUPS,
        season=installation.season,
        league_id=installation.league_id,
        at=at,
    )
    return asked is not None and (
        scored is None or scored.attempt_id < asked.attempt_id
    )


def recorded_league(
    history: SqliteHistory,
    installation: Installation,
    *,
    now: datetime,
    at: int | None = None,
) -> _Recorded | None:
    """The league as last kept, or as of attempt `at`, and nothing where a part
    the season model needs is missing or its poll is still being kept."""
    found = _recorded([], history, installation, now=now, at=at)
    if (
        found.matchups_behind
        or found.league is None
        or found.teams is None
        or found.schedule is None
        or found.nfl is None
    ):
        return None
    return found


def prepare(installation: Installation, history: SqliteHistory) -> None:
    """Prepare on the worker. Even a cold lineup search leaves rendering free."""
    now = datetime.now(UTC)
    recorded = recorded_league(history, installation, now=now)
    if recorded is None:
        return
    try:
        season_runner.submit(
            season_stages(season_reads(recorded, now=now)).season,
            season=installation.season,
            league=installation.league_id,
            observed=now,
            attempt=recorded.attempt,
        )
    except ValueError as refused:
        season_runner.unavailable(
            installation.season, installation.league_id, recorded.attempt, str(refused)
        )


def _outlook(league: League, attempt: int) -> SeasonOutlook:
    try:
        found, current = season_runner.baseline(
            league.season, league.league_id, attempt
        )
    except sqlite3.Error:
        found, current = None, False
    except ValueError as failure:
        return SeasonOutlook(str(failure))
    pending = "no current estimate yet"
    if found is None:
        return SeasonOutlook(pending)
    result = found.current
    if not current:
        previous = (
            result
            if result.estimate and result.estimate.runs >= SEASON_RUNS
            else found.previous
        )
        return SeasonOutlook(pending, previous=previous)
    odds = result.estimate
    assert odds is None or isinstance(odds, SeasonOdds)
    return SeasonOutlook(
        None if odds else pending,
        result,
        found.previous,
        found.changed,
        odds is None or odds.runs < SEASON_RUNS,
    )


def assemble(installation: Installation, recorded: SqliteHistory | None) -> Snapshot:
    """The league as the recorder last kept it, without letting one part that
    cannot be read cost the rest."""
    # One clock for the turn, so the tape's window and the assembled time cannot
    # disagree about when this snapshot is.
    run_at = datetime.now(UTC)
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
        headlines,
        nfl_moves,
        inactives,
        matchups_behind,
        attempt,
    ) = _recorded(notes, recorded, installation, now=run_at)
    roster = next(
        (one for one in rosters or () if one.team_id == installation.team_id), None
    )
    tape = None if history is None else material(history, feed or (), now=run_at)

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
            season = SeasonOutlook(f"the {missing} was not read")
        else:
            season = _outlook(league, attempt)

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
        inactives=inactives,
        tape=tape,
        headlines=headlines,
        nfl_moves=nfl_moves,
        surprises=surprises,
        season=season,
        notes=tuple(notes),
        projection_changes=changes,
        matchups_behind=matchups_behind,
    )
