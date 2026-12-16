"""A search that quietly dropped the answer reads exactly like one that found
nothing, so every bound below is asserted alongside what came back.

One roster carries runners it cannot start and the other receivers, so each is
short of exactly what the other has spare. That is the trade the search exists
to find, and neither side has a reason to accept an offer that only helps the
other.
"""

from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fantasy_engine import (
    WORKING_BOUNDS,
    CoveragePlayer,
    Horizon,
    LineupCandidate,
    PackageSearch,
    PlayerGame,
    Position,
    SearchBounds,
    SearchSide,
    enumerate_trade_packages,
    required_starts,
)

EASTERN = ZoneInfo("America/New_York")
SUNDAY = datetime(2026, 9, 13, 13, 0, tzinfo=EASTERN)
NEXT_SUNDAY = datetime(2026, 9, 20, 13, 0, tzinfo=EASTERN)
FRIDAY = datetime(2026, 9, 11, 12, 0, tzinfo=EASTERN)
QB_SLOT, RB_SLOT, WR_SLOT, FLEX, BENCH = 0, 2, 4, 23, 20
STARTING = {QB_SLOT: 1, RB_SLOT: 1, WR_SLOT: 1, FLEX: 1}
CAPACITY = 6

QB_SLOTS = frozenset({QB_SLOT, BENCH})
RB_SLOTS = frozenset({RB_SLOT, FLEX, BENCH})
WR_SLOTS = frozenset({WR_SLOT, FLEX, BENCH})

DEEP, THIN, MIRROR = 1, 2, 3
QB_A, RB1_A, RB2_A, RB3_A, WR1_A, WR2_A = 11, 12, 13, 14, 15, 16
QB_B, WR1_B, WR2_B, WR3_B, RB1_B = 21, 22, 23, 24, 25

THIS_WEEK, NEXT_WEEK = 1, 2
PERIODS = (THIS_WEEK, NEXT_WEEK)

POSITIONS = {
    QB_SLOT: Position.QB,
    RB_SLOT: Position.RB,
    WR_SLOT: Position.WR,
}


def candidate(
    player_id: int, eligible: frozenset[int], slot: int, projection: float
) -> LineupCandidate:
    return LineupCandidate(
        player_id=player_id,
        eligible_slots=eligible,
        slot=slot,
        game=PlayerGame(kickoff=SUNDAY),
        projection=projection,
        ruled_out=False,
    )


DEEP_ROSTER = (
    candidate(QB_A, QB_SLOTS, QB_SLOT, 20.0),
    candidate(RB1_A, RB_SLOTS, RB_SLOT, 15.0),
    candidate(RB2_A, RB_SLOTS, FLEX, 13.0),
    candidate(RB3_A, RB_SLOTS, BENCH, 11.0),
    candidate(WR1_A, WR_SLOTS, WR_SLOT, 8.0),
    candidate(WR2_A, WR_SLOTS, BENCH, 2.0),
)
"""Three runners for two seats, and a receiver behind the one it starts."""

DEEP_BEST = 20.0 + 15.0 + 8.0 + 13.0
"""Its quarterback, its best runner, its receiver, and the second runner in the
flex; the third runner fills no seat the league starts."""

THIN_ROSTER = (
    candidate(QB_B, QB_SLOTS, QB_SLOT, 19.0),
    candidate(WR1_B, WR_SLOTS, WR_SLOT, 17.0),
    candidate(WR2_B, WR_SLOTS, FLEX, 14.0),
    candidate(WR3_B, WR_SLOTS, BENCH, 12.0),
    candidate(RB1_B, RB_SLOTS, RB_SLOT, 6.0),
)
"""The same roster the other way round: receivers to spare, one runner."""


def position_of(player: LineupCandidate) -> Position:
    seat = next(slot for slot in sorted(player.eligible_slots) if slot in POSITIONS)
    return POSITIONS[seat]


def covering(player: LineupCandidate, slot: int | None = None) -> CoveragePlayer:
    """The same player as the weeks ahead find him."""
    return CoveragePlayer(
        player_id=player.player_id,
        position=position_of(player),
        eligible_slots=player.eligible_slots,
        slot=player.slot if slot is None else slot,
        games={
            THIS_WEEK: PlayerGame(kickoff=SUNDAY),
            NEXT_WEEK: PlayerGame(kickoff=NEXT_SUNDAY),
        },
        ruled_out=frozenset(),
    )


def mirrored(roster: tuple[LineupCandidate, ...]) -> tuple[LineupCandidate, ...]:
    """The same roster under different ids, which is a league where neither
    side is short of anything the other has spare."""
    return tuple(replace(player, player_id=player.player_id + 100) for player in roster)


def side(
    team_id: int, roster: tuple[LineupCandidate, ...], *, locked: frozenset[int]
) -> SearchSide:
    return SearchSide(
        team_id=team_id,
        players=roster,
        coverage=tuple(covering(player) for player in roster),
        games={
            player.player_id: PlayerGame(
                kickoff=SUNDAY, reported_locked=player.player_id in locked
            )
            for player in roster
        },
    )


def search(
    mine: tuple[LineupCandidate, ...] = DEEP_ROSTER,
    theirs: tuple[LineupCandidate, ...] = THIN_ROSTER,
    *,
    team_id: int = THIN,
    bounds: SearchBounds = WORKING_BOUNDS,
    locked: frozenset[int] = frozenset(),
    now: datetime = FRIDAY,
    review: timedelta = timedelta(hours=24),
    position_limits: dict[Position, int] | None = None,
) -> PackageSearch:
    rosters = mine + theirs
    coverage = tuple(covering(player) for player in rosters)
    return enumerate_trade_packages(
        side(DEEP, mine, locked=locked),
        [side(team_id, theirs, locked=locked)],
        arrivals=[replace(player, slot=BENCH) for player in rosters],
        horizon=Horizon(
            periods=PERIODS,
            current_period=THIS_WEEK,
            required=required_starts(coverage, starting_slots=STARTING),
            arriving=tuple(covering(player, slot=BENCH) for player in rosters),
        ),
        starting_slots=STARTING,
        capacity=CAPACITY,
        position_limits=position_limits or {},
        review=review,
        now=now,
        bounds=bounds,
    )


def test_the_best_package_is_priced_on_the_roster_it_leaves_each_side() -> None:
    # The runner leaving cannot be started and the receiver arriving takes the
    # seat a worse one held, so the deep team gains the difference. Adding what
    # the departure costs to what the arrival is worth answers a different
    # question: the runner is worth nothing where he sits and the receiver nine
    # beside a roster that still holds him, and that pair says thirteen.
    found = search()
    best = found.packages[0]

    assert (best.owner.sends, best.counterparty.sends) == ((RB3_A,), (WR1_B,))
    assert best.owner.gain == pytest.approx(20.0 + 15.0 + 17.0 + 13.0 - DEEP_BEST)
    assert best.counterparty.gain == pytest.approx(0.0)
    assert found.owner_thin == (Position.QB, Position.WR)
    assert found.counterparties[0].thin == (Position.QB, Position.RB)


def test_a_package_leaving_a_side_over_a_limit_names_the_drop_it_needs() -> None:
    # The owner takes a third receiver where the league allows two. Only a
    # receiver dropped beside the trade clears it, and a drop of any player,
    # which is all a free place needs, would not.
    best = search(position_limits={Position.WR: 2}).packages[0]

    assert best.owner.drops_required == 1
    assert best.owner.drops_at == (Position.WR,)
    assert best.counterparty.drops_at == ()


def test_a_package_bringing_a_side_back_within_its_limit_needs_no_drop() -> None:
    # The owner already holds three runners against a limit of two, and every
    # package sending one leaves it within the limit.
    found = search(position_limits={Position.RB: 2})

    assert found.packages
    assert all(package.owner.drops_required == 0 for package in found.packages)


def test_a_package_the_counterparty_gains_nothing_from_is_never_offered() -> None:
    # The bench runner for both of the receivers it cannot spare is the largest
    # gain on the board for the owner and the reason the other side would
    # decline: it is left worse off in points, and a runner arriving where a
    # second receiver leaves is no deeper anywhere.
    found = search()

    assert all(
        (package.owner.sends, package.counterparty.sends) != ((RB3_A,), (WR1_B, WR2_B))
        for package in found.packages
    )
    assert found.tally.refused_by_counterparty > 0
    assert all(package.counterparty.team_id == THIN for package in found.packages)


def test_a_larger_package_that_only_gives_more_away_is_not_returned() -> None:
    # Swapping quarterbacks on top of the runner for the receiver costs the
    # deep team a point and hands the thin one a point. The thin team already
    # takes the smaller trade, so the larger one only gives something away.
    exchanges = [
        (package.owner.sends, package.counterparty.sends)
        for package in search().packages
    ]

    assert ((RB3_A,), (WR1_B,)) in exchanges
    assert ((QB_A, RB3_A), (QB_B, WR1_B)) not in exchanges


def test_depth_counts_as_a_reason_to_accept_where_points_do_not() -> None:
    # A thin team whose one runner is its best player gains nothing in points
    # from a bench runner arriving, and still cannot fill the seat in a week
    # that runner misses. What it accepts the package for is the second body.
    stronger = tuple(
        replace(player, projection=20.0) if player.player_id == RB1_B else player
        for player in THIN_ROSTER
    )
    found = search(theirs=stronger, bounds=SearchBounds(assets=1))
    only = found.packages[0]

    assert (only.owner.sends, only.counterparty.sends) == ((RB3_A,), (WR1_B,))
    assert only.counterparty.gain == pytest.approx(-5.0)
    assert (only.counterparty.exposure, only.counterparty.exposure_after) == (4, 2)


def test_two_rosters_with_nothing_to_offer_each_other_produce_no_trade() -> None:
    # Every exchange between identical rosters costs one side exactly what it
    # gains the other, and neither is left able to fill a week it could not.
    found = search(theirs=mirrored(DEEP_ROSTER), team_id=MIRROR)

    assert found.packages == ()
    tally = found.tally
    assert tally.generated > 0
    assert tally.refused_by_owner + tally.refused_by_counterparty == tally.generated


def test_a_player_whose_trade_has_locked_is_never_offered() -> None:
    found = search(locked=frozenset({RB3_A}))

    assert (found.locked_out, found.counterparties[0].locked_out) == (1, 0)
    assert RB3_A not in found.counterparties[0].offered
    assert all(RB3_A not in package.owner.sends for package in found.packages)


def test_a_review_outlasting_the_kickoffs_leaves_nothing_to_offer_this_week() -> None:
    # Friday noon to the Sunday kickoffs is 49 hours, so a three-day review
    # holds any package to the period's end, where this week's points are gone.
    found = search(review=timedelta(days=3))

    assert found.packages == ()
    assert found.locked_out == len(DEEP_ROSTER)


def test_the_bounds_that_bit_are_reported_rather_than_left_out() -> None:
    whole = search()
    cut = search(bounds=SearchBounds(reviews=1))
    unpriced = search(bounds=SearchBounds(priced=1))

    assert len(cut.packages) == 1
    assert cut.packages[0] == whole.packages[0]
    assert cut.truncated == len(whole.packages) - 1 + whole.truncated
    # A search that ran out of room to solve reads exactly like one that found
    # the league holds nothing, which is the answer this figure separates.
    assert len(unpriced.packages) < len(whole.packages)
    assert unpriced.truncated > whole.truncated
