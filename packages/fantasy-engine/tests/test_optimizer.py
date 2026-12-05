"""A lineup two points short of the best one reads exactly like the best one.

Nothing downstream catches it: the owner is shown a plausible lineup, the
platform accepts it, and the matchup is lost by less than the roster held. So
the total is checked against a search that shares none of the optimizer's
structure, and the rules that decide between assignments worth the same are
checked one at a time.
"""

import random
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fantasy_engine import (
    LineupCandidate,
    LockState,
    OptimalLineup,
    Placement,
    PlayerGame,
    Position,
    Scenario,
    Starter,
    best_chance_lineup,
    compare_lineup_scenarios,
    fix_obvious_faults,
    optimize_current_lineup,
    player_locks,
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


def candidate(
    player_id: int,
    eligible: frozenset[int],
    slot: int,
    projection: float | None,
    kickoff: datetime | None = SUNDAY,
) -> LineupCandidate:
    return LineupCandidate(
        player_id=player_id,
        eligible_slots=eligible,
        slot=slot,
        game=PlayerGame(kickoff=kickoff),
        projection=projection,
        ruled_out=False,
    )


ROSTER = (
    candidate(QB, QB_SLOTS, QB_SLOT, 18.0, THURSDAY),
    candidate(RB1, RB_SLOTS, RB_SLOT, 15.0),
    candidate(RB2, RB_SLOTS, RB_SLOT, 12.0),
    candidate(RB3, RB_SLOTS, BENCH, 13.0, MONDAY),
    candidate(WR1, WR_SLOTS, WR_SLOT, 14.0),
    candidate(WR2, WR_SLOTS, WR_SLOT, 9.0),
    candidate(WR3, WR_SLOTS, FLEX, 11.0, THURSDAY),
    candidate(TE, TE_SLOTS, TE_SLOT, 8.0),
    candidate(K, K_SLOTS, K_SLOT, 7.0),
    candidate(DST, DST_SLOTS, DST_SLOT, 6.0),
)


def revised(
    projections: Mapping[int, float | None],
) -> tuple[LineupCandidate, ...]:
    """The same roster with the named players' projections replaced."""
    return tuple(
        replace(player, projection=projections[player.player_id])
        if player.player_id in projections
        else player
        for player in ROSTER
    )


def held(placements: Sequence[Placement], slot: int) -> set[int]:
    return {p.player_id for p in placements if p.slot == slot}


def applied(
    players: Sequence[LineupCandidate], lineup: OptimalLineup
) -> tuple[LineupCandidate, ...]:
    """The same roster with a recommendation carried out."""
    started = {p.player_id: p.slot for p in lineup.placements}
    return tuple(
        replace(player, slot=started.get(player.player_id, BENCH)) for player in players
    )


def highest_legal_total(
    players: Sequence[LineupCandidate],
    *,
    starting_slots: Mapping[int, int],
    now: datetime,
) -> float:
    """The best total any legal assignment reaches, searched seat by seat.

    The optimizer searches player by player and prunes nothing, so a search
    over the other axis agrees with it only if both are right. A seat whose
    holder has locked, or whom ESPN publishes no projection for, is not one of
    the seats being searched.
    """
    locks = player_locks({p.player_id: p.game for p in players}, now=now)
    seats = [
        slot for slot, count in sorted(starting_slots.items()) for _ in range(count)
    ]
    for player in players:
        held = (
            locks[player.player_id].state is LockState.LOCKED
            or player.projection is None
        )
        if held and player.slot in seats:
            seats.remove(player.slot)
    pool = [
        player
        for player in players
        if locks[player.player_id].state is not LockState.LOCKED
        and player.projection is not None
    ]

    def search(index: int, used: frozenset[int]) -> float:
        if index == len(seats):
            return 0.0
        best = search(index + 1, used)
        for player in pool:
            eligible = player.eligible_slots | {player.slot}
            if player.player_id in used or seats[index] not in eligible:
                continue
            assert player.projection is not None
            best = max(
                best,
                player.projection + search(index + 1, used | {player.player_id}),
            )
        return best

    return search(0, frozenset())


def rosters(count: int) -> Iterator[tuple[LineupCandidate, ...]]:
    """Small rosters drawn to hit the cases a fixture is chosen to avoid."""
    positions = (QB_SLOTS, RB_SLOTS, WR_SLOTS, TE_SLOTS, K_SLOTS, DST_SLOTS)
    slots = {QB_SLOT: 1, RB_SLOT: 1, WR_SLOT: 1, FLEX: 1}
    draw = random.Random(20260906)
    for _ in range(count):
        players: list[LineupCandidate] = []
        seats = [slot for slot, held_count in slots.items() for _ in range(held_count)]
        for player_id in range(1001, 1009):
            eligible = draw.choice(positions)
            fits = [slot for slot in seats if slot in eligible]
            slot = draw.choice(fits) if fits and draw.random() < 0.7 else BENCH
            if slot != BENCH:
                seats.remove(slot)
            players.append(
                candidate(
                    player_id,
                    eligible,
                    slot,
                    draw.choice([None, -1.5, 0.0, 4.0, 9.0, 13.5, 21.0]),
                    draw.choice([THURSDAY, SUNDAY, MONDAY, None]),
                )
            )
        yield tuple(players)


@pytest.mark.parametrize("now", [BEFORE_KICKOFF, FRIDAY], ids=["open", "thursday_gone"])
def test_the_total_matches_an_exhaustive_search_over_the_other_axis(
    now: datetime,
) -> None:
    slots = {QB_SLOT: 1, RB_SLOT: 1, WR_SLOT: 1, FLEX: 1}

    for players in rosters(40):
        best = optimize_current_lineup(players, starting_slots=slots, now=now)

        assert best.recommended_points == pytest.approx(
            highest_legal_total(players, starting_slots=slots, now=now)
        )


def test_a_locked_seat_is_kept_and_priced_apart_from_the_decision() -> None:
    # Thursday has kicked off, so the quarterback and the flex receiver are
    # where they will play whatever the bench is worth.
    best = optimize_current_lineup(ROSTER, starting_slots=STARTING, now=FRIDAY)

    assert Placement(slot=QB_SLOT, player_id=QB) in best.placements
    assert Placement(slot=FLEX, player_id=WR3) in best.placements
    assert best.locked_points == 29.0
    assert best.recommended_points == 72.0
    assert all(move.player_id not in (QB, WR3) for move in best.changes)


def test_a_locked_bench_player_is_never_started() -> None:
    # The bench runner who would take a starting seat kicks off Thursday, so
    # his thirteen points are unreachable from Friday on.
    bench_beats_a_starter = tuple(
        replace(player, game=PlayerGame(kickoff=THURSDAY))
        if player.player_id == RB3
        else player
        for player in revised({RB2: 9.0})
    )

    best = optimize_current_lineup(
        bench_beats_a_starter, starting_slots=STARTING, now=FRIDAY
    )

    assert all(placement.player_id != RB3 for placement in best.placements)


def test_a_seat_stays_swappable_where_the_points_are_the_same() -> None:
    # Two receivers projected alike, one gone on Thursday and one playable
    # until Sunday afternoon. Both lineups are worth the same, and only one of
    # them still has a flex to fill on Sunday morning.
    tied = revised({WR2: 11.0, RB3: 5.0})

    best = optimize_current_lineup(tied, starting_slots=STARTING, now=BEFORE_KICKOFF)

    assert held(best.placements, FLEX) == {WR2}
    assert held(best.placements, WR_SLOT) == {WR1, WR3}
    assert best.recommended_gain == 0.0
    assert best.deadline.at == THURSDAY


def test_the_recommendation_is_where_the_optimizer_stops() -> None:
    # A lineup that is asked to churn every time it is audited is one the
    # owner learns to stop reading.
    once = optimize_current_lineup(ROSTER, starting_slots=STARTING, now=BEFORE_KICKOFF)

    again = optimize_current_lineup(
        applied(ROSTER, once), starting_slots=STARTING, now=BEFORE_KICKOFF
    )

    assert once.changes != ()
    assert again.changes == ()
    assert again.recommended_gain == 0.0
    assert again.recommended_points == once.recommended_points


def test_a_lineup_left_alone_gains_exactly_nothing_at_published_precision() -> None:
    # ESPN publishes figures to eight places, and summing those in two orders
    # can differ in the last bit, which would report a lineup nobody touched
    # as gaining something just off zero.
    published = revised(
        {
            QB: None,
            RB1: 16.19558458,
            RB2: 20.32962969,
            RB3: 12.96908994,
            WR1: 16.88544031,
            WR2: 20.42562957,
            WR3: 18.23699198,
            TE: 11.22364671,
            K: 9.78021051,
            DST: 8.06225504,
        }
    )
    once = optimize_current_lineup(
        published, starting_slots=STARTING, now=BEFORE_KICKOFF
    )

    again = optimize_current_lineup(
        applied(published, once), starting_slots=STARTING, now=BEFORE_KICKOFF
    )

    assert again.changes == ()
    assert again.recommended_gain == 0.0


def test_an_empty_seat_beats_a_player_projected_below_zero() -> None:
    # A defense can lose a league points outright, and a seat nobody worth
    # starting is left for is better held open than filled.
    costly = revised({RB3: -2.0, WR2: -1.0, WR3: -4.0})

    best = optimize_current_lineup(costly, starting_slots=STARTING, now=BEFORE_KICKOFF)

    assert best.vacant == (WR_SLOT, FLEX)
    assert best.recommended_points == 80.0


def test_two_seats_closing_together_are_not_swapped_for_nothing() -> None:
    # Most of a week's games start at once. Ranked apart, every pair of equal
    # runners looks like a flexibility gain, and the audit asks the owner to
    # churn the lineup each time it runs.
    together = (
        candidate(RB1, RB_SLOTS, FLEX, 12.0),
        candidate(RB2, RB_SLOTS, RB_SLOT, 12.0),
        candidate(WR1, WR_SLOTS, BENCH, 5.0),
    )

    best = optimize_current_lineup(
        together, starting_slots={RB_SLOT: 1, FLEX: 1}, now=BEFORE_KICKOFF
    )

    assert best.changes == ()
    assert best.recommended_gain == 0.0


def test_a_starter_nobody_published_a_number_for_keeps_his_seat() -> None:
    # Benching him is an act, and the only thing supporting it is a comparison
    # against a figure nobody published. Dropping him from the search instead
    # hands the seat to a worse player and reports the difference as a gain.
    unknown_starter = revised({WR3: None})

    best = optimize_current_lineup(
        unknown_starter, starting_slots=STARTING, now=BEFORE_KICKOFF
    )

    assert Placement(slot=FLEX, player_id=WR3) in best.placements
    assert all(move.player_id != WR3 for move in best.changes)
    assert best.unprojected == (WR3,)
    assert best.recommended_gain == 1.0


@pytest.mark.parametrize("published", [None, 7.42], ids=["empty", "figure"])
def test_a_starter_on_a_bye_is_benched_whatever_was_published(
    published: float | None,
) -> None:
    # ESPN attaches an empty projection to a player on a bye, which reads as no
    # figure at all, and sometimes a real one. Either way he holds a seat that
    # scores nothing.
    on_bye = tuple(
        replace(player, game=None, projection=published)
        if player.player_id == WR1
        else player
        for player in ROSTER
    )

    best = optimize_current_lineup(on_bye, starting_slots=STARTING, now=BEFORE_KICKOFF)

    assert WR1 not in {placement.player_id for placement in best.placements}
    assert best.unprojected == ()
    assert best.total_points is not None


@pytest.mark.parametrize("published", [None, 0.43], ids=["empty", "figure"])
def test_a_starter_ruled_out_is_benched_whatever_was_published(
    published: float | None,
) -> None:
    # ESPN may still publish a figure for him or none. Either way his seat
    # scores nothing, in the lineup as it stands as much as in the optimum.
    out = tuple(
        replace(player, projection=published, ruled_out=True)
        if player.player_id == WR1
        else player
        for player in ROSTER
    )

    best = optimize_current_lineup(out, starting_slots=STARTING, now=BEFORE_KICKOFF)

    assert WR1 not in {placement.player_id for placement in best.placements}
    assert best.ruled_out == (WR1,)
    assert best.unprojected == ()
    assert best.total_points == 99.0
    assert best.recommended_gain == 13.0


def test_a_starter_ruled_out_after_his_kickoff_keeps_a_seat_worth_nothing() -> None:
    # Nothing can move him once Thursday has kicked off, so he keeps the flex,
    # but it adds nothing to the locked points.
    out = tuple(
        replace(player, ruled_out=True) if player.player_id == WR3 else player
        for player in ROSTER
    )

    best = optimize_current_lineup(out, starting_slots=STARTING, now=FRIDAY)

    assert Placement(slot=FLEX, player_id=WR3) in best.placements
    assert best.ruled_out == (WR3,)
    assert best.locked_points == 18.0


def test_a_scenario_starting_a_player_ruled_out_prices_him_at_nothing() -> None:
    # Whatever ESPN still publishes for him, starting him costs the whole
    # projection of the starter he displaces.
    out = tuple(
        replace(player, ruled_out=True) if player.player_id == RB3 else player
        for player in ROSTER
    )

    compared = compare_lineup_scenarios(
        out,
        [Scenario(name="start him anyway", require=frozenset({RB3}))],
        starting_slots=STARTING,
        now=BEFORE_KICKOFF,
    )
    forced = compared.scenarios[0]

    assert RB3 not in {p.player_id for p in compared.baseline.placements}
    assert forced.lineup is not None
    assert RB3 in {p.player_id for p in forced.lineup.placements}
    assert forced.cost == 9.0


def test_an_unprojected_player_is_named_rather_than_started_or_valued() -> None:
    unknown = revised({RB3: None})

    best = optimize_current_lineup(unknown, starting_slots=STARTING, now=BEFORE_KICKOFF)

    assert best.unprojected == (RB3,)
    assert all(placement.player_id != RB3 for placement in best.placements)


@pytest.mark.parametrize(
    ("now", "named"),
    [(BEFORE_KICKOFF, (RB3,)), (FRIDAY, ())],
    ids=["seat_open", "seat_closed"],
)
def test_only_a_player_an_open_seat_still_admits_is_named_unresolved(
    now: datetime, named: tuple[int, ...]
) -> None:
    # The one seat this backup fits is the quarterback's, and once that
    # quarterback has kicked off nothing about the missing figure could change
    # the answer. Naming him then says the lineup is not the best one when it
    # is.
    backup = candidate(RB3, QB_SLOTS, BENCH, None)
    roster = (*(player for player in ROSTER if player.player_id != RB3), backup)

    best = optimize_current_lineup(roster, starting_slots=STARTING, now=now)

    assert best.unprojected == named


def test_a_seat_spent_on_a_required_player_is_not_still_winnable() -> None:
    # Requiring the quarterback spends the one seat the backup fits, so no
    # figure for the backup could have changed this answer.
    backup = candidate(RB3, QB_SLOTS, BENCH, None)
    roster = (*(player for player in ROSTER if player.player_id != RB3), backup)

    compared = compare_lineup_scenarios(
        roster,
        [Scenario(name="keep the quarterback", require=frozenset({QB}))],
        starting_slots=STARTING,
        now=BEFORE_KICKOFF,
    )
    kept = compared.scenarios[0]

    assert kept.lineup is not None
    assert kept.lineup.unprojected == ()
    assert compared.baseline.unprojected == (RB3,)


def test_a_locked_seat_nobody_published_a_number_for_withholds_its_total() -> None:
    best = optimize_current_lineup(
        revised({WR3: None}), starting_slots=STARTING, now=FRIDAY
    )

    assert Placement(slot=FLEX, player_id=WR3) in best.placements
    assert best.unprojected == (WR3,)
    assert best.locked_points is None
    assert best.recommended_points == 72.0


def test_holding_a_player_out_prices_the_fallback() -> None:
    compared = compare_lineup_scenarios(
        ROSTER,
        [Scenario(name="the flex receiver is out", without=frozenset({RB3}))],
        starting_slots=STARTING,
        now=BEFORE_KICKOFF,
    )
    fallback = compared.scenarios[0]

    assert fallback.lineup is not None
    assert all(p.player_id != RB3 for p in fallback.lineup.placements)
    assert fallback.cost == 4.0


def test_a_required_player_starts_and_the_departure_is_priced() -> None:
    # Nothing here says the owner is wrong to want him. It says what wanting
    # him costs, against the lineup he is being kept out of.
    compared = compare_lineup_scenarios(
        ROSTER,
        [Scenario(name="start the second receiver", require=frozenset({WR2}))],
        starting_slots=STARTING,
        now=BEFORE_KICKOFF,
    )
    forced = compared.scenarios[0]

    assert forced.lineup is not None
    assert WR2 in {p.player_id for p in forced.lineup.placements}
    assert forced.cost == 2.0


@pytest.mark.parametrize(
    "scenario",
    [
        Scenario(name="he is out", without=frozenset({WR3})),
        Scenario(name="start him anyway", require=frozenset({WR3})),
    ],
    ids=["without", "require"],
)
def test_a_scenario_turning_on_an_unpriced_player_carries_no_price(
    scenario: Scenario,
) -> None:
    # His seat is outside the baseline's total, since nothing supports pricing
    # it. Subtracting an answer that fills it reports the gap as a gain, and
    # holding a starter out comes back reading as points won by losing him.
    compared = compare_lineup_scenarios(
        revised({WR3: None}),
        [scenario],
        starting_slots=STARTING,
        now=BEFORE_KICKOFF,
    )
    turned = compared.scenarios[0]

    assert turned.lineup is not None
    assert turned.cost is None


def test_a_scenario_that_seats_an_unpublished_figure_withholds_its_total() -> None:
    # Requiring him is the only way to start him, and a total over his seat is
    # his unknown added in as zero.
    compared = compare_lineup_scenarios(
        revised({RB3: None}),
        [Scenario(name="start him anyway", require=frozenset({RB3}))],
        starting_slots=STARTING,
        now=BEFORE_KICKOFF,
    )
    forced = compared.scenarios[0]

    assert forced.lineup is not None
    assert RB3 in {p.player_id for p in forced.lineup.placements}
    assert forced.lineup.recommended_points is None
    assert forced.lineup.recommended_gain is None
    assert forced.lineup.unprojected == (RB3,)


def test_the_lineup_as_it_stands_is_not_priced_over_a_seat_carrying_no_figure() -> None:
    # He is started already and the owner keeps him, so his seat is inside the
    # movable set both totals cover rather than frozen out of it.
    compared = compare_lineup_scenarios(
        revised({WR3: None}),
        [Scenario(name="keep him", require=frozenset({WR3}))],
        starting_slots=STARTING,
        now=BEFORE_KICKOFF,
    )
    kept = compared.scenarios[0]

    assert kept.lineup is not None
    assert kept.lineup.current_points is None
    assert kept.lineup.recommended_points is None


def test_a_scenario_no_legal_lineup_meets_comes_back_empty() -> None:
    compared = compare_lineup_scenarios(
        ROSTER,
        [Scenario(name="the quarterback is out", without=frozenset({QB}))],
        starting_slots=STARTING,
        now=FRIDAY,
    )

    assert compared.scenarios[0].lineup is None
    assert compared.scenarios[0].cost is None


def test_a_scenario_that_cannot_seat_everyone_it_requires_comes_back_empty() -> None:
    # One runner slot and no flex, so the two of them do not both start. The
    # search reports that as no lineup at all rather than as a total.
    compared = compare_lineup_scenarios(
        ROSTER,
        [Scenario(name="start both runners", require=frozenset({RB1, RB2}))],
        starting_slots={QB_SLOT: 1, RB_SLOT: 1},
        now=BEFORE_KICKOFF,
    )

    assert compared.scenarios[0].lineup is None
    assert compared.scenarios[0].cost is None


def test_a_scenario_naming_somebody_else_is_refused() -> None:
    with pytest.raises(ValueError, match="not on this roster"):
        compare_lineup_scenarios(
            ROSTER,
            [Scenario(name="typo", without=frozenset({9999}))],
            starting_slots=STARTING,
            now=BEFORE_KICKOFF,
        )


def started(lineup: OptimalLineup) -> set[int]:
    return {placement.player_id for placement in lineup.placements}


def test_a_fix_replaces_a_starter_ruled_out_and_keeps_the_rest() -> None:
    # The flex receiver moves over to the receiver seat so the bench runner can
    # take the flex: the fix is the best repair, not the first one that fits.
    out = tuple(
        replace(player, ruled_out=True) if player.player_id == WR1 else player
        for player in ROSTER
    )

    fixed = fix_obvious_faults(out, starting_slots=STARTING, now=BEFORE_KICKOFF)

    assert started(fixed) == {QB, RB1, RB2, RB3, WR2, WR3, TE, K, DST}
    assert Placement(slot=FLEX, player_id=RB3) in fixed.placements


def test_a_fix_keeps_a_healthy_starter_the_bench_outprojects() -> None:
    # The bench runner is projected a point higher than the starter, which is
    # a choice a manager may have made rather than a mistake.
    fixed = fix_obvious_faults(ROSTER, starting_slots=STARTING, now=BEFORE_KICKOFF)

    assert RB2 in started(fixed)
    assert RB3 not in started(fixed)


@pytest.mark.parametrize("projection", [None, 0.0], ids=["none", "zero"])
def test_a_fix_replaces_a_starter_with_nothing_projected(
    projection: float | None,
) -> None:
    blank = revised({WR2: projection})

    fixed = fix_obvious_faults(blank, starting_slots=STARTING, now=BEFORE_KICKOFF)

    assert WR2 not in started(fixed)
    assert RB3 in started(fixed)


def test_a_fix_leaves_a_seat_that_has_kicked_off() -> None:
    out = tuple(
        replace(player, ruled_out=True) if player.player_id == WR3 else player
        for player in ROSTER
    )

    fixed = fix_obvious_faults(out, starting_slots=STARTING, now=FRIDAY)

    assert Placement(slot=FLEX, player_id=WR3) in fixed.placements


QB2, LATE_K = 1011, 1012
POSITIONS = {
    QB: Position.QB,
    QB2: Position.QB,
    RB1: Position.RB,
    RB2: Position.RB,
    RB3: Position.RB,
    WR1: Position.WR,
    WR2: Position.WR,
    WR3: Position.WR,
    TE: Position.TE,
    K: Position.K,
    LATE_K: Position.K,
    DST: Position.DST,
}
CLUBS = {QB: 1, WR1: 1, QB2: 3}
"""The first quarterback throws to the first receiver; nobody else shares a
game, so the only pull between starters is theirs."""


def with_backup(backup: float) -> tuple[LineupCandidate, ...]:
    return (*ROSTER, candidate(QB2, QB_SLOTS, BENCH, backup))


def as_starters(players: Sequence[LineupCandidate]) -> dict[int, Starter]:
    return {
        player.player_id: Starter(
            POSITIONS[player.player_id],
            player.projection or 0.0,
            club=CLUBS.get(player.player_id, player.player_id),
            facing=-player.player_id,
        )
        for player in players
    }


def opponent(total: float) -> list[Starter]:
    """Nine starters from games nobody else plays in, projected for `total`."""
    shape = (
        Position.QB,
        Position.RB,
        Position.RB,
        Position.WR,
        Position.WR,
        Position.WR,
        Position.TE,
        Position.K,
        Position.DST,
    )
    return [
        Starter(position, total / len(shape), club=100 + seat, facing=200 + seat)
        for seat, position in enumerate(shape)
    ]


@pytest.mark.parametrize(
    ("backup", "their_total", "quarterback"),
    [(17.9, 84.0, QB2), (18.1, 124.0, QB)],
    ids=["favourite", "underdog"],
)
def test_a_near_tie_goes_to_the_spread_the_matchup_wants(
    backup: float, their_total: float, quarterback: int
) -> None:
    # Ahead, the backup a tenth of a point behind is worth more for not
    # sharing a game with the first receiver. Behind, the starter a tenth of a
    # point behind is worth more for sharing it, which is what gives the
    # lineup a chance.
    players = with_backup(backup)

    best = best_chance_lineup(
        players,
        as_starters(players),
        opponent(their_total),
        starting_slots=STARTING,
        now=BEFORE_KICKOFF,
    )

    assert best is not None
    assert {QB, QB2} & started(best) == {quarterback}


def test_a_wide_gap_in_points_is_not_given_up_for_the_spread() -> None:
    players = with_backup(14.0)

    best = best_chance_lineup(
        players,
        as_starters(players),
        opponent(84.0),
        starting_slots=STARTING,
        now=BEFORE_KICKOFF,
    )

    assert best is not None
    assert started(best) == started(
        optimize_current_lineup(players, starting_slots=STARTING, now=BEFORE_KICKOFF)
    )


def test_a_seat_that_has_kicked_off_is_not_searched_for_the_spread() -> None:
    players = with_backup(17.9)

    best = best_chance_lineup(
        players,
        as_starters(players),
        opponent(84.0),
        starting_slots=STARTING,
        now=FRIDAY,
    )

    assert best is not None
    assert Placement(slot=QB_SLOT, player_id=QB) in best.placements


def test_a_lineup_missing_a_starter_has_no_chance_to_compare() -> None:
    players = with_backup(17.9)
    starters = as_starters(players)
    del starters[TE]

    assert (
        best_chance_lineup(
            players,
            starters,
            opponent(84.0),
            starting_slots=STARTING,
            now=BEFORE_KICKOFF,
        )
        is None
    )


def test_a_tie_on_chance_keeps_the_points_answer_and_its_swappable_seat() -> None:
    # Two kickers projected alike, one playing Monday night. Neither shares a
    # game with anybody, so the chance cannot tell them apart, and the points
    # answer starts the one whose seat stays open longer.
    players = (*with_backup(10.0), candidate(LATE_K, K_SLOTS, BENCH, 7.0, MONDAY))

    best = best_chance_lineup(
        players,
        as_starters(players),
        opponent(84.0),
        starting_slots=STARTING,
        now=BEFORE_KICKOFF,
    )
    points = optimize_current_lineup(
        players, starting_slots=STARTING, now=BEFORE_KICKOFF
    )

    assert LATE_K in started(points)
    assert best == points
