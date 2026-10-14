"""What the headline tool could lose on the way to the agent."""

import sys
from pathlib import Path
from typing import Any

import anyio
import httpx
from fantasy_data import PageClient
from fantasy_data_mcp import build_server
from mcp.types import CallToolResult

sys.path.append(str(Path(__file__).resolve().parents[2] / "fantasy-data" / "tests"))

import headline_fixtures as fixtures


def structured(body: str) -> Any:
    def connect() -> PageClient:
        return PageClient(
            httpx.AsyncClient(
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(200, text=body)
                )
            )
        )

    result = anyio.run(
        build_server(connect, connect).call_tool, "football_get_headlines", {}
    )
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def test_a_headline_reaches_the_agent_with_its_summary_and_tags() -> None:
    answer = structured(fixtures.feed(fixtures.MARIOTA, fixtures.SCHOTTENHEIMER))

    mariota, coach = answer["headlines"]
    assert mariota["headline"] == fixtures.MARIOTA["headline"]
    assert mariota["summary"] == fixtures.MARIOTA["description"]
    assert mariota["published_at"] == "2026-10-04T15:29:14+00:00"
    assert mariota["clubs"] == ["IND", "WSH"]
    assert mariota["players"][0] == {"player": "Marcus Mariota", "player_id": 2576980}
    assert coach["players"] == []
