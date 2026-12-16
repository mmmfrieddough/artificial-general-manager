"""A trade read off the names it moves is a trade priced by nobody's lineup.

The package below is worth one point to the team sending the better player and
costs the other one, read that way, and both teams improve once the lineups
each side would actually field are solved. Every failure here answers with a
figure that reads as measured.
"""

from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fantasy_engine import (
    CoverageChange,
    CoveragePlayer,
    Horizon,
    LineupCandidate,
    Move,
    PlayerGame,
    Position,
    RosterPlayer,
    TradedPlayer,
    TradeEvaluation,
    TradeFault,
    TradeProblem,
    TradeTeam,
    calculate_roster_surplus,
    evaluate_trade,
    required_starts,
)
from fantasy_engine.availability import VACANT_SLOT_SHARE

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

THIS_WEEK, NEXT_WEEK, LAST_WEEK = 1, 2, 3
PERIODS = (THIS_WEEK, NEXT_WEEK)
SEASON_PERIODS = (NEXT_WEEK, LAST_WEEK)

POSITIONS = {
    QB_A: Position.QB,
    RB1_A: Position.RB,
    RB2_A: Position.RB,
    RB3_A: Position.RB,
    WR1_A: Position.WR,
    WR2_A: Position.WR,
    QB_B: Position.QB,
    WR1_B: Position.WR,
    WR2_B: Position.WR,
    WR3_B: Position.WR,
    RB1_B: Position.RB,
    FREE_RECEIVER: Position.WR,
}

ON_BYE = frozenset({RB1_A})
"""The deep team's remaining runner once it trades the other two away, which
is what makes next week a different question from this one."""


def covering(player: LineupCandidate, slot: int | None = None) -> CoveragePlayer:
    """The same player as the weeks ahead find him."""
    return CoveragePlayer(
        player_id=player.player_id,
        position=POSITIONS[player.player_id],
        eligible_slots=player.eligible_slots,
        slot=player.slot if slot is None else slot,
        games={
            THIS_WEEK: PlayerGame(kickoff=SUNDAY),
            NEXT_WEEK: (
                None
                if player.player_id in ON_BYE
                else PlayerGame(kickoff=datetime(2026, 9, 20, 13, 0, tzinfo=EASTERN))
            ),
        },
        ruled_out=frozenset(),
    )


DEEP_COVERAGE = tuple(covering(player) for player in DEEP_ROSTER)
THIN_COVERAGE = tuple(covering(player) for player in THIN_ROSTER)


def season(player: LineupCandidate) -> RosterPlayer:
    """The same player over the weeks after this one, projected for what he is
    projected for now, with the adjusted figure half the raw one."""
    assert player.projection is not None
    raw = {
        period: player.projection
        for period in SEASON_PERIODS
        if not (player.player_id in ON_BYE and period == NEXT_WEEK)
    }
    return RosterPlayer(
        player_id=player.player_id,
        eligible_slots=player.eligible_slots,
        adjusted_points={period: points / 2 for period, points in raw.items()},
        raw_points=raw,
    )


DEEP_SEASON = tuple(season(player) for player in DEEP_ROSTER)
THIN_SEASON = tuple(season(player) for player in THIN_ROSTER)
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
"""Everyone the trade could move, on the bench whatever slot he holds where he
is now."""

SEASON_ARRIVALS = tuple(season(player) for player in ARRIVALS)


HORIZON = Horizon(
    periods=PERIODS,
    current_period=THIS_WEEK,
    required=required_starts(DEEP_COVERAGE + THIN_COVERAGE, starting_slots=STARTING),
    arriving=tuple(
        covering(player, slot=BENCH)
        for player in DEEP_ROSTER + THIN_ROSTER + (ARRIVALS[-1],)
    ),
)


def deep_side(**moves: frozenset[int]) -> TradeTeam:
    return TradeTeam(DEEP, DEEP_ROSTER, DEEP_COVERAGE, DEEP_SEASON, **moves)


def thin_side(**moves: frozenset[int]) -> TradeTeam:
    return TradeTeam(THIN, THIN_ROSTER, THIN_COVERAGE, THIN_SEASON, **moves)


def evaluate(
    deep: TradeTeam | None = None,
    thin: TradeTeam | None = None,
    *,
    now: datetime = FRIDAY,
    trades_close: datetime = NOVEMBER,
    review: timedelta = timedelta(hours=24),
    facts: tuple[TradedPlayer, ...] = FACTS,
    position_limits: dict[Position, int] | None = None,
) -> TradeEvaluation:
    return evaluate_trade(
        [
            deep or deep_side(sends=frozenset({RB3_A})),
            thin or thin_side(sends=frozenset({WR3_B})),
        ],
        named=facts,
        arrivals=ARRIVALS,
        season_arrivals=SEASON_ARRIVALS,
        season_periods=SEASON_PERIODS,
        horizon=HORIZON,
        starting_slots=STARTING,
        capacity=CAPACITY,
        position_limits=position_limits or {},
        review=review,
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


def test_an_arrival_takes_the_seat_the_player_leaving_emptied() -> None:
    evaluated = evaluate(
        deep=deep_side(sends=frozenset({WR1_A})),
        thin=thin_side(sends=frozenset({WR1_B})),
    )
    deep = evaluated.teams[0]

    assert deep.lineup is not None
    assert deep.lineup.changes == ()
    assert deep.lineup.current_points == pytest.approx(20.0 + 15.0 + 17.0 + 13.0)


def test_an_arrival_takes_his_own_open_slot_before_an_open_flex() -> None:
    # The receiver and the runner leaving empty the WR slot and the flex, so the
    # bench has only the flex to fill.
    evaluated = evaluate(
        deep=deep_side(sends=frozenset({WR1_A, RB2_A})),
        thin=thin_side(sends=frozenset({WR1_B})),
    )
    deep = evaluated.teams[0]

    assert deep.lineup is not None
    assert deep.lineup.changes == (Move(RB3_A, from_slot=None, to_slot=FLEX),)


def test_a_side_holds_the_places_it_frees_and_spends_what_arrives() -> None:
    evaluated = evaluate()
    deep, thin = evaluated.teams

    assert (deep.open_spots, deep.open_spots_after) == (0, 0)
    assert (thin.open_spots, thin.open_spots_after) == (1, 1)


def test_a_package_the_roster_has_no_room_for_is_priced_beside_the_drop_it_lacks() -> (
    None
):
    # Two players for one, into a roster with no place free. The platform
    # refuses the offer as it stands, and what the package is worth before
    # the drop that makes it legal is chosen is what decides whether to name one.
    evaluated = evaluate(thin=thin_side(sends=frozenset({WR3_B, WR2_B})))
    deep, thin = evaluated.teams

    assert problems(evaluated) == [
        TradeProblem(TradeFault.OVER_ROSTER_LIMIT, DEEP, None)
    ]
    assert not evaluated.check.legal
    assert deep.open_spots_after == -1
    assert deep.gain == pytest.approx(20.0 + 15.0 + 14.0 + 13.0 - DEEP_BEST)
    assert thin.lineup is not None and deep.season is not None


def test_a_follow_on_acquisition_fills_the_place_the_package_opens() -> None:
    # Two runners for one receiver leaves the deep team a place and a hole in
    # the flex. Priced without the pickup that fills it, the package reads as a
    # point worse than standing still rather than a point better.
    opened = evaluate(deep=deep_side(sends=frozenset({RB2_A, RB3_A})))
    filled = evaluate(
        deep=deep_side(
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
        deep=deep_side(
            sends=frozenset({RB3_A}),
            drops=frozenset({WR2_A}),
        ),
        thin=thin_side(sends=frozenset({WR3_B, WR2_B})),
    )
    deep, thin = evaluated.teams

    assert evaluated.check.legal
    assert deep.open_spots_after == 0
    assert deep.lineup is not None
    assert deep.lineup.total_points == pytest.approx(20.0 + 15.0 + 14.0 + 13.0)
    assert deep.gain == pytest.approx(6.0)
    assert thin.open_spots_after == 2


def test_the_side_a_trade_leaves_over_a_limit_is_named_and_still_priced() -> None:
    # The deep team takes a third receiver where the league allows two. ESPN
    # refuses that side's offer or its acceptance, and what the package is
    # worth is still what decides whether to name a receiver to drop.
    evaluated = evaluate(position_limits={Position.WR: 2})
    deep, _ = evaluated.teams

    assert problems(evaluated) == [
        TradeProblem(TradeFault.OVER_POSITION_LIMIT, DEEP, None, Position.WR)
    ]
    assert deep.lineup is not None and deep.gain is not None


def test_only_a_drop_at_the_position_brings_a_side_back_within_its_limit() -> None:
    at_position = evaluate(
        deep=deep_side(sends=frozenset({RB3_A}), drops=frozenset({WR2_A})),
        position_limits={Position.WR: 2},
    )
    elsewhere = evaluate(
        deep=deep_side(sends=frozenset({RB3_A}), drops=frozenset({RB2_A})),
        position_limits={Position.WR: 2},
    )

    assert at_position.check.legal
    assert problems(elsewhere) == [
        TradeProblem(TradeFault.OVER_POSITION_LIMIT, DEEP, None, Position.WR)
    ]


def test_a_side_already_over_a_limit_is_refused_a_trade_at_another_position() -> None:
    # Receiver for receiver leaves the deep team's three runners where they
    # were, past a limit of two, and ESPN judges the whole roster a side
    # would be left with.
    evaluated = evaluate(
        deep=deep_side(sends=frozenset({WR2_A})),
        position_limits={Position.RB: 2},
    )

    assert problems(evaluated) == [
        TradeProblem(TradeFault.OVER_POSITION_LIMIT, DEEP, None, Position.RB)
    ]


def test_a_player_given_up_two_ways_at_once_is_given_up_neither() -> None:
    # Sent and dropped, which the platform has no transaction for. Answered as
    # legal it frees the place twice and prices a roster nobody can reach.
    evaluated = evaluate(
        deep=deep_side(
            sends=frozenset({RB3_A}),
            drops=frozenset({RB3_A}),
        )
    )

    assert problems(evaluated) == [TradeProblem(TradeFault.NAMED_TWICE, DEEP, RB3_A)]
    assert evaluated.teams[0].lineup is None
    assert evaluated.teams[0].season is None


def test_a_package_that_wins_this_week_can_empty_a_position_in_the_next() -> None:
    # Two runners for a better receiver: a point of improvement this week, and
    # the one runner left is on a bye the week after, which no lineup priced on
    # the period in play can say. The points and the empty seats are both
    # silent about it.
    evaluated = evaluate(
        deep=deep_side(sends=frozenset({RB2_A, RB3_A})),
        thin=thin_side(sends=frozenset({WR2_B})),
    )
    deep = evaluated.teams[0]

    assert evaluated.check.legal
    assert deep.gain == pytest.approx(1.0)
    assert deep.lineup is not None and deep.lineup.vacant == ()
    assert deep.coverage == (
        CoverageChange(Position.RB, THIS_WEEK, required=1, before=3, after=1),
        CoverageChange(Position.WR, THIS_WEEK, required=1, before=2, after=3),
        CoverageChange(Position.RB, NEXT_WEEK, required=1, before=2, after=0),
        CoverageChange(Position.WR, NEXT_WEEK, required=1, before=2, after=3),
    )


def test_a_trade_leaving_no_roster_answers_about_no_coverage() -> None:
    evaluated = evaluate(deep=deep_side(sends=frozenset({RB3_A, WR3_B})))

    assert not evaluated.check.legal
    assert all(outcome.coverage == () for outcome in evaluated.teams)


def test_a_player_the_other_side_holds_is_neither_sent_nor_acquired() -> None:
    evaluated = evaluate(
        deep=deep_side(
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
    assert evaluated.teams[0].gain == pytest.approx(4.0)


def test_a_player_whose_game_has_kicked_off_moves_once_the_period_is_over() -> None:
    # His Thursday game is over and ESPN reports his trade open.
    played = tuple(
        replace(fact, game=PlayerGame(kickoff=THURSDAY))
        if fact.player_id == RB3_A
        else fact
        for fact in FACTS
    )
    evaluated = evaluate(facts=played)
    deep = evaluated.teams[0]

    assert evaluated.check.legal
    assert evaluated.check.held_by_kickoff == (RB3_A,)
    assert evaluated.check.deadline.at is None
    assert deep.lineup == deep.current
    assert deep.gain == 0.0
    assert deep.season is not None and deep.season.raw > 0
    assert {change.scoring_period for change in deep.coverage} == {NEXT_WEEK}


def test_a_review_outlasting_a_kickoff_holds_the_trade_to_the_period_end() -> None:
    # Friday noon to the Sunday kickoffs is 49 hours. A two-day review clears
    # it; three days do not, and the trade lands after the week is played.
    cleared = evaluate(review=timedelta(days=2))
    held = evaluate(review=timedelta(days=3))

    assert cleared.check.held_by_kickoff == ()
    assert cleared.check.deadline.at == SUNDAY - timedelta(days=2)
    assert cleared.teams[0].gain == pytest.approx(4.0)
    assert held.check.held_by_kickoff == (RB3_A, WR3_B)
    assert held.teams[0].gain == 0.0


def test_a_trade_is_priced_over_every_week_left_each_one_solved_on_its_own() -> None:
    # The deep team's lead runner is on a bye next week, so the runner it sends
    # starts in the flex then and sits behind him the week after.
    season = evaluate().teams[0].season

    assert season is not None
    next_week, last_week = season.weeks
    assert next_week.scoring_period == NEXT_WEEK
    assert next_week.raw == pytest.approx(1.0)
    assert last_week.raw == pytest.approx(4.0 - 3.0 * VACANT_SLOT_SHARE)
    assert season.raw == pytest.approx(next_week.raw + last_week.raw)
    assert season.adjusted == pytest.approx(season.raw / 2)


def test_nothing_is_legal_once_the_league_has_stopped_accepting_trades() -> None:
    evaluated = evaluate(trades_close=THURSDAY)

    assert problems(evaluated) == [TradeProblem(TradeFault.PAST_DEADLINE, None, None)]
    assert evaluated.teams[0].gain == pytest.approx(4.0)


def test_a_player_held_outside_the_roster_a_side_brings_is_refused() -> None:
    # An injured reserve place is held beside the roster rather than inside it,
    # and what it becomes on the other team is not read here. Answered as an
    # ordinary trade it would price a player one roster keeps and the other
    # cannot hold.
    with pytest.raises(ValueError, match="injured reserve"):
        evaluate(deep=deep_side(sends=frozenset({RESERVED})))


def test_a_trade_naming_a_player_it_carries_no_facts_for_is_refused() -> None:
    with pytest.raises(ValueError, match="no facts"):
        evaluate(deep=deep_side(sends=frozenset({999})))


def test_a_third_runner_who_starts_nowhere_costs_nothing_to_give_up() -> None:
    # ESPN projects him for 11, which is what a roster reading its own players
    # would think it was giving up. The lineup does not miss him at all.
    surplus = calculate_roster_surplus(DEEP_ROSTER, starting_slots=STARTING, now=FRIDAY)
    costs = {player.player_id: player.cost for player in surplus.players}

    assert surplus.lineup.total_points == pytest.approx(DEEP_BEST)
    assert costs[RB3_A] == pytest.approx(0.0)
    assert costs[RB2_A] == pytest.approx(2.0)
    assert costs[QB_A] == pytest.approx(20.0)


def test_a_player_espn_projects_nothing_for_costs_the_lineup_nothing() -> None:
    # He scores zero, so the third runner already holds the seat he would take.
    roster = tuple(
        replace(player, projection=None) if player.player_id == RB1_A else player
        for player in DEEP_ROSTER
    )
    surplus = calculate_roster_surplus(roster, starting_slots=STARTING, now=FRIDAY)

    costs = {player.player_id: player.cost for player in surplus.players}

    assert surplus.lineup.total_points == 20.0 + 13.0 + 8.0 + 11.0
    assert costs[RB1_A] == pytest.approx(0.0)
