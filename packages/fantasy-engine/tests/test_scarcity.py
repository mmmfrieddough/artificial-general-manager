"""Shortages an owner would act on, and comfort they would leave alone."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from fantasy_engine import (
    NEAR_MISS,
    SURPLUS_FLOOR,
    AvailablePlayer,
    CoveragePlayer,
    PlayerGame,
    Position,
    PositionCoverage,
    rank_available_players,
    required_starts,
    select_survey_rows,
    team_coverage,
)

QB_SLOT, RB_SLOT, WR_SLOT, FLEX, BENCH = 0, 2, 4, 23, 20
STARTING = {QB_SLOT: 1, RB_SLOT: 2, WR_SLOT: 2, FLEX: 1}

PERIOD = 4
BYE = 5
NOW = datetime(2026, 10, 4, 17, tzinfo=UTC)
PLAYED = PlayerGame(kickoff=NOW - timedelta(hours=1))
AHEAD = PlayerGame(kickoff=NOW + timedelta(days=2))

POOL = (
    AvailablePlayer(player_id=301, position=Position.QB, projection=18.0),
    AvailablePlayer(player_id=302, position=Position.QB, projection=17.5),
    AvailablePlayer(player_id=303, position=Position.RB, projection=12.0),
    AvailablePlayer(player_id=304, position=Position.RB, projection=4.0),
    AvailablePlayer(player_id=305, position=Position.WR, projection=9.0),
)


def rostered(
    player_id: int,
    position: Position,
    *,
    slots: frozenset[int],
    slot: int = BENCH,
    games: dict[int, PlayerGame | None] | None = None,
    ruled_out: frozenset[int] = frozenset(),
) -> CoveragePlayer:
    return CoveragePlayer(
        player_id=player_id,
        position=position,
        eligible_slots=slots,
        slot=slot,
        games={PERIOD: AHEAD, BYE: AHEAD} if games is None else games,
        ruled_out=ruled_out,
    )


QB_SLOTS = frozenset({QB_SLOT, BENCH})
RB_SLOTS = frozenset({RB_SLOT, FLEX, BENCH})
WR_SLOTS = frozenset({WR_SLOT, FLEX, BENCH})

ROSTER = (
    rostered(101, Position.QB, slots=QB_SLOTS, slot=QB_SLOT),
    rostered(102, Position.RB, slots=RB_SLOTS, slot=RB_SLOT),
    rostered(103, Position.RB, slots=RB_SLOTS, slot=RB_SLOT),
    rostered(104, Position.WR, slots=WR_SLOTS, slot=WR_SLOT),
    rostered(105, Position.WR, slots=WR_SLOTS, slot=WR_SLOT),
    rostered(106, Position.WR, slots=WR_SLOTS, slot=FLEX),
)

REQUIRED = required_starts(ROSTER, starting_slots=STARTING)


def cell(
    grid: tuple[PositionCoverage, ...], position: Position, period: int = PERIOD
) -> PositionCoverage:
    return next(
        row for row in grid if row.position is position and row.scoring_period == period
    )


def coverage_of(
    players: tuple[CoveragePlayer, ...],
    *,
    periods: tuple[int, ...] = (PERIOD,),
    now: datetime = NOW,
) -> tuple[PositionCoverage, ...]:
    return team_coverage(
        players,
        team_id=1,
        starting_slots=STARTING,
        required=REQUIRED,
        periods=periods,
        current_period=PERIOD,
        now=now,
    )


def test_replacement_is_the_best_player_the_wire_still_holds() -> None:
    ranking = rank_available_players(POOL)

    markets = {market.position: market for market in ranking.markets}
    assert markets[Position.QB].replacement_baseline == 18.0
    assert markets[Position.RB].replacement_baseline == 12.0
    assert markets[Position.QB].outlier_gap == 0.5
    assert markets[Position.RB].outlier_gap == 8.0


def test_a_position_the_pool_carries_one_player_at_has_no_gap() -> None:
    ranking = rank_available_players(POOL)

    market = next(m for m in ranking.markets if m.position is Position.WR)
    assert market.outlier_gap is None
    assert market.pool_size == 1


def test_each_position_is_priced_against_its_own_pool() -> None:
    ranking = rank_available_players(POOL)

    values = {
        entry.player_id: entry.value_over_replacement for entry in ranking.entries
    }
    # The second quarterback is half a point off his own replacement; the
    # second runner is eight off his, though he outscores nobody by more.
    assert values[302] == -0.5
    assert values[304] == -8.0
    assert [entry.player_id for entry in ranking.entries[:3]] == [301, 303, 305]


def test_a_shared_seat_is_required_at_no_single_position() -> None:
    assert REQUIRED[Position.RB] == 2
    assert REQUIRED[Position.WR] == 2
    assert REQUIRED[Position.QB] == 1
    # The flex admits runners and receivers alike, so demanding it of either
    # would demand the same spare player twice.
    assert sum(REQUIRED.values()) == 5


def test_coverage_counts_the_startable_against_the_required() -> None:
    grid = coverage_of(ROSTER)

    assert cell(grid, Position.RB).coverage == 0
    assert cell(grid, Position.WR).coverage == 1
    assert cell(grid, Position.QB).players == (101,)


def test_a_bye_leaves_the_week_it_falls_in_short() -> None:
    roster = tuple(
        rostered(
            player.player_id,
            player.position,
            slots=player.eligible_slots,
            slot=player.slot,
            games={PERIOD: AHEAD, BYE: None}
            if player.position is Position.RB
            else None,
        )
        for player in ROSTER
    )

    grid = coverage_of(roster, periods=(PERIOD, BYE))

    assert cell(grid, Position.RB, PERIOD).coverage == 0
    assert cell(grid, Position.RB, BYE).coverage == -2


def test_a_designation_holds_a_player_out_of_the_periods_it_names() -> None:
    roster = (
        *ROSTER[:2],
        replace(ROSTER[2], ruled_out=frozenset({PERIOD})),
        *ROSTER[3:],
    )

    grid = coverage_of(roster, periods=(PERIOD, BYE))

    assert cell(grid, Position.RB, PERIOD).coverage == -1
    assert cell(grid, Position.RB, BYE).coverage == 0


def test_a_locked_bench_player_can_no_longer_fill_a_seat() -> None:
    roster = (
        *ROSTER,
        rostered(107, Position.RB, slots=RB_SLOTS, games={PERIOD: PLAYED}),
    )

    grid = coverage_of(roster)

    # He is on the bench and his game has begun, so nothing can start him.
    assert cell(grid, Position.RB).players == (102, 103)


def test_a_locked_starter_still_fills_the_seat_he_holds() -> None:
    roster = (
        rostered(
            player.player_id,
            player.position,
            slots=player.eligible_slots,
            slot=player.slot,
            games={PERIOD: PLAYED} if player.player_id == 102 else None,
        )
        for player in ROSTER
    )

    grid = coverage_of(tuple(roster))

    assert cell(grid, Position.RB).players == (102, 103)


def test_a_position_the_team_holds_nobody_at_is_reported_rather_than_absent() -> None:
    grid = coverage_of(tuple(p for p in ROSTER if p.position is not Position.QB))

    assert cell(grid, Position.QB).coverage == -1


def test_a_week_the_schedule_has_not_published_is_not_a_week_off() -> None:
    roster = tuple(
        rostered(
            player.player_id,
            player.position,
            slots=player.eligible_slots,
            slot=player.slot,
            games={PERIOD: AHEAD},
        )
        for player in ROSTER
    )

    grid = coverage_of(roster, periods=(PERIOD, BYE))

    assert cell(grid, Position.RB, BYE).startable == 2


def row(team_id: int, coverage: int, period: int = PERIOD) -> PositionCoverage:
    return PositionCoverage(
        team_id=team_id,
        position=Position.RB,
        scoring_period=period,
        startable=2 + coverage,
        required=2,
        players=(),
    )


def test_the_survey_keeps_both_tails_and_drops_the_middle() -> None:
    grid = (row(1, -1), row(2, NEAR_MISS), row(3, NEAR_MISS + 1), row(4, SURPLUS_FLOOR))

    selection = select_survey_rows(grid)

    assert [line.team_id for line in selection.rows] == [1, 2, 4]
    assert selection.omitted == 1
    assert selection.grid_size == 4
    assert selection.truncated == 0


def test_the_cap_drops_a_surplus_before_it_drops_any_shortage() -> None:
    # Surplus runs away above where a deficit cannot, so ranking both tails on
    # one distance would spend the answer on comfortable teams and drop the
    # lineups that cannot be filled.
    grid = (row(1, -1), row(2, SURPLUS_FLOOR + 9), row(3, NEAR_MISS))

    selection = select_survey_rows(grid, cap=2)

    assert [line.team_id for line in selection.rows] == [1, 3]
    assert selection.truncated == 1
