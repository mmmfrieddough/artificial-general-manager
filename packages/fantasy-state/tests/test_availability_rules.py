"""The availability rules, whose failures are all quiet: a player nobody
published anything about reading as available, a stale designation outranking
the club's own list, and a practice column deciding a game.
"""

from datetime import UTC, datetime

import pytest
from espn_fantasy import Player
from fantasy_state import (
    AvailabilityAuthority,
    AvailabilityFact,
    EspnPlayerStatus,
    GameDesignation,
    GameScope,
    InactiveListRow,
    InactiveListStatus,
    Participation,
    PracticeParticipation,
    SourceAttribution,
    WeeklyInjuryReport,
    espn_availability,
    resolve_game_participation,
)

WEEK = GameScope(season=2026, week=1, game_id=401772938)
WEDNESDAY = datetime(2026, 9, 9, 21, 0, tzinfo=UTC)
FRIDAY = datetime(2026, 9, 11, 21, 0, tzinfo=UTC)
SUNDAY = datetime(2026, 9, 13, 15, 30, tzinfo=UTC)


def attribution(
    authority: AvailabilityAuthority, when: datetime, provider: str = "nfl.com"
) -> SourceAttribution:
    return SourceAttribution(provider=provider, authority=authority, observed_at=when)


def weekly(
    designation: GameDesignation,
    when: datetime = FRIDAY,
    participation: PracticeParticipation = PracticeParticipation.FULL,
    week: int = 1,
) -> WeeklyInjuryReport:
    return WeeklyInjuryReport(
        season=2026,
        week=week,
        team="MIN",
        player_name="Justin Jefferson",
        participation=participation,
        designation=designation,
        source=attribution(AvailabilityAuthority.OFFICIAL_WEEKLY, when),
    )


def game_day(
    status: InactiveListStatus, game_id: int = WEEK.game_id
) -> InactiveListRow:
    return InactiveListRow(
        season=2026,
        week=1,
        game_id=game_id,
        team="MIN",
        player_name="Justin Jefferson",
        status=status,
        source=attribution(AvailabilityAuthority.OFFICIAL_GAME_DAY, SUNDAY),
    )


def player(injury_status: str | None) -> Player:
    return Player(
        player_id=4262921,
        name="Justin Jefferson",
        default_position_id=3,
        eligible_slots=(3, 4, 5, 23, 7, 20, 21),
        pro_team_id=16,
        injury_status=injury_status,
        # ESPN sends `injured` true alongside these two tokens.
        injured=injury_status in {"OUT", "INJURY_RESERVE"},
        pool_status="ONTEAM",
        waiver_clears_at=None,
        on_team_id=1,
        lineup_locked=False,
        roster_locked=False,
        draft_ranks={},
        trade_locked=False,
        droppable=True,
        percent_owned=None,
        stats=(),
    )


def espn(injury_status: str | None, when: datetime = SUNDAY) -> AvailabilityFact:
    return espn_availability(player(injury_status), observed_at=when)


def test_a_player_no_source_speaks_to_is_unknown_rather_than_available() -> None:
    verdict = resolve_game_participation((), WEEK)
    assert verdict.participation is Participation.UNKNOWN
    assert verdict.governing is None


def test_practice_participation_alone_decides_nothing_about_the_game() -> None:
    report = weekly(
        GameDesignation.NONE, participation=PracticeParticipation.DID_NOT_PARTICIPATE
    )

    assert report.game_statement(WEEK) is None
    assert (
        resolve_game_participation((report,), WEEK).participation
        is Participation.UNKNOWN
    )


def test_a_newer_espn_designation_does_not_outrank_the_official_report() -> None:
    verdict = resolve_game_participation(
        (espn("ACTIVE", when=SUNDAY), weekly(GameDesignation.OUT, when=FRIDAY)), WEEK
    )

    assert verdict.participation is Participation.EXCLUDED
    assert verdict.governing is not None
    assert verdict.governing.source.authority is AvailabilityAuthority.OFFICIAL_WEEKLY


def test_the_game_day_list_settles_what_the_weekly_report_forecast() -> None:
    verdict = resolve_game_participation(
        (weekly(GameDesignation.QUESTIONABLE), game_day(InactiveListStatus.ACTIVE)),
        WEEK,
    )

    assert verdict.participation is Participation.ELIGIBLE


def test_a_hard_exclusion_survives_a_more_authoritative_forecast() -> None:
    verdict = resolve_game_participation(
        (espn("INJURY_RESERVE"), weekly(GameDesignation.QUESTIONABLE)), WEEK
    )

    assert verdict.participation is Participation.EXCLUDED


def test_a_hard_exclusion_survives_the_game_day_list_too() -> None:
    verdict = resolve_game_participation(
        (espn("SUSPENSION"), game_day(InactiveListStatus.ACTIVE)), WEEK
    )

    assert verdict.participation is Participation.EXCLUDED


def test_an_unreadable_game_day_row_leaves_the_verdict_unknown() -> None:
    verdict = resolve_game_participation(
        (espn("ACTIVE"), game_day(InactiveListStatus.UNKNOWN)), WEEK
    )

    assert verdict.participation is Participation.UNKNOWN


def test_an_unreadable_game_day_row_does_not_undo_a_known_exclusion() -> None:
    verdict = resolve_game_participation(
        (weekly(GameDesignation.OUT), game_day(InactiveListStatus.UNKNOWN)), WEEK
    )

    assert verdict.participation is Participation.EXCLUDED


def test_two_facts_stamped_alike_resolve_the_same_way_in_either_order() -> None:
    pair = (
        weekly(GameDesignation.OUT, when=FRIDAY),
        weekly(GameDesignation.QUESTIONABLE, when=FRIDAY),
    )

    assert (
        resolve_game_participation(pair, WEEK).participation
        is resolve_game_participation(tuple(reversed(pair)), WEEK).participation
        is Participation.EXCLUDED
    )


def test_a_fact_scoped_to_another_game_answers_nothing_here() -> None:
    verdict = resolve_game_participation(
        (game_day(InactiveListStatus.INACTIVE, game_id=401772939),), WEEK
    )

    assert verdict.participation is Participation.UNKNOWN


def test_a_report_from_another_week_answers_nothing_here() -> None:
    verdict = resolve_game_participation((weekly(GameDesignation.OUT, week=2),), WEEK)

    assert verdict.participation is Participation.UNKNOWN


def test_a_later_report_supersedes_the_same_source_rather_than_the_worse_one() -> None:
    verdict = resolve_game_participation(
        (
            weekly(GameDesignation.OUT, when=WEDNESDAY),
            weekly(GameDesignation.QUESTIONABLE, when=FRIDAY),
        ),
        WEEK,
    )

    assert verdict.participation is Participation.IN_DOUBT


@pytest.mark.parametrize(
    ("token", "status", "participation"),
    [
        ("ACTIVE", EspnPlayerStatus.ACTIVE, Participation.ELIGIBLE),
        ("QUESTIONABLE", EspnPlayerStatus.QUESTIONABLE, Participation.IN_DOUBT),
        ("DAY_TO_DAY", EspnPlayerStatus.DAY_TO_DAY, Participation.IN_DOUBT),
        ("OUT", EspnPlayerStatus.OUT, Participation.EXCLUDED),
        ("INJURY_RESERVE", EspnPlayerStatus.INJURY_RESERVE, Participation.EXCLUDED),
        ("SUSPENSION", EspnPlayerStatus.SUSPENSION, Participation.EXCLUDED),
    ],
)
def test_each_espn_token_read_off_a_live_pool_keeps_its_meaning(
    token: str, status: EspnPlayerStatus, participation: Participation
) -> None:
    fact = espn_availability(player(token), observed_at=SUNDAY)

    assert fact.status is status
    assert resolve_game_participation((fact,), WEEK).participation is participation


def test_a_token_espn_adds_is_unknown_rather_than_any_meaning_here() -> None:
    fact = espn_availability(player("PUP"), observed_at=SUNDAY)

    assert fact.status is EspnPlayerStatus.UNKNOWN
    assert fact.token == "PUP"
    assert (
        resolve_game_participation((fact,), WEEK).participation is Participation.UNKNOWN
    )


def test_a_player_espn_publishes_no_designation_for_is_not_thereby_available() -> None:
    fact = espn_availability(player(None), observed_at=SUNDAY)

    assert fact.status is EspnPlayerStatus.NOT_PUBLISHED
    assert (
        resolve_game_participation((fact,), WEEK).participation is Participation.UNKNOWN
    )
