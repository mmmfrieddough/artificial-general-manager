"""A promoted quarterback's line off by the club change it should pass through,
the league it is set against, or the history it reads."""

from collections.abc import Mapping

import pytest
from fantasy_engine.position import Position
from fantasy_engine.promoted_line import (
    ATTEMPTS,
    CARRIES,
    COMPLETIONS,
    INTERCEPTIONS,
    PASSING_TDS,
    PASSING_YARDS,
    RUSHING_TDS,
    RUSHING_YARDS,
    SACKS,
    ClubWeek,
    Listed,
    Unbuilt,
)
from fantasy_engine.promoted_passer import (
    ATTEMPTS_FIT,
    CLUB_TDS_FIT,
    COMPLETION_FIT,
    INTERCEPTIONS_FIT,
    SURPRISE_FIT,
    YARDS_PER_ATTEMPT_FIT,
    YARDS_PER_CARRY_STEP,
    League,
    history,
    later_figure,
    league,
    promoted_passer,
)

STARTER, NAMED, BACK, SPARE = 1, 2, 3, 4
LEAGUE = League(
    yards_per_attempt=7.0,
    completion_rate=0.65,
    interceptions_per_attempt=0.025,
    club_tds=2.4,
)


def passer(attempts: float, **stats: float) -> Listed:
    line = {
        ATTEMPTS: attempts,
        COMPLETIONS: 0.64 * attempts,
        PASSING_YARDS: 7.2 * attempts,
        PASSING_TDS: 0.045 * attempts,
        INTERCEPTIONS: 0.022 * attempts,
        SACKS: 2.0,
        CARRIES: 3.0,
        RUSHING_YARDS: 15.0,
        RUSHING_TDS: 0.1,
    }
    line.update({int(stat): value for stat, value in stats.items()})
    return Listed(position=Position.QB, stats=line)


def back(carries: float, tds: float) -> Listed:
    return Listed(
        position=Position.RB,
        stats={CARRIES: carries, RUSHING_YARDS: 4.4 * carries, RUSHING_TDS: tds},
    )


def club(starter_attempts: float) -> ClubWeek:
    return ClubWeek(
        listed={
            STARTER: passer(starter_attempts),
            BACK: back(15.0, 0.5),
            SPARE: back(6.0, 0.2),
        },
        points_allowed=None,
    )


def test_the_league_is_every_clubs_lead_passer_by_attempt() -> None:
    clubs = [
        {STARTER: passer(30.0), NAMED: passer(4.0)},
        {STARTER: passer(40.0, **{str(COMPLETIONS): 20.0})},
    ]

    found = league(clubs)

    assert found is not None
    assert found.completion_rate == pytest.approx((0.64 * 30 + 20.0) / 70)
    assert found.yards_per_attempt == pytest.approx(7.2)
    club_tds = [0.045 * 30 + 0.045 * 4 + 0.1 + 0.1, 0.045 * 40 + 0.1]
    assert found.club_tds == pytest.approx(sum(club_tds) / 2)


def test_without_history_his_volume_comes_from_the_starters_and_the_change_passes() -> (
    None
):
    # The fits read the club's last game, where the starter threw 32 times;
    # ESPN has him at 36 this week, and the replacement gets those 4 too.
    last, coming = club(32.0), club(36.0)

    line = promoted_passer(
        starter=STARTER,
        named=NAMED,
        last=last,
        coming=coming,
        league=LEAGUE,
        history=None,
    )
    assert isinstance(line, dict)

    attempts = ATTEMPTS_FIT[0] + ATTEMPTS_FIT[1] * 32 + 4
    assert line[ATTEMPTS] == pytest.approx(attempts)
    completion = (
        LEAGUE.completion_rate + COMPLETION_FIT[1] + COMPLETION_FIT[2] * (0.64 - 0.65)
    )
    assert line[COMPLETIONS] == pytest.approx(attempts * completion)
    assert line[PASSING_YARDS] == pytest.approx(
        attempts * YARDS_PER_ATTEMPT_FIT * LEAGUE.yards_per_attempt
    )
    interceptions = LEAGUE.interceptions_per_attempt * (
        INTERCEPTIONS_FIT[1] + INTERCEPTIONS_FIT[2] * 0.022 / 0.025
    )
    assert line[INTERCEPTIONS] == pytest.approx(attempts * interceptions)
    tds_then = 0.045 * 32 + 0.8
    tds_now = 0.045 * 36 + 0.8
    tds = CLUB_TDS_FIT[0] * LEAGUE.club_tds + CLUB_TDS_FIT[1] * tds_then + 0.18
    assert line[PASSING_TDS] == pytest.approx(0.045 * 36 * tds / tds_now)


def test_his_own_history_moves_his_completions() -> None:
    last = club(32.0)
    own = history(
        NAMED,
        club={NAMED: passer(30.0, **{str(COMPLETIONS): 21.0})},
        league=LEAGUE,
    )

    line = promoted_passer(
        starter=STARTER, named=NAMED, last=last, coming=last, league=LEAGUE, history=own
    )
    assert isinstance(line, dict)

    assert own.completion_rate == pytest.approx(0.7 - 0.65)
    completion = (
        LEAGUE.completion_rate
        + COMPLETION_FIT[0]
        + COMPLETION_FIT[3] * own.completion_rate
        + COMPLETION_FIT[2] * (0.64 - 0.65)
    )
    assert line[COMPLETIONS] / line[ATTEMPTS] == pytest.approx(completion)


def test_his_history_steps_his_yards_per_carry_through_this_seasons_games() -> None:
    # From 5 a carry, 30 yards on 4 carries is 10 beyond his rate.
    projected, played = {CARRIES: 3.0}, {CARRIES: 4.0, RUSHING_YARDS: 30.0}
    own = history(
        NAMED, club={NAMED: passer(30.0)}, league=LEAGUE, weeks=[(projected, played)]
    )

    assert own.yards_per_carry == pytest.approx(5.0 + YARDS_PER_CARRY_STEP * 10)


def test_a_starter_espn_shows_no_passer_line_for_this_week_gets_no_line() -> None:
    coming = ClubWeek(
        listed={BACK: back(15.0, 0.5), SPARE: back(6.0, 0.2)}, points_allowed=None
    )

    assert (
        promoted_passer(
            starter=STARTER,
            named=NAMED,
            last=club(32.0),
            coming=coming,
            league=LEAGUE,
            history=None,
        )
        is Unbuilt.NO_STARTER_LINE
    )


def test_a_later_week_moves_his_figure_by_how_his_game_beat_it_per_touch() -> None:
    projected = {
        ATTEMPTS: 30.0,
        PASSING_YARDS: 210.0,
        CARRIES: 4.0,
        RUSHING_YARDS: 20.0,
    }
    result = {ATTEMPTS: 35.0, PASSING_YARDS: 280.0, CARRIES: 2.0, RUSHING_YARDS: 6.0}

    def points(stats: Mapping[int, float]) -> float:
        return 0.04 * stats.get(PASSING_YARDS, 0.0) + 0.1 * stats.get(
            RUSHING_YARDS, 0.0
        )

    figure = later_figure(projected=projected, result=result, points=points)

    expected = 35 * (0.04 * 210 / 30) + 2 * (0.1 * 20 / 4)
    assert figure == pytest.approx(
        points(projected) + SURPRISE_FIT * (points(result) - expected)
    )
