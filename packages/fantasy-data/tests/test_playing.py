"""Which absence a player's status and past games describe decides every later
week's chance, so one read wrong misprices him for the rest of the season."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from espn_fantasy import (
    NflGame,
    NflSeasonSchedule,
    Player,
    ProTeam,
    StatHorizon,
    StatKind,
    StatLine,
    StatSurface,
)
from fantasy_data import playing
from fantasy_data.injuries import filed_report
from fantasy_data.playing import (
    RecordedWeek,
    health_by_player,
    health_of,
    last_game_before,
    missed_game,
)
from fantasy_engine import Identity
from fantasy_engine.playing_chance import Absence, Health, miss_chance

SEASON = 2026
CLUB = 4
WEEK = 9
SUNDAY = datetime(2026, 9, 13, 17, tzinfo=UTC)
NOW = SUNDAY + timedelta(weeks=WEEK - 1, days=-3)
UNDER_WAY = SUNDAY + timedelta(weeks=WEEK - 1, hours=1)


def kickoff(week: int) -> datetime:
    return SUNDAY + timedelta(weeks=week - 1)


SCHEDULE = NflSeasonSchedule(
    teams={},
    games={
        (CLUB, week): NflGame(
            game_id=week,
            scoring_period=week,
            kickoff=kickoff(week),
            home_team_id=CLUB,
            away_team_id=5,
            valid_for_locking=True,
        )
        for week in range(1, 18)
    },
)


def back(status: str | None, *, last_played: int) -> Player:
    return Player(
        player_id=1,
        name="A Back",
        default_position_id=2,
        eligible_slots=(2, 20),
        pro_team_id=CLUB,
        injury_status=status,
        pool_status="ONTEAM",
        waiver_clears_at=None,
        on_team_id=1,
        lineup_locked=False,
        roster_locked=False,
        trade_locked=False,
        droppable=True,
        draft_ranks={},
        percent_owned=None,
        stats=tuple(result(week, played=week <= last_played) for week in range(1, 9)),
    )


def result(week: int, *, played: bool) -> StatLine:
    """ESPN lists every game his club has played, empty where he did not."""
    return StatLine(
        surface=StatSurface(StatKind.ACTUAL, StatHorizon.WEEK, SEASON, week),
        points=10.0 if played else 0.0,
        average=None,
        component_count=1 if played else 0,
        components={24: 100.0} if played else {},
        game_id=week,
        pro_team_id=CLUB,
    )


def stands(
    player: Player,
    sits: float | None = 1.0,
    *,
    set_at: datetime | None = None,
    returns: str | None = None,
) -> Health:
    listing: dict[str, Any] = {"return_date": returns}
    found = health_of(
        player,
        sits=sits,
        week=RecordedWeek(
            tags={1: (player.injury_status or "ACTIVE", set_at, set_at)},
            listings={1: listing},
        ),
        schedule=SCHEDULE,
        season=SEASON,
        period=WEEK,
        now=NOW,
    )
    assert found is not None
    return found


@pytest.mark.parametrize(
    ("last_played", "absence"),
    [
        (8, Absence.OUT),
        (7, Absence.OUT_MISSED_ONE),
        (5, Absence.OUT_MISSED_TWO),
        (4, Absence.OUT_MISSED_FOUR),
    ],
)
def test_an_out_reads_by_the_games_he_has_missed(
    last_played: int, absence: Absence
) -> None:
    assert stands(back("OUT", last_played=last_played)).absence is absence


def test_an_out_set_by_tuesday_after_playing_is_a_bad_one() -> None:
    tuesday = kickoff(8) + timedelta(days=2)
    assert stands(back("OUT", last_played=8), set_at=tuesday).absence is (
        Absence.RULED_OUT_EARLY
    )


def test_an_out_set_on_the_day_of_the_game_is_an_ordinary_one() -> None:
    sunday = kickoff(WEEK) - timedelta(minutes=90)
    assert stands(back("OUT", last_played=8), set_at=sunday).absence is Absence.OUT


def test_a_questionable_reads_by_whether_the_final_report_is_in() -> None:
    player = back("QUESTIONABLE", last_played=8)
    early, final = (
        health_of(
            player,
            sits=0.3,
            week=RecordedWeek(),
            schedule=SCHEDULE,
            season=SEASON,
            period=WEEK,
            now=NOW,
            final_report=known,
        )
        for known in (False, True)
    )
    assert early is not None and early.absence is Absence.QUESTIONABLE_EARLY
    assert final is not None and final.absence is Absence.QUESTIONABLE


def test_reserve_games_count_from_when_he_was_placed_on_it() -> None:
    """Out for weeks 6 and 7, and placed on reserve before week 8."""
    placed = kickoff(8) - timedelta(days=1)
    recorded = stands(back("INJURY_RESERVE", last_played=5), set_at=placed)
    assert recorded.reserve_games == 3
    # A move from before the record began counts every game he has missed.
    assert stands(back("INJURY_RESERVE", last_played=5)).reserve_games == 1


def test_a_long_stay_past_the_minimum_reads_as_one() -> None:
    long = stands(
        back("INJURY_RESERVE", last_played=1), set_at=kickoff(2) - timedelta(1)
    )
    assert (long.reserve_games, long.absence) == (0, Absence.RESERVE_PASSED_OVER)


def test_a_return_dated_past_the_season_ends_it() -> None:
    out = back("INJURY_RESERVE", last_played=8)
    assert stands(out, returns="2027-02-15").season_over
    assert not stands(out, returns="2027-01-04").season_over


def test_a_healthy_player_is_in_no_doubt() -> None:
    assert stands(back("ACTIVE", last_played=8), None) == Health(
        position=stands(back("ACTIVE", last_played=8), None).position
    )


def test_a_game_espn_lists_with_nothing_in_it_was_missed() -> None:
    last = last_game_before(back("OUT", last_played=7), SCHEDULE, week=WEEK)
    assert missed_game(back("OUT", last_played=7), last, season=SEASON)
    played = back("OUT", last_played=8)
    assert not missed_game(played, last, season=SEASON)
    rebuilt = replace(
        played, stats=tuple(replace(line, game_id=None) for line in played.stats)
    )
    assert not missed_game(rebuilt, last, season=SEASON)


NO_NEWS = RecordedWeek()


def looked_up(
    player: Player,
    monkeypatch: pytest.MonkeyPatch,
    *,
    now: datetime = NOW,
    set_at: datetime | None = None,
    week: RecordedWeek = NO_NEWS,
    schedule: NflSeasonSchedule = SCHEDULE,
) -> Health:
    if set_at is not None:
        tag = player.injury_status or "ACTIVE", set_at, set_at
        week = replace(week, tags={1: tag})
    monkeypatch.setattr(playing, "recorded_week", lambda **_: week)
    return health_by_player(
        [player],
        projected={1: 12.0},
        schedule=schedule,
        season=SEASON,
        period=WEEK,
        now=now,
    )[1]


def test_a_healthy_player_who_played_is_in_no_doubt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert looked_up(back("ACTIVE", last_played=8), monkeypatch).sits is None


@pytest.mark.parametrize("status", ["SUSPENSION", "INJURY_RESERVE"])
def test_a_player_off_the_active_roster_is_certain_to_sit(
    monkeypatch: pytest.MonkeyPatch, status: str
) -> None:
    assert looked_up(back(status, last_played=8), monkeypatch).sits == 1.0


def test_an_out_whose_game_has_begun_has_sat_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    health = looked_up(back("OUT", last_played=8), monkeypatch, now=UNDER_WAY)
    assert (health.sits, health.since) == (1.0, WEEK)


def test_a_healthy_scratch_has_sat_only_the_game_under_way(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    schedule = replace(SCHEDULE, teams={CLUB: ProTeam(CLUB, "CHI", None)})
    listed = RecordedWeek(inactive={"CHI": ((Identity("A Back", "CHI", "RB"),),)})
    monkeypatch.setattr(playing, "recorded_week", lambda **_: listed)
    health = health_by_player(
        [back("ACTIVE", last_played=8)],
        projected={1: 12.0},
        schedule=schedule,
        season=SEASON,
        period=WEEK,
        now=UNDER_WAY,
    )[1]
    assert (health.sits, health.since) == (1.0, WEEK)
    assert miss_chance(health, 1) < 0.2


def test_an_out_set_after_he_played_this_week_follows_that_game(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    player = back("OUT", last_played=8)
    played = replace(player, stats=(*player.stats, result(WEEK, played=True)))
    health = looked_up(
        played,
        monkeypatch,
        now=kickoff(WEEK) + timedelta(days=1),
        set_at=kickoff(WEEK) + timedelta(hours=20),
    )
    assert (health.since, health.absence) == (None, Absence.RULED_OUT_EARLY)


@pytest.mark.parametrize("recorded", [True, False])
def test_a_reserve_player_may_be_back_for_the_first_game_he_can_play(
    monkeypatch: pytest.MonkeyPatch, recorded: bool
) -> None:
    """Out from week 6 on, so week 9's game is the last he has to miss."""
    health = looked_up(
        back("INJURY_RESERVE", last_played=5),
        monkeypatch,
        now=UNDER_WAY,
        set_at=kickoff(6) - timedelta(days=1) if recorded else None,
    )
    assert (health.since, health.reserve_games) == (WEEK, 1)
    assert miss_chance(health, 1) == pytest.approx(0.82)


FULL = "Full Participation in Practice"
LIMITED = "Limited Participation in Practice"


def on_reserve(
    monkeypatch: pytest.MonkeyPatch,
    *,
    practice: str,
    status: str = "",
    kicks_off: datetime | None = None,
    now: datetime = NOW,
    set_at: datetime | None = None,
    returns: str | None = None,
) -> Health:
    """A back on injured reserve who last played in week 2, as his club's report
    for the week lists him."""
    row = ["A Back", "RB", "", practice, status]
    report = filed_report(
        {"CHI": {"a-back": row}}, season=SEASON, week=WEEK, observed_at=now
    )
    coming = replace(SCHEDULE.games[CLUB, WEEK], kickoff=kicks_off or kickoff(WEEK))
    return looked_up(
        back("INJURY_RESERVE", last_played=2),
        monkeypatch,
        now=now,
        set_at=set_at,
        week=RecordedWeek(
            reports={"CHI": report}, listings={1: {"return_date": returns}}
        ),
        schedule=NflSeasonSchedule(
            teams={CLUB: ProTeam(CLUB, "CHI", None)},
            games={**SCHEDULE.games, (CLUB, WEEK): coming},
        ),
    )


@pytest.mark.parametrize(
    ("practice", "status", "sits"),
    [
        (LIMITED, "", 0.5),
        (LIMITED, "Questionable", 0.23),
    ],
)
def test_a_reserve_player_his_club_has_practicing_may_play(
    monkeypatch: pytest.MonkeyPatch, practice: str, status: str, sits: float
) -> None:
    health = on_reserve(monkeypatch, practice=practice, status=status)
    assert (health.sits, miss_chance(health, 0)) == (sits, sits)


def test_a_practicing_reserve_player_has_no_games_left_to_miss(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    health = on_reserve(
        monkeypatch,
        practice=FULL,
        set_at=kickoff(WEEK - 1) - timedelta(days=1),
        returns="2027-02-15",
    )
    assert miss_chance(health, 0) == 0.32
    assert miss_chance(health, 1) < 0.5


@pytest.mark.parametrize(
    ("kicks_off", "closes"),
    [
        # Noon Eastern on Sunday, and Sunday night: Saturday at 5 PM.
        (kickoff(WEEK), kickoff(WEEK) - timedelta(hours=19)),
        (kickoff(WEEK) + timedelta(hours=8), kickoff(WEEK) - timedelta(hours=19)),
        # Monday night: 5 PM the same day.
        (
            kickoff(WEEK) + timedelta(days=1, hours=8),
            kickoff(WEEK) + timedelta(days=1, hours=5),
        ),
        # Saturday afternoon: 5 PM on Friday.
        (
            kickoff(WEEK) - timedelta(hours=20),
            kickoff(WEEK) - timedelta(days=1, hours=19),
        ),
    ],
)
def test_a_reserve_player_not_activated_by_the_deadline_all_but_surely_sits(
    monkeypatch: pytest.MonkeyPatch, kicks_off: datetime, closes: datetime
) -> None:
    before, after = (
        on_reserve(
            monkeypatch,
            practice=FULL,
            status="Questionable",
            kicks_off=kicks_off,
            now=now,
        ).sits
        for now in (closes - timedelta(minutes=1), closes)
    )
    assert (before, after) == (0.23, 0.98)
