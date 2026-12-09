"""ESPN's coming update off by a step applied twice, a step left out, or a
rule that moves an input the wrong way."""

import copy

import pytest
from fantasy_engine.projection_model import Inputs, Season
from fantasy_engine.projection_update import (
    CARRY_STEP,
    CATCH_SCALE,
    QUARTERBACK_CATCH,
    TYPED_LEVEL_STEP,
    Game,
    Passing,
    Pending,
    Played,
    Stats,
    predicted_inputs,
)
from projection_league import (
    CLUBS,
    QB,
    RB1,
    RB2,
    TE,
    WR1,
    WR2,
    WR3,
    league,
    player,
    schedule,
)

WEEK = 3
CLUB = 1
QUARTERBACK = player(CLUB, QB)
NONE = Pending(shares=False, rates=False, typed_level=False, typed_defence=False)
ALL = Pending(shares=True, rates=True, typed_level=True, typed_defence=True)
DRIVES = 11
# The club's week-3 lines: projected at kickoff, then what each player did.
KICKOFF: dict[int, Stats] = {
    QB: {0: 33.0, 1: 21.0, 3: 230.0, 4: 1.5, 20: 0.8, 23: 3.0, 24: 15.0, 25: 0.2},
    WR1: {58: 8.0, 53: 5.5, 42: 70.0, 43: 0.5},
    WR2: {58: 6.0, 53: 4.0, 42: 50.0, 43: 0.3},
    WR3: {58: 3.5, 53: 2.2, 42: 25.0, 43: 0.15},
    TE: {58: 5.5, 53: 4.0, 42: 40.0, 43: 0.3},
    RB1: {58: 4.0, 53: 3.2, 42: 22.0, 23: 14.0, 24: 60.0, 25: 0.5},
    RB2: {23: 8.0, 24: 33.0, 25: 0.2},
}
RESULT: dict[int, Stats] = {
    QB: {0: 34.0, 1: 22.0, 3: 240.0, 4: 2.0, 20: 1.0, 23: 2.0, 24: 8.0},
    WR1: {58: 12.0, 53: 8.0, 42: 110.0, 43: 1.0},
    WR2: {58: 5.0, 53: 3.0, 42: 30.0},
    WR3: {58: 2.0, 53: 1.0, 42: 9.0},
    TE: {58: 7.0, 53: 6.0, 42: 55.0, 43: 1.0},
    RB1: {58: 6.0, 53: 4.0, 42: 30.0, 23: 17.0, 24: 82.0, 25: 1.0, 68: 1.0},
    RB2: {23: 6.0, 24: 15.0},
}


def game(week: int, opponent: int, over_at: float, drives: int) -> Game:
    """Two passing TDs and one rushing on 34 attempts and 25 carries."""
    return Game(
        week=week,
        opponent=opponent,
        over_at=over_at,
        drives=drives,
        passing_tds=2,
        rushing_tds=1,
        other_tds=0,
        two_point_tries=0,
        attempts=34,
        completions=22,
        carries=25,
        passing_yards=240.0,
        rushing_yards=105.0,
        interceptions=1,
        scrimmage_plays=63,
    )


def games(season: Season, drives: int) -> dict[int, dict[int, Game]]:
    out: dict[int, dict[int, Game]] = {}
    for week, pairs in schedule().items():
        if week > WEEK:
            continue
        for home, away in pairs:
            for club, opponent in ((home, away), (away, home)):
                over = season.game[(club, week)][2] + 12600.0
                own = drives if (club, week) == (CLUB, WEEK) else DRIVES
                out.setdefault(club, {})[week] = game(week, opponent, over, own)
    return out


def played(
    season: Season, *, intake_pending: bool = False, drives: int = DRIVES
) -> Played:
    """The week-3 games over, every pass so far taken in unless the last game's
    intake is pending."""
    over = season.game[(CLUB, WEEK)][2] + 12600.0
    results: dict[tuple[int, int], tuple[int, Stats]] = {}
    for week in (1, 2):
        for slot, line in RESULT.items():
            results[(player(CLUB, slot), week)] = (CLUB, line)
    for slot, line in RESULT.items():
        results[(player(CLUB, slot), WEEK)] = (CLUB, line)
    passing = {(QUARTERBACK, week): Passing(33, 21, 37, 2, 30) for week in (1, 2)}
    passing[(QUARTERBACK, WEEK)] = Passing(34, 22, 38, 1, 32)
    last = over - 3600.0 if intake_pending else over + 3600.0
    return Played(
        week=WEEK,
        games=games(season, drives),
        passing=passing,
        results=results,
        pregame={player(CLUB, slot): (CLUB, line) for slot, line in KICKOFF.items()},
        fumble_history={player(CLUB, RB1): (600.0, 3.0)},
        last_intake=last,
        last_rerating=last,
        now=over + 7200.0,
    )


def setup() -> tuple[Season, Inputs]:
    season, inputs = league()
    return season, inputs


def test_a_club_whose_steps_have_all_landed_keeps_its_inputs() -> None:
    season, inputs = setup()
    assert predicted_inputs(inputs, season, played(season), {CLUB: NONE}) == inputs


def test_a_step_already_in_the_lines_is_not_applied_again() -> None:
    season, inputs = setup()
    once = predicted_inputs(inputs, season, played(season), {CLUB: ALL})
    landed = predicted_inputs(once, season, played(season), {CLUB: NONE})
    assert landed == once


def test_target_shares_step_toward_the_game_and_still_sum_to_a_hundred() -> None:
    season, inputs = setup()
    out = predicted_inputs(
        inputs, season, played(season), {CLUB: Pending(True, False, False, False)}
    )
    later = out["cw"][(CLUB, 5)]["tshare"]
    before = inputs["cw"][(CLUB, 5)]["tshare"][player(CLUB, WR1)]
    # 12 of 32 targets went to the first receiver, well above his 26.5 percent.
    assert later[player(CLUB, WR1)] > before
    assert sum(later.values()) == pytest.approx(100.0)


def test_carry_shares_step_three_tenths_of_the_way_to_the_game() -> None:
    season, inputs = setup()
    out = predicted_inputs(
        inputs, season, played(season), {CLUB: Pending(True, False, False, False)}
    )
    old = inputs["cw"][(CLUB, 5)]["cshare"]
    total = sum(old.values())
    game_share = total * RESULT[RB1][23] / (RESULT[RB1][23] + RESULT[RB2][23])
    moved = {
        p: share
        + CARRY_STEP
        * ((game_share if p == player(CLUB, RB1) else total - game_share) - share)
        for p, share in old.items()
    }
    scale = total / sum(moved.values())
    assert out["cw"][(CLUB, 5)]["cshare"][player(CLUB, RB1)] == pytest.approx(
        moved[player(CLUB, RB1)] * scale
    )


def test_the_drive_multiplier_takes_the_game_into_its_weighted_mean() -> None:
    season, inputs = setup()
    # 11 drives in each earlier game.
    inputs["units"][(CLUB, QUARTERBACK)]["m"] = 1.1
    out = predicted_inputs(
        inputs,
        season,
        played(season, drives=14),
        {CLUB: Pending(True, False, False, False)},
    )
    # Three games, weights 1, 2 and 3: the new one carries half the mean.
    assert out["units"][(CLUB, QUARTERBACK)]["m"] == pytest.approx(
        (3 * 1.1 + 3 * 1.4) / 6
    )


def test_a_typed_multiplier_holds_through_the_game() -> None:
    season, inputs = setup()
    inputs["units"][(CLUB, QUARTERBACK)]["m"] = 1.3
    out = predicted_inputs(inputs, season, played(season, drives=14), {CLUB: ALL})
    assert out["units"][(CLUB, QUARTERBACK)]["m"] == 1.3


def test_a_typed_level_moves_only_while_its_review_is_to_come() -> None:
    season, inputs = setup()
    inputs["units"][(CLUB, QUARTERBACK)]["a"] = 2.3
    surprise = 3 - (
        KICKOFF[QB][4] + KICKOFF[QB][25] + KICKOFF[RB1][25] + KICKOFF[RB2][25]
    )
    reviewed = predicted_inputs(
        inputs, season, played(season), {CLUB: Pending(True, True, False, True)}
    )
    to_come = predicted_inputs(
        inputs, season, played(season), {CLUB: Pending(True, True, True, True)}
    )
    assert reviewed["units"][(CLUB, QUARTERBACK)]["a"] == 2.3
    assert to_come["units"][(CLUB, QUARTERBACK)]["a"] == pytest.approx(
        2.3 + TYPED_LEVEL_STEP * surprise
    )


def test_the_completion_base_moves_every_receiver_by_its_quarterback_part() -> None:
    season, inputs = setup()
    out = predicted_inputs(
        inputs, season, played(season), {CLUB: Pending(False, True, False, False)}
    )
    step = (
        out["units"][(CLUB, QUARTERBACK)]["qbcp"]
        - inputs["units"][(CLUB, QUARTERBACK)]["qbcp"]
    )
    assert step != 0.0
    # The third receiver caught 1 of 2 against 2.2 of 3.5 projected.
    key = (CLUB, QUARTERBACK, player(CLUB, WR3))
    own = (
        RESULT[WR3][53] - RESULT[WR3][58] * KICKOFF[WR3][53] / KICKOFF[WR3][58]
    ) / CATCH_SCALE[3]
    expected = (
        inputs["rec"][key]["u"]
        + own
        + (QUARTERBACK_CATCH[3] - inputs["rec"][key]["z"]) * step
    )
    assert out["rec"][key]["u"] == pytest.approx(expected)


def test_defences_carry_to_the_league_scale_only_while_an_intake_is_pending() -> None:
    season, inputs = setup()
    # The latest game's 14 drives move the league's drives per game.
    taken = predicted_inputs(inputs, season, played(season, drives=14), {})
    pending = predicted_inputs(
        inputs, season, played(season, intake_pending=True, drives=14), {}
    )
    assert all(taken["defs"][c]["D"] == inputs["defs"][c]["D"] for c in CLUBS)
    assert any(
        abs(pending["defs"][c]["D"] - inputs["defs"][c]["D"]) > 1e-9 for c in CLUBS
    )


def test_a_held_completion_number_is_neither_stepped_nor_rerated() -> None:
    season, inputs = setup()
    faced = played(season).games[CLUB][WEEK].opponent
    moved = played(season, intake_pending=True)
    free = predicted_inputs(copy.deepcopy(inputs), season, moved, {CLUB: ALL})
    held = predicted_inputs(
        copy.deepcopy(inputs), season, moved, {CLUB: ALL}, held={faced}
    )
    assert free["defs"][faced]["dC"] != inputs["defs"][faced]["dC"]
    assert held["defs"][faced]["dC"] == inputs["defs"][faced]["dC"]


def test_a_fumble_moves_a_running_back_through_his_fumbles_since_2022() -> None:
    season, inputs = setup()
    out = predicted_inputs(
        inputs, season, played(season), {CLUB: Pending(True, False, False, False)}
    )
    back = player(CLUB, RB1)
    assert out["phi"][back] > inputs["phi"][back]
    unchanged = player(CLUB, RB2)
    assert out["phi"][unchanged] == pytest.approx(inputs["phi"][unchanged])
