"""What the depth and transaction tools could lose on the way to the agent."""

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from fantasy_data import PageClient
from fantasy_data_mcp import build_server
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

sys.path.append(str(Path(__file__).resolve().parents[2] / "fantasy-data" / "tests"))

import site_fixtures as fixtures


def call(
    answer: Callable[[httpx.Request], httpx.Response],
    tool: str,
    arguments: dict[str, Any],
) -> CallToolResult:
    def connect() -> PageClient:
        return PageClient(httpx.AsyncClient(transport=httpx.MockTransport(answer)))

    result = anyio.run(build_server(connect).call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    return result


def test_a_club_s_depth_reaches_the_agent_starter_first() -> None:
    body = fixtures.depth_chart(fixtures.EAGLES_OFFENSE)

    result = call(
        lambda _: httpx.Response(200, text=body),
        "football_get_depth_chart",
        {"clubs": ["phi"]},
    )

    assert not result.is_error, result.content
    answer = result.structured_content
    assert answer is not None
    (chart,) = answer["charts"]
    assert chart["club"] == "PHI"
    rb = next(slot for slot in chart["slots"] if slot["slot"] == "RB")
    assert [player["player"] for player in rb["players"]] == [
        "Saquon Barkley",
        "Will Shipley",
        "Dameon Pierce",
    ]
    assert rb["players"][0]["player_id"] == 3929630


def test_a_club_espn_does_not_know_is_named_rather_than_costing_the_others() -> None:
    chart = fixtures.depth_chart(fixtures.EAGLES_OFFENSE)

    def answer(request: httpx.Request) -> httpx.Response:
        if "/teams/phi/" in request.url.path:
            return httpx.Response(200, text=chart)
        return httpx.Response(500, text='{"code":500}')

    result = call(answer, "football_get_depth_chart", {"clubs": ["PHI", "XYZ"]})

    found = result.structured_content
    assert found is not None
    assert [one["club"] for one in found["charts"]] == ["PHI"]
    assert found["unreadable"] == ["XYZ"]


def test_a_club_that_is_not_letters_never_reaches_the_address() -> None:
    requested: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requested.append(request)
        return httpx.Response(200, text=fixtures.depth_chart())

    with pytest.raises(ToolError, match="pattern"):
        call(answer, "football_get_depth_chart", {"clubs": ["../teams"]})

    assert requested == []


def test_transactions_reach_the_agent_for_the_clubs_asked_for_only() -> None:
    body = fixtures.transactions(fixtures.BROWNS, fixtures.CHIEFS)

    result = call(
        lambda _: httpx.Response(200, text=body),
        "football_get_nfl_transactions",
        {"clubs": ["kc"]},
    )

    assert not result.is_error, result.content
    answer = result.structured_content
    assert answer is not None
    assert answer["transactions"] == [
        {
            "day": "2026-10-13",
            "club": "KC",
            "moves": [
                "Signed WR Justin Watson to the practice squad.",
                "Placed WR Tyquan Thornton on injured reserve.",
                "Signed LB Cam Jones to the active roster.",
            ],
        }
    ]
