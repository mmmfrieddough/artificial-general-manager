"""A claim list built on the wrong league facts reads like an ordinary list, so
these check which facts reach the planner: the lineup's needs the week's solve
finds, which players clear at the next run, whether a target waits on waivers
at all, a drop locked by a game already played, and a player in injured reserve
whose designation fails every claim the team files.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar

import anyio
import league_fixture
import pytest
from fantasy_tools_mcp import build_server
from league_fixture import (
    EARLY_TEAM,
    LATE_TEAM,
    TEAM_ID,
    connection,
    install,
    league_body,
    on_waivers,
    player,
)
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

TOOL = "fantasy_compile_claims"

LOCKED_QUARTERBACK = 101
STARTING_RUNNER, BENCH_RUNNER, BENCH_RECEIVER, RESERVE_RUNNER = 102, 104, 105, 106
RIVAL_RECEIVER = 204
RUNNER, FALLBACK_RUNNER, RECEIVER, LATE_RECEIVER = 302, 303, 304, 305
FREE_RUNNER = 401
UNKNOWN = 999999

TONIGHT = (datetime.now(UTC) + timedelta(hours=6)).replace(
    minute=0, second=0, microsecond=0
)
TOMORROW = TONIGHT + timedelta(days=1)
"""Both runs fall before the fixture's late games kick off, so no drop among
their players is locked yet."""

UPGRADES = {RUNNER: 400.0, FALLBACK_RUNNER: 190.0}
"""A runner on waivers worth starting over the roster's, and one who takes
the flex only once he is gone."""

CLEARING = {
    RUNNER: TONIGHT,
    FALLBACK_RUNNER: TONIGHT,
    RECEIVER: TONIGHT,
    LATE_RECEIVER: TOMORROW,
}

NEED = "RB Player 302"
PICKUP = "bench Player 304"
DROPS = [BENCH_RUNNER, BENCH_RECEIVER]


def listed(entry: dict[str, Any], clearing: dict[int, datetime]) -> dict[str, Any]:
    if entry["id"] in UPGRADES:
        entry = player(
            entry["id"],
            "RB",
            team_id=0,
            pro_team_id=LATE_TEAM,
            season_points=UPGRADES[entry["id"]],
        )
    if entry["id"] in clearing:
        return on_waivers(entry, clears_at=clearing[entry["id"]])
    return entry


def clear(
    monkeypatch: pytest.MonkeyPatch, changes: dict[int, datetime] | None = None
) -> None:
    clearing = CLEARING | (changes or {})
    monkeypatch.setattr(
        league_fixture,
        "EVERY_ENTRY",
        [listed(entry, clearing) for entry in league_fixture.EVERY_ENTRY],
    )


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)
    clear(monkeypatch)


def call(league: dict[str, Any] | None = None, **arguments: Any) -> Any:
    result = anyio.run(build_server(connection(league)).call_tool, TOOL, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def pairs(plan: dict[str, Any]) -> list[tuple[int, int | None]]:
    return [(row["add_id"], row["drop_id"]) for row in plan["claims"]]


def designate(monkeypatch: pytest.MonkeyPatch, player_id: int, token: str) -> None:
    for _, entry in league_fixture.ROSTERS[TEAM_ID]:
        if entry["id"] == player_id:
            monkeypatch.setitem(entry["player"], "injuryStatus", token)


@pytest.mark.usefixtures("configured")
def test_the_lineup_need_comes_from_the_solve_and_the_pickup_rolls_behind_it() -> None:
    plan = call(drop_order=DROPS, bench_pickups=[RECEIVER])

    # Without the first runner the flex goes to the runner on waivers, and
    # without either to the one the roster holds, which ends the need.
    assert plan["claims"][0] == {
        "chain": NEED,
        "add": "Player 302",
        "add_id": RUNNER,
        "drop": "Player 104",
        "drop_id": BENCH_RUNNER,
    }
    assert pairs(plan) == [
        (RUNNER, BENCH_RUNNER),
        (FALLBACK_RUNNER, BENCH_RUNNER),
        (RECEIVER, BENCH_RUNNER),
        (RECEIVER, BENCH_RECEIVER),
    ]
    assert (plan["cut"], plan["problems"]) == (0, [])


@pytest.mark.usefixtures("configured")
def test_a_claim_at_a_position_held_to_its_limit_gives_up_a_player_there() -> None:
    # Three runners outside injured reserve against a limit of three. Taking
    # the least valuable drop, the runner's claim gives up the receiver, and
    # ESPN refuses it when it is filed.
    plan = call(
        league_body(position_limits={"2": 3}),
        drop_order=[BENCH_RECEIVER, BENCH_RUNNER],
        bench_pickups=[RECEIVER],
    )

    assert pairs(plan) == [
        (RUNNER, BENCH_RUNNER),
        (FALLBACK_RUNNER, BENCH_RUNNER),
        (RECEIVER, BENCH_RECEIVER),
    ]
    assert plan["problems"] == []


@pytest.mark.usefixtures("configured")
def test_a_claim_with_no_drop_at_a_full_position_is_left_out_and_named() -> None:
    plan = call(
        league_body(position_limits={"2": 3}),
        drop_order=[BENCH_RECEIVER],
        bench_pickups=[RECEIVER],
    )

    assert pairs(plan) == [(RECEIVER, BENCH_RECEIVER), (RECEIVER, None)]
    assert plan["problems"] == [
        f"Player {player} is left out: a claim on him would leave RB past the"
        " league's limit of 3"
        for player in (RUNNER, FALLBACK_RUNNER)
    ]


@pytest.mark.usefixtures("configured")
def test_an_order_naming_only_a_claim_the_limit_leaves_out_files_nothing() -> None:
    # The order leaves the pickup out on purpose, and the planner reads an
    # empty order as every need and pickup in turn.
    plan = call(
        league_body(position_limits={"2": 3}),
        drop_order=[BENCH_RECEIVER],
        bench_pickups=[RECEIVER],
        order=[{"unit": NEED}],
    )

    assert plan["claims"] == []
    assert [problem.split(" is left out")[0] for problem in plan["problems"]] == [
        "Player 302",
        "Player 303",
    ]


@pytest.mark.usefixtures("configured")
def test_a_roster_over_a_limit_files_only_claims_that_drop_there() -> None:
    # One runner over. A runner claimed keeps it over whatever he drops, and
    # the receiver dropping a runner brings it back within.
    plan = call(
        league_body(position_limits={"2": 2}),
        drop_order=DROPS,
        bench_pickups=[RECEIVER],
    )

    assert pairs(plan) == [(RECEIVER, BENCH_RUNNER)]
    assert plan["problems"][0] == (
        "your roster holds 3 at RB, past the league's limit of 2, so ESPN refuses"
        " every claim that does not bring it back within"
    )


@pytest.mark.usefixtures("configured")
def test_the_order_moves_a_pickup_first_and_the_need_takes_the_next_drop() -> None:
    plan = call(
        drop_order=DROPS,
        bench_pickups=[RECEIVER],
        order=[{"unit": PICKUP}, {"unit": NEED}],
    )

    assert pairs(plan) == [
        (RECEIVER, BENCH_RUNNER),
        (RUNNER, BENCH_RECEIVER),
        (FALLBACK_RUNNER, BENCH_RECEIVER),
    ]


@pytest.mark.usefixtures("configured")
def test_past_the_cap_the_pickups_lower_drop_goes_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import fantasy_tools_mcp

    monkeypatch.setattr(fantasy_tools_mcp, "CLAIM_CAP", 3)

    plan = call(drop_order=DROPS, bench_pickups=[RECEIVER])

    assert pairs(plan) == [
        (RUNNER, BENCH_RUNNER),
        (FALLBACK_RUNNER, BENCH_RUNNER),
        (RECEIVER, BENCH_RECEIVER),
    ]
    assert (plan["cut"], plan["problems"]) == (1, [])


def test_a_target_clearing_at_a_later_run_is_passed_over(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install(tmp_path, monkeypatch)
    clear(monkeypatch, {RUNNER: TOMORROW})

    plan = call(drop_order=DROPS)

    assert [row["chain"] for row in plan["claims"]] == ["RB Player 303"]
    assert pairs(plan) == [(FALLBACK_RUNNER, BENCH_RUNNER)]


@pytest.mark.usefixtures("configured")
def test_a_free_agent_target_is_named_to_add_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        league_fixture,
        "EVERY_ENTRY",
        [
            *league_fixture.EVERY_ENTRY,
            player(
                FREE_RUNNER, "RB", team_id=0, pro_team_id=LATE_TEAM, season_points=450.0
            ),
        ],
    )

    plan = call(drop_order=DROPS)

    assert plan["problems"] == [
        f"Player {FREE_RUNNER} is a free agent: add him before filing claims"
    ]
    assert pairs(plan) == [(RUNNER, BENCH_RUNNER)]


def test_a_drop_whose_game_has_started_before_the_run_is_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # His game kicked off an hour ago, and the claims run in an hour, long
    # before the week turns over.
    soon = datetime.now(UTC) + timedelta(hours=1)
    install(tmp_path, monkeypatch)
    clear(monkeypatch, {RUNNER: soon, FALLBACK_RUNNER: soon})

    plan = call(drop_order=[LOCKED_QUARTERBACK, *DROPS])

    assert pairs(plan) == [
        (RUNNER, BENCH_RUNNER),
        (FALLBACK_RUNNER, BENCH_RUNNER),
    ]


@pytest.mark.usefixtures("configured")
def test_a_pickup_whose_game_has_started_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Claimed now, he would clear a week later, against another roster.
    started = on_waivers(
        player(
            FREE_RUNNER, "RB", team_id=0, pro_team_id=EARLY_TEAM, season_points=50.0
        ),
        clears_at=TONIGHT,
    )
    monkeypatch.setattr(
        league_fixture, "EVERY_ENTRY", [*league_fixture.EVERY_ENTRY, started]
    )

    with pytest.raises(ToolError, match="not claimable at the next run"):
        call(drop_order=DROPS, bench_pickups=[FREE_RUNNER])


@pytest.mark.usefixtures("configured")
def test_a_list_still_past_the_cap_is_a_problem(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import fantasy_tools_mcp

    monkeypatch.setattr(fantasy_tools_mcp, "CLAIM_CAP", 1)

    plan = call(drop_order=DROPS, bench_pickups=[RECEIVER])

    # Each first choice and each pickup's highest drop stays whatever the cap.
    assert pairs(plan) == [(RUNNER, BENCH_RUNNER), (RECEIVER, BENCH_RECEIVER)]
    (problem,) = plan["problems"]
    assert "past the 1" in problem


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize("token", ["ACTIVE", "SUSPENSION"])
def test_an_ineligible_player_in_injured_reserve_is_a_problem(
    monkeypatch: pytest.MonkeyPatch, token: str
) -> None:
    designate(monkeypatch, RESERVE_RUNNER, token)

    plan = call(drop_order=DROPS)

    (problem,) = plan["problems"]
    assert f"Player {RESERVE_RUNNER}" in problem


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize("token", ["INJURY_RESERVE", "OUT", "QUESTIONABLE", "DOUBTFUL"])
def test_a_player_who_may_stay_in_injured_reserve_blocks_nothing(
    monkeypatch: pytest.MonkeyPatch, token: str
) -> None:
    designate(monkeypatch, RESERVE_RUNNER, token)

    assert call(drop_order=DROPS)["problems"] == []


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize(
    ("arguments", "league", "refusal"),
    [
        pytest.param(
            {"drop_order": DROPS},
            league_body(acquisition={"isUsingAcquisitionBudget": True}),
            "settles a claim on budget",
            id="budget league",
        ),
        pytest.param(
            {"drop_order": [UNKNOWN]}, None, "ESPN knows no player", id="unknown drop"
        ),
        pytest.param(
            {"drop_order": DROPS, "bench_pickups": [UNKNOWN]},
            None,
            "ESPN knows no player",
            id="unknown pickup",
        ),
        pytest.param(
            {"drop_order": [RIVAL_RECEIVER]},
            None,
            "drops not on your roster",
            id="drop not on the roster",
        ),
        pytest.param(
            {"drop_order": DROPS, "bench_pickups": [RIVAL_RECEIVER]},
            None,
            "not claimable at the next run",
            id="pickup another team holds",
        ),
        pytest.param(
            {"drop_order": DROPS, "bench_pickups": [STARTING_RUNNER]},
            None,
            "not claimable at the next run",
            id="pickup already yours",
        ),
        pytest.param(
            {"drop_order": DROPS, "bench_pickups": [LATE_RECEIVER]},
            None,
            "not claimable at the next run",
            id="pickup clearing at a later run",
        ),
        pytest.param(
            {"drop_order": [BENCH_RUNNER, BENCH_RUNNER]},
            None,
            "names a player twice",
            id="drop named twice",
        ),
        pytest.param(
            {"drop_order": DROPS, "order": [{"unit": "QB nobody"}]},
            None,
            "no need or pickup",
            id="order naming nothing",
        ),
        pytest.param(
            {"drop_order": DROPS, "order": [{"unit": NEED, "take": 3}]},
            None,
            "more targets than it has",
            id="order past a need's targets",
        ),
    ],
)
def test_a_list_no_run_could_settle_is_refused(
    arguments: dict[str, Any], league: dict[str, Any] | None, refusal: str
) -> None:
    with pytest.raises(ToolError, match=refusal):
        call(league, **arguments)


def test_the_week_turns_over_at_the_tuesday_run_after_its_last_game() -> None:
    from fantasy_state import EASTERN, turnover

    monday_night = datetime(2026, 10, 26, 20, 15, tzinfo=EASTERN)

    class Game:
        kickoff = monday_night

    class Week:
        game = Game()

    class Schedule:
        teams: ClassVar = {1: None}

        def team_week(self, team: int, period: int) -> Week:
            return Week()

    assert turnover(Schedule(), 7) == datetime(2026, 10, 27, 3, tzinfo=EASTERN)  # type: ignore[arg-type]
