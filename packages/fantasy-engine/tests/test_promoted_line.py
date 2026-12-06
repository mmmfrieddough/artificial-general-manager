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
    TARGETS,
    ClubWeek,
    Listed,
    Played,
    carry_base,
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
    # The stand-in gives him 6.2051 + 0.1966 x 30 + 0.5556 x 20 percent of the
    # club's 35 targets; at one rate across the club, his receptions and
    # touchdowns are the passer's in proportion.
    club = receiving_club()

    line = promoted_line(
        Position.WR, starter=STARTER, named=NAMED, last=club, game={}, coming=club
    )
    assert line is not None

    targets = (6.2051 + 0.1966 * 30 + 0.5556 * 20) / 100 * 35
    assert line[TARGETS] == pytest.approx(targets)
    assert line[RECEPTIONS] == pytest.approx(targets * 23 / 35)
    assert line[RECEIVING_TDS] == pytest.approx(targets * 1.4 / 35)
    assert line[CARRIES] == 0.0


def test_an_unprojected_replacement_borrows_his_positions_rates() -> None:
    # Listed nowhere last week, he holds no share of his own, and catches at
    # the rate of the club's other receivers.
    club = receiving_club(named_listed=False)

    line = promoted_line(
        Position.WR, starter=STARTER, named=NAMED, last=club, game={}, coming=club
    )
    assert line is not None

    targets = (6.2051 + 0.1966 * 30) / 100 * 35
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

    carries = (8.9874 + 0.4390 * 61 + 0.5917 * 22 + 0.1289 * 25) / 100 * 23.7
    assert line[CARRIES] == pytest.approx(carries)
    assert line[RUSHING_YARDS] == pytest.approx(carries * 4.5)
    assert line[RUSHING_TDS] == pytest.approx(carries * 0.04)


def test_a_club_with_no_passer_line_in_its_last_game_gets_no_line() -> None:
    # Its touchdowns could not be split, so nothing is rebuilt.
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
