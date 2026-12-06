"""A promoted player's line off by the share he takes over, the club totals
he splits, or the rates he keeps."""

import pytest
from fantasy_engine.position import Position
from fantasy_engine.promoted_line import (
    ATTEMPTS,
    CARRIES,
    COMPLETIONS,
    PASSING_TDS,
    PASSING_YARDS,
    RECEIVING_TDS,
    RECEIVING_YARDS,
    RECEPTIONS,
    RUSHING_TDS,
    RUSHING_YARDS,
    SACKS,
    STAND_INS,
    TARGETS,
    ClubWeek,
    Listed,
    Played,
    carry_base,
    derive,
    designed_rushes,
    later_line,
    promoted_line,
)

STARTER, NAMED, OTHER, BACK, SPARE, PASSER = 10, 11, 12, 13, 14, 1
CATCH, PER_TARGET, TDS_PER_TARGET = 23 / 35, 7.0, 1.4 / 35


def receiver(position: Position, targets: float) -> Listed:
    """A line catching, gaining and scoring at the club's own rate per target."""
    stats = {
        TARGETS: targets,
        RECEPTIONS: targets * CATCH,
        RECEIVING_YARDS: targets * PER_TARGET,
        RECEIVING_TDS: targets * TDS_PER_TARGET,
    }
    return Listed(position=position, stats=stats)


PASSING = Listed(
    position=Position.QB,
    stats={
        ATTEMPTS: 35.0,
        COMPLETIONS: 23.0,
        PASSING_YARDS: 245.0,
        PASSING_TDS: 1.4,
        SACKS: 2.0,
        CARRIES: 3.0,
    },
)


def test_designed_rushes_are_the_base_the_carriers_hold_typed_shares_of() -> None:
    # 50, 30 and 9 percent of 26 designed rushes leave the passer 11 percent,
    # and his scrambles, 0.05 a dropback, the rest of his carries.
    listed = {
        PASSER: Listed(
            position=Position.QB,
            stats={ATTEMPTS: 34.0, SACKS: 2.0, CARRIES: 0.11 * 26 + 0.05 * 36},
        ),
        STARTER: Listed(position=Position.RB, stats={CARRIES: 13.0}),
        NAMED: Listed(position=Position.RB, stats={CARRIES: 7.8}),
        OTHER: Listed(position=Position.WR, stats={CARRIES: 0.09 * 26}),
    }

    assert carry_base(listed) == pytest.approx(26.0)


def test_a_lone_carrier_falls_back_to_a_fixed_designed_share() -> None:
    listed = {
        PASSER: PASSING,
        STARTER: Listed(position=Position.RB, stats={CARRIES: 15.2}),
    }

    assert carry_base(listed) == pytest.approx(16.0)


def receiving_club(*, named_listed: bool = True) -> ClubWeek:
    """A club whose receivers all catch, gain and score at one rate: the
    starter and a back with 30% of the targets, the named receiver and a tight
    end with 20% each."""
    listed = {
        PASSER: PASSING,
        STARTER: receiver(Position.WR, 10.5),
        OTHER: receiver(Position.TE, 7.0),
        BACK: receiver(Position.RB, 10.5),
    }
    listed[NAMED if named_listed else SPARE] = receiver(Position.WR, 7.0)
    return ClubWeek(listed=listed, points_allowed=None)


def test_a_promoted_receiver_splits_the_clubs_passing_by_his_new_targets() -> None:
    # The stand-in gives him a share of the club's 35 targets from the
    # starter's 30 percent and his own 20; at one rate across the club, his
    # receptions and touchdowns are the passer's in proportion.
    club = receiving_club()
    stand_in = STAND_INS[Position.WR][0]

    line = promoted_line(
        Position.WR, starter=STARTER, named=NAMED, last=club, game={}, coming=club
    )
    assert line is not None

    share = stand_in.intercept + stand_in.starter * 30 + stand_in.own * 20
    targets = share / 100 * 35
    assert line[TARGETS] == pytest.approx(targets)
    assert line[RECEPTIONS] == pytest.approx(targets * 23 / 35)
    assert line[RECEIVING_TDS] == pytest.approx(targets * 1.4 / 35)
    assert line[CARRIES] == 0.0


def test_an_unprojected_replacement_borrows_his_positions_rates() -> None:
    # Listed nowhere last week, he holds no share of his own, and catches at
    # the rate of the club's other receivers.
    club = receiving_club(named_listed=False)
    stand_in = STAND_INS[Position.WR][0]

    line = promoted_line(
        Position.WR, starter=STARTER, named=NAMED, last=club, game={}, coming=club
    )
    assert line is not None

    targets = (stand_in.intercept + stand_in.starter * 30) / 100 * 35
    assert line[TARGETS] == pytest.approx(targets)
    assert line[RECEPTIONS] == pytest.approx(targets * 23 / 35)


def test_a_promoted_back_takes_his_carries_and_touchdowns_from_the_clubs() -> None:
    # 61, 22 and 3 percent of 23.7 designed rushes leave the passer 14
    # percent; every carrier scores 0.04 a carry and gains 4.5, and the defence
    # ahead allows what the last one did, so the club's rushing touchdowns hold.
    def back(carries: float) -> Listed:
        stats = {
            CARRIES: carries,
            RUSHING_YARDS: 4.5 * carries,
            RUSHING_TDS: 0.04 * carries,
        }
        return Listed(position=Position.RB, stats=stats)

    passing = Listed(
        position=Position.QB,
        stats={
            **PASSING.stats,
            CARRIES: 0.14 * 23.7 + 0.04 * 37,
            RUSHING_YARDS: 4.5 * (0.14 * 23.7 + 0.04 * 37),
            RUSHING_TDS: 0.04 * (0.14 * 23.7 + 0.04 * 37),
        },
    )
    club = ClubWeek(
        listed={
            PASSER: passing,
            STARTER: back(0.61 * 23.7),
            NAMED: back(0.22 * 23.7),
            OTHER: Listed(
                position=Position.WR,
                stats={
                    CARRIES: 0.03 * 23.7,
                    RUSHING_YARDS: 4.5 * 0.03 * 23.7,
                    RUSHING_TDS: 0.04 * 0.03 * 23.7,
                },
            ),
        },
        points_allowed=21.0,
    )
    game = {
        STARTER: Played(targets=4.0, carries=15.0, attempts=0.0),
        NAMED: Played(targets=2.0, carries=5.0, attempts=0.0),
        PASSER: Played(targets=0.0, carries=4.0, attempts=33.0),
        OTHER: Played(targets=24.0, carries=0.0, attempts=0.0),
    }

    line = promoted_line(
        Position.RB, starter=STARTER, named=NAMED, last=club, game=game, coming=club
    )
    assert line is not None

    stand_in = STAND_INS[Position.RB][1]
    assert stand_in is not None
    share = (
        stand_in.intercept
        + stand_in.starter * 61
        + stand_in.own * 22
        + stand_in.game * 25
    )
    carries = share / 100 * 23.7
    assert line[CARRIES] == pytest.approx(carries)
    assert line[RUSHING_YARDS] == pytest.approx(carries * 4.5)
    assert line[RUSHING_TDS] == pytest.approx(carries * 0.04)


def test_a_club_with_no_passer_line_in_its_last_game_gets_no_line() -> None:
    club = receiving_club()
    passerless = ClubWeek(
        listed={k: v for k, v in club.listed.items() if k != PASSER},
        points_allowed=None,
    )

    assert (
        promoted_line(
            Position.WR,
            starter=STARTER,
            named=NAMED,
            last=passerless,
            game={},
            coming=club,
        )
        is None
    )


def test_a_base_the_lines_solve_two_ways_keeps_the_passers_designed_share() -> None:
    # 30 and 60 percent of 20 designed rushes are also 33 and 66 percent of
    # 18.18, which leaves the passer 1 percent where ESPN typed him 10.
    listed = {
        PASSER: Listed(
            position=Position.QB, stats={ATTEMPTS: 34.0, SACKS: 2.0, CARRIES: 3.0}
        ),
        STARTER: Listed(position=Position.RB, stats={CARRIES: 6.0}),
        NAMED: Listed(position=Position.RB, stats={CARRIES: 12.0}),
    }

    assert designed_rushes(listed, designed=10.0).base == pytest.approx(20.0)
    assert designed_rushes(listed).base == pytest.approx(18 / 0.99)


def later_club(*, named_targets: float, starter_listed: bool = True) -> ClubWeek:
    """The coming week as ESPN shows it before ruling the starter out again:
    the starter back at 30% of 35 targets, the named receiver back at his own
    rates, every receiver at one rate per target."""
    listed = {
        PASSER: PASSING,
        OTHER: receiver(Position.TE, 7.0),
        BACK: receiver(Position.RB, 10.5),
        NAMED: receiver(Position.WR, named_targets),
    }
    if starter_listed:
        listed[STARTER] = receiver(Position.WR, 10.5)
    return ClubWeek(listed=listed, points_allowed=None)


def test_a_promoted_receiver_steps_toward_his_share_of_the_game() -> None:
    # Promoted to 40% of the targets with the starter out, he saw 60% of them
    # in the game, so he holds 44% this week of the club's 35 targets.
    last = ClubWeek(
        listed={
            PASSER: PASSING,
            NAMED: receiver(Position.WR, 14.0),
            OTHER: receiver(Position.TE, 10.5),
            BACK: receiver(Position.RB, 10.5),
        },
        points_allowed=None,
    )
    game = {
        NAMED: Played(targets=12.0, carries=0.0, attempts=0.0),
        OTHER: Played(targets=4.0, carries=0.0, attempts=0.0),
        BACK: Played(targets=4.0, carries=0.0, attempts=0.0),
        PASSER: Played(targets=0.0, carries=2.0, attempts=30.0),
    }

    line = later_line(
        Position.WR,
        named=NAMED,
        last=last,
        game=game,
        coming=later_club(named_targets=7.0),
    )
    assert line is not None

    targets = 0.44 * 35
    assert line[TARGETS] == pytest.approx(targets)
    assert line[RECEPTIONS] == pytest.approx(targets * 23 / 35)
    assert line[RECEIVING_TDS] == pytest.approx(targets * 1.4 / 35)


def test_a_back_with_no_coming_line_moves_by_the_defence_ahead() -> None:
    # Promoted last week and missing from this week's lines, he keeps his
    # gain per carry moved as much as the club's idle carrier's moved: from
    # 4.0 to 4.5.
    def back(carries: float, per_carry: float) -> Listed:
        stats = {CARRIES: carries, RUSHING_YARDS: per_carry * carries, RUSHING_TDS: 0.0}
        return Listed(position=Position.RB, stats=stats)

    passing = Listed(
        position=Position.QB,
        stats={k: v for k, v in PASSING.stats.items() if k != CARRIES},
    )
    last = ClubWeek(
        listed={PASSER: passing, NAMED: back(13.0, 4.0), BACK: back(7.0, 4.2)},
        points_allowed=None,
    )
    coming = ClubWeek(
        listed={PASSER: passing, STARTER: back(13.0, 4.4), BACK: back(7.0, 4.7)},
        points_allowed=None,
    )
    game = {NAMED: Played(targets=0.0, carries=15.0, attempts=0.0)}

    line = later_line(Position.RB, named=NAMED, last=last, game=game, coming=coming)
    assert line is not None

    assert line[RUSHING_YARDS] / line[CARRIES] == pytest.approx(4.5)


def test_a_player_who_held_no_share_last_week_gets_no_later_line() -> None:
    last = receiving_club(named_listed=False)

    assert (
        later_line(
            Position.WR,
            named=NAMED,
            last=last,
            game={},
            coming=later_club(named_targets=7.0),
        )
        is None
    )


SERVED_PASSER = {
    0: 33.92299502, 1: 22.60792765, 2: 11.31506737, 3: 260.892995, 4: 1.487620677,
    5: 52.0, 6: 26.0, 7: 13.0, 8: 10.0, 9: 5.0, 10: 2.0, 11: 4.0, 12: 2.0,
    15: 0.227777595, 16: 0.148852658, 17: 0.262795447, 18: 0.035496774,
    19: 0.0556023, 20: 0.680537607, 21: 0.666448456, 22: 260.892995,
    23: 4.40907705, 24: 20.11951891, 25: 0.22474654, 27: 4.0, 28: 2.0, 29: 1.0,
    35: 0.008415572, 36: 0.0058909, 37: 0.0176, 38: 0.000601, 39: 4.5632042,
    40: 20.11951891, 210: 1.0, 211: 12.40511861, 212: 1.236638195,
}  # fmt: skip
SERVED_BACK = {
    23: 13.39227126, 24: 53.93153287, 25: 0.380622476, 27: 10.0, 28: 5.0, 29: 2.0,
    30: 2.0, 31: 1.0, 33: 2.0, 34: 1.0, 35: 0.027602356, 36: 0.019321649,
    37: 0.127, 38: 0.00434, 39: 4.027063956, 40: 53.93153287, 42: 25.80530188,
    43: 0.153736673, 47: 5.0, 48: 2.0, 49: 1.0, 50: 1.0, 53: 2.875990789,
    56: 0.016240234, 57: 0.000502, 58: 3.339794368, 60: 8.972664996,
    61: 25.80530188, 210: 1.0, 212: 3.040275164, 213: 1.362377466,
}  # fmt: skip
"""Two of ESPN's projected lines as it served them this season."""

DERIVED = {2, 5, 6, 7, 8, 9, 10, 11, 12, 15, 16, 17, 18, 21, 22, 27, 28, 29, 30, 31}
DERIVED |= {33, 34, 35, 36, 37, 38, 39, 40, 47, 48, 49, 50, 56, 57, 60, 61}
DERIVED |= {211, 212, 213}


@pytest.mark.parametrize("served", [SERVED_PASSER, SERVED_BACK])
def test_the_derived_stats_are_espns_from_the_line_alone(
    served: dict[int, float],
) -> None:
    line = {stat: value for stat, value in served.items() if stat not in DERIVED}

    derive(line)

    # ESPN serves some bonus stats at three significant digits.
    assert {stat: line.get(stat) for stat in served} == pytest.approx(
        served, rel=2e-3, abs=1e-6
    )


def test_a_player_with_a_pass_attempt_holds_no_share_of_the_designed_rushes() -> None:
    # A tight end with a token pass attempt and two carries is no carrier in
    # the table, so the backs' shares stay as last week left them.
    def back(carries: float) -> Listed:
        return Listed(position=Position.RB, stats={CARRIES: carries})

    gadget = Listed(
        position=Position.TE, stats={ATTEMPTS: 0.5, CARRIES: 2.0, TARGETS: 3.0}
    )
    week = ClubWeek(
        listed={
            PASSER: PASSING,
            NAMED: back(13.0),
            BACK: back(7.0),
            OTHER: gadget,
            STARTER: receiver(Position.WR, 10.5),
        },
        points_allowed=None,
    )
    game = {
        NAMED: Played(targets=0.0, carries=13.0, attempts=0.0),
        BACK: Played(targets=0.0, carries=7.0, attempts=0.0),
    }

    line = later_line(Position.RB, named=NAMED, last=week, game=game, coming=week)
    assert line is not None

    assert line[CARRIES] == pytest.approx(13.0)
