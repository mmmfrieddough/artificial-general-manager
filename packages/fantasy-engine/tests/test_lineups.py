"""A lineup the platform refuses and a page of lineups read as the whole set
both come back looking ordinary: the write is spent and fails, or the agent
reasons over a fraction of what it was told was everything.
"""

from dataclasses import replace
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fantasy_engine import (
    LegalLineups,
    LineupFault,
    LineupPlayer,
    LineupProblem,
    LineupValidation,
    Move,
    Placement,
    PlayerGame,
    binding_deadline,
    enumerate_legal_lineups,
    validate_lineup_change,
)

EASTERN = ZoneInfo("America/New_York")
THURSDAY = datetime(2026, 9, 10, 20, 15, tzinfo=EASTERN)
SUNDAY = datetime(2026, 9, 13, 13, 0, tzinfo=EASTERN)
MONDAY = datetime(2026, 9, 14, 20, 15, tzinfo=EASTERN)
BEFORE_KICKOFF = datetime(2026, 9, 9, 12, 0, tzinfo=EASTERN)
FRIDAY = datetime(2026, 9, 11, 12, 0, tzinfo=EASTERN)

QB, RB1, RB2, RB3, WR1, WR2, WR3, TE, K, DST = range(1001, 1011)
"""Player ids, in a range no slot id reaches, so neither can pass for the other."""

QB_SLOT, RB_SLOT, WR_SLOT, TE_SLOT, DST_SLOT, K_SLOT, FLEX, BENCH = (
    0,
    2,
    4,
    6,
    16,
    17,
    23,
    20,
)
STARTING = {
    QB_SLOT: 1,
    RB_SLOT: 2,
    WR_SLOT: 2,
    TE_SLOT: 1,
    DST_SLOT: 1,
    K_SLOT: 1,
    FLEX: 1,
}

QB_SLOTS = frozenset({0, 7, 20, 21})
RB_SLOTS = frozenset({2, 3, 7, 23, 20, 21})
WR_SLOTS = frozenset({3, 4, 5, 7, 23, 20, 21})
TE_SLOTS = frozenset({5, 6, 7, 23, 20, 21})
K_SLOTS = frozenset({17, 20, 21})
DST_SLOTS = frozenset({16, 20, 21})


def player(
    player_id: int, eligible: frozenset[int], slot: int, kickoff: datetime = SUNDAY
) -> LineupPlayer:
    return LineupPlayer(
        player_id=player_id,
        eligible_slots=eligible,
        slot=slot,
        game=PlayerGame(kickoff=kickoff),
    )


ROSTER = (
    player(QB, QB_SLOTS, QB_SLOT, THURSDAY),
    player(RB1, RB_SLOTS, RB_SLOT),
    player(RB2, RB_SLOTS, RB_SLOT),
    player(RB3, RB_SLOTS, BENCH, MONDAY),
    player(WR1, WR_SLOTS, WR_SLOT),
    player(WR2, WR_SLOTS, WR_SLOT),
    player(WR3, WR_SLOTS, FLEX),
    player(TE, TE_SLOTS, TE_SLOT),
    player(K, K_SLOTS, K_SLOT),
    player(DST, DST_SLOTS, DST_SLOT),
)
"""Three runners and three receivers for two seats each and one flex: eighteen
ways to fill every seat."""

CURRENT = tuple(
    Placement(slot=p.slot, player_id=p.player_id) for p in ROSTER if p.slot != BENCH
)


def without(*player_ids: int) -> tuple[Placement, ...]:
    return tuple(p for p in CURRENT if p.player_id not in player_ids)


def revised(player_id: int, **changes: Any) -> tuple[LineupPlayer, ...]:
    return tuple(
        replace(p, **changes) if p.player_id == player_id else p for p in ROSTER
    )


def enumerated(
    *, now: datetime, limit: int, roster: tuple[LineupPlayer, ...] = ROSTER
) -> LegalLineups:
    return enumerate_legal_lineups(
        roster, starting_slots=STARTING, now=now, limit=limit
    )


def validate(
    *placements: Placement, now: datetime = BEFORE_KICKOFF
) -> LineupValidation:
    return validate_lineup_change(ROSTER, placements, starting_slots=STARTING, now=now)


def test_the_total_counts_lineups_the_page_leaves_out() -> None:
    page = enumerated(now=BEFORE_KICKOFF, limit=2)
    everything = enumerated(now=BEFORE_KICKOFF, limit=18)

    assert page.total == 18
    assert page.lineups == everything.lineups[:2]
    assert len(set(everything.lineups)) == 18
    assert all(not lineup.vacant for lineup in everything.lineups)


def test_a_locked_player_stays_where_he_is_in_every_lineup() -> None:
    # The quarterback kicked off Thursday and the benched runner did too, so
    # one holds his slot and the other never appears.
    roster = revised(RB3, game=PlayerGame(kickoff=THURSDAY))

    found = enumerated(now=FRIDAY, limit=50, roster=roster)

    assert found.locked == (QB, RB3)
    assert found.total == len(found.lineups) == 3
    for lineup in found.lineups:
        assert Placement(slot=QB_SLOT, player_id=QB) in lineup.placements
        assert RB3 not in {p.player_id for p in lineup.placements}


def test_a_seat_the_roster_cannot_fill_stays_vacant_and_the_rest_are_listed() -> None:
    # A roster carrying no kicker still has legal lineups, and every one of
    # them starts nobody at kicker rather than counting as zero lineups.
    roster = tuple(p for p in ROSTER if p.player_id != K)

    found = enumerated(now=BEFORE_KICKOFF, limit=50, roster=roster)

    assert found.total == 18
    assert all(lineup.vacant == (K_SLOT,) for lineup in found.lineups)


@pytest.mark.parametrize(
    ("placements", "problem"),
    [
        (
            (*without(WR3), Placement(slot=QB_SLOT, player_id=WR3)),
            LineupProblem(LineupFault.INELIGIBLE, WR3, QB_SLOT),
        ),
        (
            (*CURRENT, Placement(slot=RB_SLOT, player_id=RB3)),
            LineupProblem(LineupFault.OVER_SEATS, None, RB_SLOT),
        ),
        (
            (*CURRENT, Placement(slot=BENCH, player_id=RB3)),
            LineupProblem(LineupFault.NOT_A_STARTING_SLOT, RB3, BENCH),
        ),
        (
            (*without(WR3), Placement(slot=FLEX, player_id=9999)),
            LineupProblem(LineupFault.NOT_ROSTERED, 9999, FLEX),
        ),
        (
            (*without(WR3), Placement(slot=FLEX, player_id=WR1)),
            LineupProblem(LineupFault.PLACED_TWICE, WR1, FLEX),
        ),
    ],
    ids=["ineligible", "over_seats", "not_a_starting_slot", "not_rostered", "twice"],
)
def test_a_placement_the_platform_would_refuse_is_named(
    placements: tuple[Placement, ...], problem: LineupProblem
) -> None:
    checked = validate(*placements)

    assert not checked.legal
    assert problem in checked.problems


def test_the_deadline_is_the_earliest_lock_among_the_players_moved() -> None:
    # The Thursday quarterback is untouched, so the swap is bound by the
    # receiver leaving the flex on Sunday and not by him.
    swapped = (*without(WR3), Placement(slot=FLEX, player_id=RB3))

    checked = validate(*swapped)

    assert checked.legal
    assert checked.moves == (
        Move(player_id=RB3, from_slot=None, to_slot=FLEX),
        Move(player_id=WR3, from_slot=FLEX, to_slot=None),
    )
    assert checked.deadline.at == SUNDAY
    assert checked.deadline.players == (WR3,)


def test_the_slot_a_player_holds_is_one_he_may_keep() -> None:
    # ESPN revised the quarterback's slots after he was placed, so the one he
    # holds is no longer listed. Staying moves nobody, and a verdict that he
    # may neither stay nor leave leaves no lineup legal.
    roster = revised(QB, eligible_slots=frozenset({7, 20, 21}))

    for now in (BEFORE_KICKOFF, FRIDAY):
        checked = validate_lineup_change(
            roster, CURRENT, starting_slots=STARTING, now=now
        )
        found = enumerated(now=now, limit=1, roster=roster)

        assert checked.legal
        assert Placement(slot=QB_SLOT, player_id=QB) in found.lineups[0].placements


def test_a_locked_player_moved_makes_the_change_illegal() -> None:
    benched_quarterback = without(QB)

    checked = validate(*benched_quarterback, now=FRIDAY)

    assert not checked.legal
    assert checked.problems == (LineupProblem(LineupFault.LOCKED, QB, None),)
    assert checked.deadline.locked == (QB,)


def test_a_proposal_that_moves_nobody_has_no_moves_and_no_deadline() -> None:
    checked = validate(*CURRENT)

    assert checked.legal
    assert checked.moves == ()
    assert checked.deadline == binding_deadline([])


def test_a_seat_left_empty_is_reported_and_is_not_a_fault() -> None:
    checked = validate(*without(WR3))

    assert checked.legal
    assert checked.vacant == (FLEX,)
    assert checked.moves == (Move(player_id=WR3, from_slot=FLEX, to_slot=None),)
