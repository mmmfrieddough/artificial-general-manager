"""A trade read off the names it moves is a trade priced by nobody's lineup.

The package below is worth one point to the team sending the better player and
costs the other one, read that way, and both teams improve once the lineups
each side would actually field are solved. Every failure here answers with a
figure that reads as measured.
"""

from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fantasy_engine import (
    LineupCandidate,
    PlayerGame,
    TradedPlayer,
    TradeEvaluation,
    TradeFault,
    TradeProblem,
    TradeTeam,
    calculate_roster_surplus,
    evaluate_trade,
)

EASTERN = ZoneInfo("America/New_York")
THURSDAY = datetime(2026, 9, 10, 20, 15, tzinfo=EASTERN)
SUNDAY = datetime(2026, 9, 13, 13, 0, tzinfo=EASTERN)
FRIDAY = datetime(2026, 9, 11, 12, 0, tzinfo=EASTERN)
"""After the Thursday game and before the Sunday ones."""

NOVEMBER = datetime(2026, 11, 24, 12, 0, tzinfo=EASTERN)
"""The league's trade deadline, which every trade below is inside."""

QB_SLOT, RB_SLOT, WR_SLOT, FLEX, BENCH = 0, 2, 4, 23, 20
STARTING = {QB_SLOT: 1, RB_SLOT: 1, WR_SLOT: 1, FLEX: 1}
CAPACITY = 6

QB_SLOTS = frozenset({QB_SLOT, BENCH})
RB_SLOTS = frozenset({RB_SLOT, FLEX, BENCH})
WR_SLOTS = frozenset({WR_SLOT, FLEX, BENCH})

DEEP, THIN = 1, 2
"""The two teams: one carrying runners it cannot start, one receivers."""

QB_A, RB1_A, RB2_A, RB3_A, WR1_A, WR2_A = 11, 12, 13, 14, 15, 16
QB_B, WR1_B, WR2_B, WR3_B, RB1_B = 21, 22, 23, 24, 25
FREE_RECEIVER, RESERVED = 31, 41


def candidate(
    player_id: int,
    eligible: frozenset[int],
    slot: int,
    projection: float | None,
    kickoff: datetime = SUNDAY,
) -> LineupCandidate:
    return LineupCandidate(
        player_id=player_id,
        eligible_slots=eligible,
        slot=slot,
        game=PlayerGame(kickoff=kickoff),
        projection=projection,
    )


DEEP_ROSTER = (
    candidate(QB_A, QB_SLOTS, QB_SLOT, 20.0),
    candidate(RB1_A, RB_SLOTS, RB_SLOT, 15.0),
    candidate(RB2_A, RB_SLOTS, FLEX, 13.0),
    candidate(RB3_A, RB_SLOTS, BENCH, 11.0),
    candidate(WR1_A, WR_SLOTS, WR_SLOT, 8.0),
    candidate(WR2_A, WR_SLOTS, BENCH, 2.0),
)
DEEP_BEST = 20.0 + 15.0 + 8.0 + 13.0
"""Two of its three runners start; the third fills no slot the league seats."""

THIN_ROSTER = (
    candidate(QB_B, QB_SLOTS, QB_SLOT, 19.0),
    candidate(WR1_B, WR_SLOTS, WR_SLOT, 17.0),
    candidate(WR2_B, WR_SLOTS, FLEX, 14.0),
    candidate(WR3_B, WR_SLOTS, BENCH, 12.0),
    candidate(RB1_B, RB_SLOTS, RB_SLOT, 6.0),
)
THIN_BEST = 19.0 + 6.0 + 17.0 + 14.0

HELD_BY = {player.player_id: DEEP for player in DEEP_ROSTER} | {
    player.player_id: THIN for player in THIN_ROSTER
}

FACTS = (
    *(
        TradedPlayer(player_id, held_by, PlayerGame(kickoff=SUNDAY))
        for player_id, held_by in HELD_BY.items()
    ),
    TradedPlayer(FREE_RECEIVER, None, PlayerGame(kickoff=SUNDAY)),
    TradedPlayer(RESERVED, DEEP, PlayerGame(kickoff=SUNDAY)),
)
"""`RESERVED` is held by the deep team and absent from the roster it brings,
which is where an injured reserve place shows."""

ARRIVALS = (
    *(replace(player, slot=BENCH) for player in DEEP_ROSTER + THIN_ROSTER),
    candidate(FREE_RECEIVER, WR_SLOTS, BENCH, 10.0),
)
"""Everyone the trade could move, as the roster receiving him finds him: on the
bench, whatever slot he holds where he is now."""


def evaluate(
    deep: TradeTeam | None = None,
    thin: TradeTeam | None = None,
    *,
    now: datetime = FRIDAY,
    trades_close: datetime = NOVEMBER,
    facts: tuple[TradedPlayer, ...] = FACTS,
) -> TradeEvaluation:
    return evaluate_trade(
        [
            deep or TradeTeam(DEEP, DEEP_ROSTER, sends=frozenset({RB3_A})),
            thin or TradeTeam(THIN, THIN_ROSTER, sends=frozenset({WR3_B})),
        ],
        named=facts,
        arrivals=ARRIVALS,
        starting_slots=STARTING,
        capacity=CAPACITY,
        now=now,
        trades_close=trades_close,
    )


def problems(evaluation: TradeEvaluation) -> list[TradeProblem]:
    return list(evaluation.check.problems)


def test_both_sides_gain_from_a_package_the_names_say_one_of_them_loses() -> None:
    # The bench runner leaving is worth 11 and the bench receiver arriving 12,
    # so read off the two figures the deep team gains a point and the thin team
    # gives one up, which is an offer it would decline. Each side is trading a
    # player it cannot start for one it can.
    evaluated = evaluate()
    deep, thin = evaluated.teams

    assert evaluated.check.legal
    assert deep.current.total_points == pytest.approx(DEEP_BEST)
    assert thin.current.total_points == pytest.approx(THIN_BEST)
    assert deep.lineup is not None and thin.lineup is not None
    assert deep.lineup.total_points == pytest.approx(20.0 + 15.0 + 12.0 + 13.0)
    assert thin.lineup.total_points == pytest.approx(19.0 + 11.0 + 17.0 + 14.0)
    assert deep.gain == pytest.approx(4.0)
    assert thin.gain == pytest.approx(5.0)


def test_a_side_holds_the_places_it_frees_and_spends_what_arrives() -> None:
    evaluated = evaluate()
    deep, thin = evaluated.teams

    assert (deep.open_spots, deep.open_spots_after) == (0, 0)
    assert (thin.open_spots, thin.open_spots_after) == (1, 1)


def test_a_package_the_roster_has_no_room_for_leaves_both_sides_unpriced() -> None:
    # Two players for one, into a roster with no place free. Answered as legal
    # it is an offer the platform refuses, and pricing it would answer about a
    # roster this team cannot hold.
    evaluated = evaluate(
        thin=TradeTeam(THIN, THIN_ROSTER, sends=frozenset({WR3_B, WR2_B}))
    )
    deep, thin = evaluated.teams

    assert problems(evaluated) == [
        TradeProblem(TradeFault.OVER_ROSTER_LIMIT, DEEP, None)
    ]
    assert deep.open_spots_after == -1
    assert deep.lineup is None and thin.lineup is None
    assert deep.gain is None and thin.gain is None


def test_a_follow_on_acquisition_fills_the_place_the_package_opens() -> None:
    # Two runners for one receiver leaves the deep team a place and a hole in
    # the flex. Priced without the pickup that fills it, the package reads as a
    # point worse than standing still rather than a point better.
    opened = evaluate(
        deep=TradeTeam(DEEP, DEEP_ROSTER, sends=frozenset({RB2_A, RB3_A}))
    )
    filled = evaluate(
        deep=TradeTeam(
            DEEP,
            DEEP_ROSTER,
            sends=frozenset({RB2_A, RB3_A}),
            adds=frozenset({FREE_RECEIVER}),
        )
    )

    assert opened.teams[0].gain == pytest.approx(-1.0)
    assert opened.teams[0].open_spots_after == 1
    assert filled.teams[0].gain == pytest.approx(1.0)
    assert filled.teams[0].open_spots_after == 0


def test_a_drop_makes_room_for_the_second_player_arriving() -> None:
    # Two for one into a roster with no place free, which the same package
    # without the drop is refused for. What the pair is worth has to be priced
    # on the roster the drop leaves rather than on the one it started from.
    evaluated = evaluate(
        deep=TradeTeam(
            DEEP,
            DEEP_ROSTER,
            sends=frozenset({RB3_A}),
            drops=frozenset({WR2_A}),
        ),
        thin=TradeTeam(THIN, THIN_ROSTER, sends=frozenset({WR3_B, WR2_B})),
    )
    deep, thin = evaluated.teams

    assert evaluated.check.legal
    assert deep.open_spots_after == 0
    assert deep.lineup is not None
    assert deep.lineup.total_points == pytest.approx(20.0 + 15.0 + 14.0 + 13.0)
    assert deep.gain == pytest.approx(6.0)
    assert thin.open_spots_after == 2


def test_a_player_given_up_two_ways_at_once_is_given_up_neither() -> None:
    # Sent and dropped, which the platform has no transaction for. Answered as
    # legal it frees the place twice and prices a roster nobody can reach.
    evaluated = evaluate(
        deep=TradeTeam(
            DEEP,
            DEEP_ROSTER,
            sends=frozenset({RB3_A}),
            drops=frozenset({RB3_A}),
        )
    )

    assert problems(evaluated) == [TradeProblem(TradeFault.NAMED_TWICE, DEEP, RB3_A)]
    assert evaluated.teams[0].lineup is None


def test_a_player_the_other_side_holds_is_neither_sent_nor_acquired() -> None:
    evaluated = evaluate(
        deep=TradeTeam(
            DEEP,
            DEEP_ROSTER,
            sends=frozenset({RB3_A, WR3_B}),
            adds=frozenset({WR2_B}),
        )
    )

    assert problems(evaluated) == [
        TradeProblem(TradeFault.NOT_HELD, DEEP, WR3_B),
        TradeProblem(TradeFault.NOT_AVAILABLE, DEEP, WR2_B),
    ]


def test_a_trade_reads_its_own_lock_rather_than_the_lineup_one() -> None:
    # His game is still ahead, so his lineup is editable and his trade is not.
    # A trade answered on the lineup flag beside it is one the platform will
    # not accept.
    locked = tuple(
        replace(fact, game=PlayerGame(kickoff=SUNDAY, reported_locked=True))
        if fact.player_id == WR3_B
        else fact
        for fact in FACTS
    )
    evaluated = evaluate(facts=locked)

    assert problems(evaluated) == [TradeProblem(TradeFault.LOCKED, THIN, WR3_B)]
    assert evaluated.check.deadline.locked == (WR3_B,)


def test_nothing_is_legal_once_the_league_has_stopped_accepting_trades() -> None:
    evaluated = evaluate(trades_close=THURSDAY)

    assert problems(evaluated) == [TradeProblem(TradeFault.PAST_DEADLINE, None, None)]
    assert evaluated.teams[0].lineup is None


def test_a_player_held_outside_the_roster_a_side_brings_is_refused() -> None:
    # An injured reserve place is held beside the roster rather than inside it,
    # and what it becomes on the other team is not read here. Answered as an
    # ordinary trade it would price a player one roster keeps and the other
    # cannot hold.
    with pytest.raises(ValueError, match="injured reserve"):
        evaluate(deep=TradeTeam(DEEP, DEEP_ROSTER, sends=frozenset({RESERVED})))


def test_a_trade_naming_a_player_it_carries_no_facts_for_is_refused() -> None:
    with pytest.raises(ValueError, match="no facts"):
        evaluate(deep=TradeTeam(DEEP, DEEP_ROSTER, sends=frozenset({999})))


def test_a_third_runner_who_starts_nowhere_costs_nothing_to_give_up() -> None:
    # ESPN projects him for 11, which is what a roster reading its own players
    # would think it was giving up. The lineup does not miss him at all.
    surplus = calculate_roster_surplus(DEEP_ROSTER, starting_slots=STARTING, now=FRIDAY)
    costs = {player.player_id: player.cost for player in surplus.players}

    assert surplus.lineup.total_points == pytest.approx(DEEP_BEST)
    assert costs[RB3_A] == pytest.approx(0.0)
    assert costs[RB2_A] == pytest.approx(2.0)
    assert costs[QB_A] == pytest.approx(20.0)


def test_a_cost_is_withheld_where_a_seat_holds_a_player_with_no_figure() -> None:
    # Neither lineup can be totalled, so every cost here would be the
    # difference between two sums that each counted him as zero.
    roster = tuple(
        replace(player, projection=None) if player.player_id == RB1_A else player
        for player in DEEP_ROSTER
    )
    surplus = calculate_roster_surplus(roster, starting_slots=STARTING, now=FRIDAY)

    assert surplus.lineup.total_points is None
    assert all(player.cost is None for player in surplus.players)
