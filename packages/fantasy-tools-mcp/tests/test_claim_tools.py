"""A claim plan built on the wrong league facts reads like an ordinary plan.

What the engine's suite cannot see is which facts reached it: the lineup's
needs the week's solve finds, the run each target clears at, whether a target
waits on waivers at all, a drop locked by a game already played, the claims
already filed in the order ESPN holds them, and a player in injured reserve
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
    LATE_TEAM,
    OTHER_TEAM_ID,
    TEAM_ID,
    claim,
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
    RECEIVER: TOMORROW,
    LATE_RECEIVER: TOMORROW,
}

NEED = "RB Player 302"
FIRST_PICKUP, SECOND_PICKUP = "bench Player 304", "bench Player 305"
DROPS = [BENCH_RUNNER, BENCH_RECEIVER]


def listed(entry: dict[str, Any]) -> dict[str, Any]:
    if entry["id"] in UPGRADES:
        entry = player(
            entry["id"],
            "RB",
            team_id=0,
            pro_team_id=LATE_TEAM,
            season_points=UPGRADES[entry["id"]],
        )
    if entry["id"] in CLEARING:
        return on_waivers(entry, clears_at=CLEARING[entry["id"]])
    return entry


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The owner claiming first, so a win visibly costs him his place."""
    install(tmp_path, monkeypatch)
    monkeypatch.setattr(
        league_fixture,
        "EVERY_ENTRY",
        [listed(entry) for entry in league_fixture.EVERY_ENTRY],
    )
    monkeypatch.setattr(league_fixture, "WAIVER_RANKS", {TEAM_ID: 1, OTHER_TEAM_ID: 2})


def offer(monkeypatch: pytest.MonkeyPatch, *entries: dict[str, Any]) -> None:
    monkeypatch.setattr(
        league_fixture, "EVERY_ENTRY", [*league_fixture.EVERY_ENTRY, *entries]
    )


def call(league: dict[str, Any] | None = None, **arguments: Any) -> Any:
    result = anyio.run(build_server(connection(league)).call_tool, TOOL, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def pairs(rows: list[dict[str, Any]]) -> list[tuple[int, int | None]]:
    return [
        (row["add"]["player_id"], (row["drop"] or {}).get("player_id")) for row in rows
    ]


def named(player_id: int, position: str) -> dict[str, Any]:
    return {
        "player_id": player_id,
        "name": f"Player {player_id}",
        "position": position,
        "pro_team": "DET",
    }


def designate(monkeypatch: pytest.MonkeyPatch, player_id: int, token: str) -> None:
    for _, entry in league_fixture.ROSTERS[TEAM_ID]:
        if entry["id"] == player_id:
            monkeypatch.setitem(entry["player"], "injuryStatus", token)


@pytest.mark.usefixtures("configured")
def test_the_lineup_need_comes_from_the_solve_and_pickups_roll_behind_it() -> None:
    plan = call(drop_order=DROPS, bench_pickups=[RECEIVER, LATE_RECEIVER])

    (need,) = plan["needs"]
    assert need["name"] == NEED
    # Without the first runner the flex goes to the runner on waivers, and
    # without either to the one the roster holds, which ends the need.
    assert [target["player_id"] for target in need["targets"]] == [
        RUNNER,
        FALLBACK_RUNNER,
    ]
    assert plan["pickups"] == [FIRST_PICKUP, SECOND_PICKUP]
    assert pairs(plan["lines"]) == [
        (RUNNER, BENCH_RUNNER),
        (FALLBACK_RUNNER, BENCH_RUNNER),
        (RECEIVER, BENCH_RUNNER),
        (RECEIVER, BENCH_RECEIVER),
        (LATE_RECEIVER, BENCH_RUNNER),
        (LATE_RECEIVER, BENCH_RECEIVER),
    ]
    assert [datetime.fromisoformat(line["processes_at"]) for line in plan["lines"]] == [
        TONIGHT,
        TONIGHT,
        TOMORROW,
        TOMORROW,
        TOMORROW,
        TOMORROW,
    ]
    nobody, first_choices = plan["scenarios"][:2]
    assert nobody["outcomes"] == [
        "won",
        "drop gone",
        "drop gone",
        "won",
        "drop gone",
        "drop gone",
    ]
    assert nobody["added"] == ["Player 302", "Player 304"]
    # Every pickup is its own first choice, so with each taken only the
    # fallback runner comes in.
    assert first_choices["added"] == ["Player 303"]
    assert (plan["waiver_rank"], plan["teams"], plan["open_spots"]) == (1, 2, 0)
    assert (plan["cut"], plan["outright"], plan["problems"]) == ([], [], [])


@pytest.mark.usefixtures("configured")
def test_the_order_moves_a_pickup_first_and_the_need_takes_the_next_drop() -> None:
    plan = call(
        drop_order=DROPS,
        bench_pickups=[RECEIVER, LATE_RECEIVER],
        order=[{"unit": FIRST_PICKUP}, {"unit": NEED}],
    )

    # Nothing ahead of the pickup can have spent a drop, and the second pickup
    # is left out.
    assert pairs(plan["lines"]) == [
        (RECEIVER, BENCH_RUNNER),
        (RUNNER, BENCH_RECEIVER),
        (FALLBACK_RUNNER, BENCH_RECEIVER),
    ]


@pytest.mark.usefixtures("configured")
def test_past_the_cap_lower_drops_go_before_the_deepest_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import fantasy_tools_mcp

    monkeypatch.setattr(fantasy_tools_mcp, "CLAIM_CAP", 3)

    plan = call(drop_order=DROPS, bench_pickups=[RECEIVER, LATE_RECEIVER])

    assert [
        (
            row["chain"],
            row["add"]["player_id"],
            [drop["player_id"] for drop in row["drops"]],
        )
        for row in plan["cut"]
    ] == [
        ("bench Player 305", LATE_RECEIVER, [BENCH_RUNNER]),
        ("bench Player 304", RECEIVER, [BENCH_RUNNER]),
        (NEED, FALLBACK_RUNNER, [BENCH_RUNNER]),
    ]
    assert pairs(plan["lines"]) == [
        (RUNNER, BENCH_RUNNER),
        (RECEIVER, BENCH_RECEIVER),
        (LATE_RECEIVER, BENCH_RECEIVER),
    ]
    assert plan["problems"] == []


@pytest.mark.usefixtures("configured")
def test_a_free_agent_target_is_added_outright_on_the_first_drop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    offer(
        monkeypatch,
        player(
            FREE_RUNNER, "RB", team_id=0, pro_team_id=LATE_TEAM, season_points=450.0
        ),
    )

    plan = call(drop_order=DROPS)

    assert plan["outright"] == [
        {"add": named(FREE_RUNNER, "RB"), "drop": named(BENCH_RUNNER, "RB")}
    ]
    assert pairs(plan["lines"]) == [(RUNNER, BENCH_RECEIVER)]


@pytest.mark.usefixtures("configured")
def test_a_drop_whose_game_has_started_before_the_run_is_skipped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # His game kicked off an hour ago, and the claims run in an hour, long
    # before the week turns over.
    soon = datetime.now(UTC) + timedelta(hours=1)
    monkeypatch.setattr(
        league_fixture,
        "EVERY_ENTRY",
        [
            on_waivers(entry, clears_at=soon) if entry["id"] in UPGRADES else entry
            for entry in league_fixture.EVERY_ENTRY
        ],
    )

    plan = call(drop_order=[LOCKED_QUARTERBACK, *DROPS])

    assert plan["locked_drops"] == [
        named(LOCKED_QUARTERBACK, "QB") | {"pro_team": "KC"}
    ]
    assert pairs(plan["lines"]) == [
        (RUNNER, BENCH_RUNNER),
        (FALLBACK_RUNNER, BENCH_RUNNER),
    ]


def filed(*places: int) -> list[dict[str, Any]]:
    """The compiled list's claims from the first, already filed, one for each
    place given among the owner's claims."""
    filing = [
        ("first", RUNNER, BENCH_RUNNER),
        ("second", FALLBACK_RUNNER, BENCH_RUNNER),
    ]
    return [
        claim(
            transaction_id,
            team_id=TEAM_ID,
            bid=0,
            add=add,
            drop=drop,
            status="PENDING",
            order=place,
        )
        for (transaction_id, add, drop), place in zip(filing, places, strict=False)
    ]


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize(
    ("pending", "state", "to_file", "to_cancel", "order"),
    [
        ([], "none", [1, 2], [], []),
        (filed(1, 2), "same", [], [], ["first", "second"]),
        # ESPN's claim order is carried beside each claim rather than by where
        # it sits in the body, which here still reads first then second.
        (filed(2, 1), "reordered", [], [], ["first", "second"]),
        (
            [
                *filed(1),
                claim(
                    "stale",
                    team_id=TEAM_ID,
                    bid=0,
                    add=LATE_RECEIVER,
                    drop=BENCH_RECEIVER,
                    status="PENDING",
                    order=2,
                ),
            ],
            "different",
            [2],
            [
                {
                    "transaction_id": "stale",
                    "add": named(LATE_RECEIVER, "WR"),
                    "drop": named(BENCH_RECEIVER, "WR"),
                }
            ],
            [],
        ),
    ],
    ids=["none", "same", "reordered", "different"],
)
def test_pending_claims_are_compared_with_the_list_claim_by_claim(
    monkeypatch: pytest.MonkeyPatch,
    pending: list[dict[str, Any]],
    state: str,
    to_file: list[int],
    to_cancel: list[dict[str, Any]],
    order: list[str],
) -> None:
    monkeypatch.setattr(league_fixture, "PENDING", pending)

    plan = call(drop_order=DROPS)

    assert plan["pending"] == state
    assert plan["to_file"] == to_file
    assert plan["to_cancel"] == to_cancel
    assert plan["order"] == order


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize("token", ["ACTIVE", "SUSPENSION"])
def test_an_ineligible_player_in_injured_reserve_fails_every_claim(
    monkeypatch: pytest.MonkeyPatch, token: str
) -> None:
    # Nothing in the list is wrong, so the list alone cannot say why every
    # claim in it would fail at the run.
    designate(monkeypatch, RESERVE_RUNNER, token)

    plan = call(drop_order=DROPS)

    (problem,) = plan["problems"]
    assert f"Player {RESERVE_RUNNER}" in problem
    assert {
        outcome for scenario in plan["scenarios"] for outcome in scenario["outcomes"]
    } == {"roster invalid"}
    assert [line["wins_in"] for line in plan["lines"]] == [[], []]


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize("token", ["INJURY_RESERVE", "OUT", "QUESTIONABLE", "DOUBTFUL"])
def test_a_player_who_may_stay_in_injured_reserve_blocks_nothing(
    monkeypatch: pytest.MonkeyPatch, token: str
) -> None:
    designate(monkeypatch, RESERVE_RUNNER, token)

    plan = call(drop_order=DROPS)

    assert plan["problems"] == []
    assert plan["lines"][0]["wins_in"] == ["nobody else claims"]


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
            "already on a roster",
            id="pickup another team holds",
        ),
        pytest.param(
            {"drop_order": DROPS, "bench_pickups": [STARTING_RUNNER]},
            None,
            "already on a roster",
            id="pickup already yours",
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
        pytest.param(
            {
                "drop_order": DROPS,
                "scenarios": [{"name": "late", "taken": [LATE_RECEIVER]}],
            },
            None,
            "takes players no chain claims",
            id="scenario taking an unclaimed player",
        ),
        pytest.param(
            {"drop_order": DROPS, "contested": [LATE_RECEIVER]},
            None,
            "contested names players no chain claims",
            id="contested unclaimed player",
        ),
    ],
)
def test_a_list_no_run_could_settle_is_refused(
    arguments: dict[str, Any], league: dict[str, Any] | None, refusal: str
) -> None:
    with pytest.raises(ToolError, match=refusal):
        call(league, **arguments)


def test_the_week_turns_over_at_the_tuesday_run_after_its_last_game() -> None:
    from fantasy_tools_mcp import EASTERN, _turnover

    monday_night = datetime(2026, 10, 26, 20, 15, tzinfo=EASTERN)

    class Game:
        kickoff = monday_night

    class Week:
        game = Game()

    class Schedule:
        teams: ClassVar = {1: None}

        def team_week(self, team: int, period: int) -> Week:
            return Week()

    assert _turnover(Schedule(), 7) == datetime(2026, 10, 27, 3, tzinfo=EASTERN)  # type: ignore[arg-type]
