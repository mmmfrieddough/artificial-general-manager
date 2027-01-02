"""Whether a player plays: his chance of sitting his club's coming game, from
ESPN's tag, his club's injury reports, and the inactive lists as recorded."""

import re
import sqlite3
from collections.abc import Collection, Container, Iterable, Mapping, Sequence
from contextlib import AbstractContextManager, closing, nullcontext
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from espn_fantasy import POSITION_NAMES, NflGame, NflSeasonSchedule, Player, Roster
from fantasy_engine import Identity, Position, join_identity, normalized_name
from fantasy_engine.playing_chance import Absence, Health
from fantasy_engine.scoring import ScoringRule as Rule
from fantasy_engine.sit_chance import (
    Injury,
    PracticeLine,
    Tagged,
    reserve_sit_chance,
    sit_chance,
)
from fantasy_engine.sit_chance import Participation as Practice
from fantasy_state import (
    EASTERN,
    POLL_INTERVAL,
    POSITIONS,
    TEMPLATE,
    GameDesignation,
    PracticeParticipation,
    PulledWeek,
    SqliteHistory,
    UnknownSchema,
    WeeklyInjuryReport,
    open_history,
    pulled_weeks,
)

from .injuries import InjuryReport, espn_club, filed_report, find_players


def last_game_before(
    player: Player, schedule: NflSeasonSchedule, *, week: int
) -> NflGame | None:
    return next(
        (
            game
            for earlier in range(week - 1, 0, -1)
            if (game := schedule.team_week(player.pro_team_id, earlier).game)
        ),
        None,
    )


def missed_game(player: Player, game: NflGame | None, *, season: int) -> bool:
    """Whether his club played this game without him."""
    if game is None:
        return False
    result = player.weekly_result(season=season, scoring_period=game.scoring_period)
    # ESPN lists a game he missed as a result with nothing in it, and one rebuilt
    # from the history does not say which game it was.
    return (
        result is None
        or not result.components
        or result.game_id not in (None, game.game_id)
    )


def status_of(designation: str | None) -> str:
    return "ACTIVE" if designation in (None, "NORMAL") else designation


_PRACTICE: Mapping[PracticeParticipation, Practice] = {
    PracticeParticipation.FULL: "full",
    PracticeParticipation.LIMITED: "limited",
    PracticeParticipation.DID_NOT_PARTICIPATE: "did_not_participate",
}

_PRACTICE_WORDS: Mapping[Practice, str] = {
    "full": "practiced fully",
    "limited": "limited in practice",
    "did_not_participate": "did not practice",
}


_DESIGNATED: Mapping[GameDesignation, str | None] = {
    GameDesignation.QUESTIONABLE: "QUESTIONABLE",
    GameDesignation.DOUBTFUL: "DOUBTFUL",
    GameDesignation.OUT: "OUT",
    GameDesignation.NONE: None,
}
"""A club's designation in ESPN's words. On the final report, no status clears
him."""

_REPORTED = frozenset(_DESIGNATED) - {GameDesignation.NONE}

RULED_OUT_BY_ESPN = frozenset({"OUT", "INJURY_RESERVE", "SUSPENSION"})


@dataclass(frozen=True, slots=True)
class RecordedWeek:
    """What the recorder kept of a week's injury news. Nothing is kept where the
    record cannot be read, and each report then reads as not yet in."""

    reports: Mapping[str, InjuryReport] = field(default_factory=dict)
    """Each club's own report as it stands, by ESPN's abbreviation: its latest
    practice report, or its final one once that is in."""

    first_filed: Mapping[str, datetime] = field(default_factory=dict)
    """When each club's first practice report of the week was kept."""

    last_filed: Mapping[str, datetime] = field(default_factory=dict)
    """When each club's filing as it stands was kept."""

    tags: Mapping[int, tuple[str, datetime | None, datetime | None]] = field(
        default_factory=dict
    )
    """Each player's latest status as kept, when it was set, and since when he
    has carried any tag without a break: each nothing where it reaches back to
    when the recorder first saw him."""

    last_read: datetime | None = None
    """The recorder's latest read of ESPN's tags."""

    listings: Mapping[int, Mapping[str, Any]] = field(default_factory=dict)
    """Each tagged player's entry on ESPN's injury listings as it stands."""

    inactive: Mapping[str, tuple[tuple[Identity, ...], ...]] = field(
        default_factory=dict
    )
    """Each club's inactive list for the week in every version kept, oldest
    first, for the clubs whose list is out."""


def _reading(
    history: SqliteHistory | None,
) -> AbstractContextManager[SqliteHistory]:
    """The history given, left open, or the installation's own."""
    if history is not None:
        return nullcontext(history)
    return closing(open_history(readonly=True))


def _by_club(report: InjuryReport) -> dict[str, InjuryReport]:
    rows: dict[str, list[WeeklyInjuryReport]] = {}
    for row in report.rows:
        rows.setdefault(row.team, []).append(row)
    return {club: replace(report, rows=tuple(listed)) for club, listed in rows.items()}


def recorded_week(
    *,
    season: int,
    week: int,
    tagged: Collection[int],
    now: datetime,
    at: int | None = None,
    history: SqliteHistory | None = None,
) -> RecordedWeek:
    """The week's injury news as the recorder had it at attempt `at`, its latest
    where none is given."""
    try:
        with _reading(history) as kept:
            if at is None:
                latest = kept.latest_attempt()
                if latest is None:
                    return RecordedWeek()
                at = latest.attempt_id
            filings = kept.filings_at(season=season, week=week, at=at)
            filed = kept.filing_times(season=season, week=week, at=at)
            changes = (
                kept.player_changes(season=season, player_ids=tagged, until=at)
                if tagged
                else ()
            )
            reads = kept.read_between(source=TEMPLATE, season=season, until=at)
            listings = kept.injury_listings_at(season=season, player_ids=tagged, at=at)
            inactive = kept.inactive_lists(season=season, week=week, at=at)
    except (OSError, UnknownSchema, sqlite3.Error):
        return RecordedWeek()
    report = filed_report(filings, season=season, week=week, observed_at=now)
    seen: dict[int, list[tuple[str, float]]] = {}
    for change in changes:
        seen.setdefault(change.player_id, []).append(
            (status_of(change.injury_status), change.seen_at)
        )
    return RecordedWeek(
        reports=_by_club(report),
        first_filed={
            espn_club(club): datetime.fromtimestamp(first, UTC)
            for club, (first, _) in filed.items()
        },
        last_filed={
            espn_club(club): datetime.fromtimestamp(latest, UTC)
            for club, (_, latest) in filed.items()
        },
        tags={player_id: _tag_since(statuses) for player_id, statuses in seen.items()},
        last_read=None if reads is None else datetime.fromtimestamp(reads[1], UTC),
        listings=listings,
        inactive={
            club: tuple(
                tuple(
                    Identity(name=name, club=club, position=position)
                    for name, position in listing
                )
                for listing in listings
            )
            for club, listings in inactive.items()
        },
    )


def _tag_since(
    statuses: Sequence[tuple[str, float]],
) -> tuple[str, datetime | None, datetime | None]:
    """His latest status, when it was set, and when he was first tagged in the
    unbroken run of tags it ends, passing over a value the next read took back,
    which is ESPN serving an older version for one poll."""
    runs: list[tuple[str, float]] = []
    for index, (status, at) in enumerate(statuses):
        if runs and runs[-1][0] == status:
            continue
        following = statuses[index + 1] if index + 1 < len(statuses) else None
        if (
            following is not None
            and runs
            and following[0] == runs[-1][0]
            and following[1] - at <= 1.5 * POLL_INTERVAL
        ):
            continue
        runs.append((status, at))
    status, since = runs[-1]
    untagged = [index for index, (value, _) in enumerate(runs) if value == "ACTIVE"]
    listed = (
        runs[untagged[-1] + 1][1] if untagged and untagged[-1] + 1 < len(runs) else None
    )
    return (
        status,
        None if len(runs) == 1 else datetime.fromtimestamp(since, UTC),
        None if listed is None else datetime.fromtimestamp(listed, UTC),
    )


def _report_day(kept: datetime) -> date:
    """The day a practice report is for, which NFL.com's page does not say.
    Clubs file in the afternoon or evening, so one first seen in the morning is
    the day before's."""
    return (kept.astimezone(EASTERN) - timedelta(hours=12)).date()


def _tagged(
    set_at: datetime | None,
    *,
    last_game: NflGame | None,
    first_filed: datetime | None,
) -> Tagged:
    # With no last game, the timing says nothing the rates were measured on.
    if set_at is None or last_game is None or last_game.kickoff is None:
        return Tagged.UNKNOWN
    if (
        set_at.astimezone(EASTERN).date()
        <= last_game.kickoff.astimezone(EASTERN).date()
    ):
        return Tagged.BY_LAST_GAME
    # ESPN takes a club's report into its tags hours before NFL.com's page shows
    # it, so a tag set on the day the report is for came with it.
    if first_filed is not None and set_at.astimezone(EASTERN).date() >= _report_day(
        first_filed
    ):
        return Tagged.FROM_PRACTICE_REPORT
    return Tagged.AFTER_LAST_GAME


_TAGGED_WORDS: Mapping[Tagged, str] = {
    Tagged.BY_LAST_GAME: "tagged by his last game",
    Tagged.AFTER_LAST_GAME: "tagged after his last game",
    Tagged.FROM_PRACTICE_REPORT: "tagged from the week's practice report",
    Tagged.UNKNOWN: "tagged at a time not recorded",
}


def _report_row(
    report: InjuryReport, player: Player, club: str
) -> WeeklyInjuryReport | None:
    """His row on his club's report, where one row joins him."""
    identity = Identity(
        name=player.name,
        club=club,
        position=POSITION_NAMES.get(player.default_position_id),
    )
    found = find_players(report, [identity])
    return found.matched[0].row if found.matched else None


def _active(
    lists: Sequence[Sequence[Identity]], player: Player, club: str
) -> bool | None:
    """Whether he is on the active roster for his game, or nothing until his
    club's inactive list is out or where it cannot say."""
    if not lists:
        return None
    position = POSITION_NAMES.get(player.default_position_id)
    join = join_identity(
        Identity(name=player.name, club=club, position=position), lists[-1]
    )
    if join.matched is not None:
        return False
    # Missing from the list makes him active only where nothing his club has
    # listed this week could be him: a list read short, or his name spelled
    # another way, says nothing about him.
    surname = normalized_name(player.name).split()[-1]
    if join.ambiguous or any(
        normalized_name(one.name).split()[-1] == surname
        and (position is None or one.position in (None, position))
        for listing in lists
        for one in listing
    ):
        return None
    return True


_LAST_HOURS = timedelta(hours=4)


def _tuesday_after(kickoff: datetime) -> date:
    day = kickoff.astimezone(EASTERN).date()
    return day + timedelta(days=(1 - day.weekday()) % 7)


def _practice_line(row: WeeklyInjuryReport) -> PracticeLine | None:
    participation = _PRACTICE.get(row.participation)
    if participation is None:
        return None
    # As in the rates, illness counts only as his primary reason, listed first.
    reason = (row.injury or "").split(",")[0]
    return PracticeLine(participation, illness="illness" in reason.lower())


def questionable_players(
    players: Iterable[Player],
    schedule: NflSeasonSchedule,
    *,
    season: int,
    week: int,
    now: datetime,
    at: int,
    history: SqliteHistory,
) -> frozenset[int]:
    """Those Questionable on their club's final injury report for a week who were
    limited in its last practice or missed it. Nobody is before that report is in."""
    report = filed_report(
        history.filings_at(season=season, week=week, at=at),
        season=season,
        week=week,
        observed_at=now,
    )

    def short(row: WeeklyInjuryReport) -> bool:
        return (
            row.designation is GameDesignation.QUESTIONABLE
            and _PRACTICE.get(row.participation, "full") != "full"
        )

    def surname(name: str) -> str:
        return normalized_name(name).split()[-1]

    clubs = _by_club(report)
    surnames = {surname(row.player_name) for row in report.rows if short(row)}

    def marked(player: Player) -> bool:
        club = schedule.teams.get(player.pro_team_id)
        # Joining every player to his club's report would take a second.
        if (
            club is None
            or club.abbrev not in clubs
            or surname(player.name) not in surnames
        ):
            return False
        row = _report_row(clubs[club.abbrev], player, club.abbrev)
        # A teammate can share his name, and only the position tells them apart.
        position = POSITION_NAMES.get(player.default_position_id)
        return (
            row is not None
            and short(row)
            and (row.position == position or (row.position, position) == ("FB", "RB"))
        )

    return frozenset(player.player_id for player in players if marked(player))


_NO_INJURY = frozenset({"undisclosed", "personal", "coach's decision"})
"""What ESPN types in place of an injury, naming none."""

_MISSED_ILL = re.compile(
    r"\(illness|due to (?:an? )?(?:[\w-]+ )?illness", re.IGNORECASE
)
"""A note giving illness as the reason he missed practice, or the first of
several, rather than naming it after an injury."""


def _injury(listing: Mapping[str, Any]) -> Injury | None:
    """What ESPN lists as wrong with him, or nothing where it names no injury."""
    named = (listing["injury"] or "").lower()
    # A player with no injury keeps an entry for his news, which can recall an
    # old one.
    if not named or listing["status"] != "Questionable":
        return None
    if named in ("concussion", "hamstring"):
        return Injury(named)
    # The note says why he missed a practice, which is not always the injury
    # ESPN lists him with.
    if named == "illness" or _MISSED_ILL.search(listing["note"] or ""):
        return Injury.ILLNESS
    return None if named in _NO_INJURY else Injury.OTHER


def _final_report_in(week: RecordedWeek, abbrev: str | None) -> bool:
    """Whether the club's latest report is its final one, which is the only one
    that carries game statuses. One that gives nobody a status cannot be told
    from a practice report, so ESPN's tags stand until ESPN clears them."""
    filing = None if abbrev is None else week.reports.get(abbrev)
    return filing is not None and any(
        row.designation in _REPORTED for row in filing.rows
    )


_TAG_LAG = timedelta(hours=1)
"""How long ESPN can take to drop the tag of a player just activated."""


def _activation_closed(kickoff: datetime, now: datetime) -> bool:
    """Whether a player ESPN still has on injured reserve was not activated in
    time for this game. Clubs have until 4 PM Eastern the day before it, or the
    same day for a night game other than Sunday's."""
    local = kickoff.astimezone(EASTERN)
    same_day = local.weekday() != 6 and local.hour >= 19
    deadline = datetime.combine(
        local.date() - timedelta(days=0 if same_day else 1), time(16), EASTERN
    )
    return now >= deadline + _TAG_LAG


def _reserve_chance(
    row: WeeklyInjuryReport | None,
    *,
    kickoff: datetime,
    active: bool | None,
    now: datetime,
) -> tuple[float, str]:
    """`coming_chance` for a player ESPN has on injured reserve, `row` being his
    own on his club's report."""
    evidence = ["on injured reserve"]
    if row is None or active is False:
        return 1.0, evidence[0]
    designation = _DESIGNATED.get(row.designation)
    practice = _practice_line(row)
    closed = _activation_closed(kickoff, now)
    if practice is not None:
        evidence.append(_PRACTICE_WORDS[practice.participation])
    if designation is not None:
        evidence.append(f"{designation.lower()} on his club's final report")
    if closed:
        evidence.append("not activated by the deadline")
    chance = reserve_sit_chance(designation, practice=practice, deadline_passed=closed)
    return chance, ", ".join(evidence)


def coming_chance(
    player: Player,
    *,
    last: NflGame | None,
    kickoff: datetime,
    missed: bool,
    pulled: bool,
    week: RecordedWeek,
    schedule: NflSeasonSchedule,
    period: int,
    now: datetime,
) -> tuple[float, str] | None:
    """The chance he sits his club's coming game with the evidence for it, or
    nothing where he is not in doubt."""
    status = status_of(player.injury_status)
    club = schedule.teams.get(player.pro_team_id)
    abbrev = None if club is None else club.abbrev
    active = (
        None
        if abbrev is None
        else _active(week.inactive.get(abbrev, ()), player, abbrev)
    )
    filing = None if abbrev is None else week.reports.get(abbrev)
    filed = None if abbrev is None else week.last_filed.get(abbrev)
    final = _final_report_in(week, abbrev)
    # A Thursday game's reports before its final one estimate practices
    # that were not held, and nothing measured what they say. For a player on
    # injured reserve, being listed at all says his club may activate him.
    thursday = kickoff.astimezone(EASTERN).weekday() == 3
    if not final and thursday and status != "INJURY_RESERVE":
        filing = None
    # Untagged and fresh from playing, he is in doubt only where his
    # club has declared him inactive or its final report designates him.
    untagged = status == "ACTIVE" and not missed and active is not False
    if untagged and not final:
        return None
    row = (
        None
        if filing is None or abbrev is None
        else _report_row(filing, player, abbrev)
    )
    if untagged and (row is None or row.designation not in _REPORTED):
        return None
    if status == "INJURY_RESERVE":
        return _reserve_chance(row, kickoff=kickoff, active=active, now=now)
    held = week.tags.get(player.player_id)
    if held is None:
        set_at = listed_since = None
    elif held[0] == status:
        _, set_at, listed_since = held
    else:
        # Set since the recorder last read ESPN's tags.
        set_at = week.last_read
        listed_since = week.last_read if held[0] == "ACTIVE" else held[2]
    designation = player.injury_status
    # Once his club's final report is in, its designation stands over a
    # tag ESPN set before that filing and has not caught up with; one
    # ESPN set since, such as a game-day downgrade, is the newer news.
    if (
        final
        and row is not None
        and row.designation in _DESIGNATED
        and (set_at is None or filed is None or set_at <= filed)
    ):
        designation = _DESIGNATED[row.designation]
    # A Questionable reads by when ESPN first listed him, whatever tags
    # he has carried since; an Out, by when that Out was set.
    tag = _tagged(
        listed_since if designation == "QUESTIONABLE" else set_at,
        last_game=last,
        first_filed=None if abbrev is None else week.first_filed.get(abbrev),
    )
    # A Thursday game's first report comes the day after his last game,
    # the day ESPN tags that game's injuries, so the day cannot say which
    # a tag was. An Out turns only on whether it predates that game, which
    # the day still says.
    if thursday and (final or designation == "QUESTIONABLE"):
        tag = Tagged.UNKNOWN
    position = POSITIONS.get(player.default_position_id)
    practice = (
        _practice_line(row)
        if row is not None
        and not pulled
        and (
            designation == "QUESTIONABLE"
            or (designation == "OUT" and missed and not final)
        )
        else None
    )
    # Read only where the chance reads it, so that the evidence lists no
    # injury that moved nothing.
    listing = (
        week.listings.get(player.player_id)
        if designation == "QUESTIONABLE"
        and not (missed or pulled or final or position is Position.K)
        else None
    )
    injury = None if listing is None else _injury(listing)
    after_bye = last is not None and last.scoring_period < period - 1
    kickoff_near = kickoff - now <= _LAST_HOURS
    chance = sit_chance(
        designation,
        position=position,
        missed_last_game=missed,
        after_bye=after_bye,
        line_withdrawn=pulled,
        tagged=tag,
        practice=practice,
        injury=injury,
        final_report=final,
        kickoff_near=kickoff_near,
        active=active,
    )
    if chance is None:
        return None
    shown = status_of(designation)
    called = "no designation" if shown == "ACTIVE" else shown.lower()
    evidence = [f"{called}, {'missed' if missed else 'played'} his club's last game"]
    if shown != status:
        evidence.append(f"ESPN still shows {status.lower()}")
    if status != "ACTIVE":
        evidence.append(_TAGGED_WORDS[tag])
    evidence.append("his club's final report in" if final else "no final report seen")
    if active is not None:
        evidence.append("active" if active else "inactive")
    elif kickoff_near:
        evidence.append("kickoff within four hours")
    if after_bye:
        evidence.append("after a bye")
    if practice is not None:
        evidence.append(
            _PRACTICE_WORDS[practice.participation]
            + (" through illness" if practice.illness else "")
        )
    if listing is not None and injury is not None:
        named = "illness" if injury is Injury.ILLNESS else listing["injury"].lower()
        evidence.append(f"ESPN lists {named}")
    if pulled:
        evidence.append("ESPN projects nothing for him")
    if position is Position.QB:
        evidence.append("quarterback")
    elif position is Position.K:
        evidence.append("kicker")
    return chance, ", ".join(evidence)


RESERVE_MINIMUM = 4
"""The club games a player placed on a reserve list must miss."""


def _games(schedule: NflSeasonSchedule, team_id: int) -> list[NflGame]:
    return sorted(
        (game for (club, _), game in schedule.games.items() if club == team_id),
        key=lambda game: game.scoring_period,
    )


def _missed_in_a_row(
    player: Player, games: Sequence[NflGame], *, season: int, week: int
) -> int:
    """His club's latest games without him, as far back as his results go."""
    results = {
        line.surface.scoring_period or 0: bool(line.components)
        for line in player.recent_results(season=season, scoring_period=week)
    }
    latest = max(
        (period for period, played in results.items() if played),
        default=min(results, default=1) - 1,
    )
    return sum(latest < game.scoring_period < week for game in games)


def _season_over(listing: Mapping[str, Any] | None, last: NflGame | None) -> bool:
    """ESPN dates a season-ending absence past his club's last game. A date in
    that game's own week is not one: a player so dated has played it."""
    if listing is None or not listing.get("return_date"):
        return False
    if last is None or last.kickoff is None:
        return False
    returns = date.fromisoformat(listing["return_date"])
    return returns > last.kickoff.astimezone(EASTERN).date() + timedelta(days=6)


def health_of(
    player: Player,
    *,
    sits: float | None,
    week: RecordedWeek,
    schedule: NflSeasonSchedule,
    season: int,
    period: int,
    now: datetime,
    final_report: bool = False,
) -> Health | None:
    """How he stands before his club's coming game, `sits` being his chance of
    sitting it where he is in doubt, and nothing for a position not scored."""
    position = POSITIONS.get(player.default_position_id)
    if position is None:
        return None
    every = _games(schedule, player.pro_team_id)
    over = _season_over(
        week.listings.get(player.player_id), every[-1] if every else None
    )
    status = status_of(player.injury_status)
    last = last_game_before(player, schedule, week=period)
    missed = _missed_in_a_row(player, every, season=season, week=period)
    held = week.tags.get(player.player_id)
    set_at = held[1] if held is not None and held[0] == status else None
    if status == "INJURY_RESERVE":
        # Placed before the record began, he has served at most the games he
        # has missed in a row.
        served = (
            missed
            if set_at is None
            else sum(
                game.scoring_period < period
                and game.kickoff is not None
                and set_at < game.kickoff <= now
                for game in every
            )
        )
        eligible_for = served - RESERVE_MINIMUM
        # A chance of playing means his club may activate him, so he has served
        # his games and may return this season. ESPN can be late with the tag
        # those games are counted from, and with his return date.
        if sits is not None and sits < 1.0:
            eligible_for, over = max(0, eligible_for), False
        absence = (
            Absence.RESERVE
            if eligible_for < 2
            else Absence.RESERVE_PASSED_OVER
            if eligible_for < 5
            else Absence.RESERVE_LONG
        )
        return Health(
            position,
            sits=sits,
            absence=absence,
            reserve_games=max(0, -eligible_for),
            season_over=over,
        )
    # A suspension runs as long as ESPN projects nothing for him.
    if sits is None or status in ("ACTIVE", "SUSPENSION"):
        return Health(position, sits=sits, season_over=over)
    if status in ("OUT", "DOUBTFUL"):
        early = (
            set_at is not None
            and missed == 0
            and last is not None
            and last.kickoff is not None
            and last.kickoff < set_at
            and set_at.astimezone(EASTERN).date() <= _tuesday_after(last.kickoff)
        )
        if early:
            absence = Absence.RULED_OUT_EARLY
        elif status == "DOUBTFUL":
            absence = Absence.DOUBTFUL
        elif missed == 0:
            absence = Absence.OUT
        elif missed == 1:
            absence = Absence.OUT_MISSED_ONE
        elif missed < 4:
            absence = Absence.OUT_MISSED_TWO
        else:
            absence = Absence.OUT_MISSED_FOUR
    else:
        absence = Absence.QUESTIONABLE if final_report else Absence.QUESTIONABLE_EARLY
    return Health(position, sits=sits, absence=absence, season_over=over)


def health_by_player(
    players: Sequence[Player],
    *,
    projected: Mapping[int, float | None],
    schedule: NflSeasonSchedule,
    season: int,
    period: int,
    now: datetime,
    at: int | None = None,
    history: SqliteHistory | None = None,
) -> dict[int, Health]:
    """How each of these players stands before his club's coming game, by player
    id, from the injury news as recorded, up to attempt `at` where one is given.
    `projected` is ESPN's figure for each in the period in play."""
    week = recorded_week(
        season=season,
        week=period,
        tagged=[
            player.player_id
            for player in players
            if status_of(player.injury_status) != "ACTIVE"
        ],
        now=now,
        at=at,
        history=history,
    )
    found = {}
    for player in players:
        game = schedule.team_week(player.pro_team_id, period).game
        status = status_of(player.injury_status)
        last = last_game_before(player, schedule, week=period)
        missed = missed_game(player, last, season=season)
        begun = game is not None and game.kickoff is not None and game.kickoff <= now
        played = begun and not missed_game(player, game, season=season)
        club = schedule.teams.get(player.pro_team_id)
        sat = (
            begun
            and not played
            and (
                status in ("OUT", "DOUBTFUL", "INJURY_RESERVE", "SUSPENSION")
                or (
                    club is not None
                    and _active(week.inactive.get(club.abbrev, ()), player, club.abbrev)
                    is False
                )
            )
        )
        sits = None
        if sat or status == "SUSPENSION":
            sits = 1.0
        elif game is not None and not begun:
            coming = coming_chance(
                player,
                last=last,
                kickoff=game.kickoff or now,
                missed=missed,
                pulled=not (projected.get(player.player_id) or 0.0) > 0.0,
                week=week,
                schedule=schedule,
                period=period,
                now=now,
            )
            sits = None if coming is None else coming[0]
        # Nothing yet rules a player on injured reserve out of a later week's
        # game he is eligible for.
        elif status not in ("ACTIVE", "INJURY_RESERVE"):
            # His next game is a later week's, which no report speaks to yet.
            sits = sit_chance(
                player.injury_status,
                position=POSITIONS.get(player.default_position_id),
                missed_last_game=not played if begun else missed,
                after_bye=game is None,
                line_withdrawn=False,
                tagged=Tagged.UNKNOWN,
                practice=None,
                injury=None,
                final_report=False,
                kickoff_near=False,
                active=None,
            )
        health = health_of(
            player,
            sits=sits,
            final_report=club is not None
            and game is not None
            and not begun
            and _final_report_in(week, club.abbrev),
            week=week,
            schedule=schedule,
            season=season,
            period=period + 1 if played else period,
            now=now,
        )
        if health is not None:
            found[player.player_id] = (
                # Setting `since` leaves only the game he sat certain, and a
                # suspension covers the next one too.
                replace(health, since=period)
                if sat and status != "SUSPENSION"
                else health
            )
    return found


def carrying_results(players: Iterable[Player], read: Iterable[Player]) -> list[Player]:
    """These players with the results `read` carries, each keeping his own where
    `read` lacks him."""
    stats = {player.player_id: player.stats for player in read}
    return [
        replace(player, stats=stats.get(player.player_id, player.stats))
        for player in players
    ]


def roster_health(
    rosters: Iterable[Roster],
    figures: Iterable[Player],
    *,
    unrostered: Iterable[Player] = (),
    schedule: NflSeasonSchedule,
    season: int,
    period: int,
    now: datetime,
    at: int | None = None,
) -> dict[int, Health]:
    """`health_by_player` for a league's rosters. A roster read carries no
    results, so how long each player has been out is read from `figures`."""
    held = [entry for roster in rosters for entry in roster.entries]
    others = list(unrostered)
    projected = {
        entry.player.player_id: None
        if entry.projection is None
        else entry.projection.points
        for entry in held
    }
    for player in others:
        line = player.pregame_projection(season=season, scoring_period=period)
        projected[player.player_id] = None if line is None else line.points
    return health_by_player(
        carrying_results([*(entry.player for entry in held), *others], figures),
        projected=projected,
        schedule=schedule,
        season=season,
        period=period,
        now=now,
        at=at,
    )


def lines_before_pulled(
    players: Iterable[Player],
    *,
    health: Mapping[int, Health],
    set_to_play: Container[int] = (),
    season: int,
    weeks: Iterable[int],
    rules: Mapping[int, Rule],
    at: int | None = None,
    history: SqliteHistory | None = None,
) -> dict[tuple[int, int], PulledWeek]:
    """What ESPN projected for these players in each week it has since pulled,
    by player id and week, as of attempt `at` where one is given, and nothing
    where the history cannot be read. The history can trail ESPN, so a fresher
    figure may show a week restored. Only the hurt and those set to play are
    looked up: ESPN also pulls the weeks of a healthy player who loses his
    job."""
    positions = {
        player.player_id: player.default_position_id
        for player in players
        if player.player_id in set_to_play
        or ((his := health.get(player.player_id)) and his.absence)
    }
    if not positions:
        return {}
    try:
        with _reading(history) as kept:
            return pulled_weeks(
                kept,
                season=season,
                positions=positions,
                weeks=weeks,
                rules=rules,
                at=at,
            )
    except (OSError, UnknownSchema, sqlite3.Error):
        return {}
