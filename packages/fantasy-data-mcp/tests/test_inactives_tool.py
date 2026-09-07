"""What the inactive tool could lose or soften on the way to the agent."""

import json
import sys
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from fantasy_data import PageClient
from fantasy_data_mcp import build_server
from fantasy_state import PROFILE_PATH_VARIABLE, STATE_PATH_VARIABLE
from mcp.types import CallToolResult

sys.path.append(str(Path(__file__).resolve().parents[2] / "fantasy-data" / "tests"))

import inactive_fixtures as fixtures

SEASON = 2025
WEEK = 18

INDEX = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
 <url><loc>https://www.nfl.com/news/week-18-inactives-for-sunday</loc>
  <lastmod>2026-01-04T16:35:00Z</lastmod></url>
</urlset>
"""

EMPTY_INDEX = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
 <url><loc>https://www.nfl.com/news/a-club-signs-a-quarterback</loc>
  <lastmod>2026-01-04T16:35:00Z</lastmod></url>
</urlset>
"""


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    profile = tmp_path / "espn-profile.json"
    profile.write_text(
        json.dumps({"season": SEASON, "league_id": 9998887, "team_id": 4})
    )
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(profile))
    monkeypatch.setenv(STATE_PATH_VARIABLE, str(tmp_path / "state.sqlite3"))


def structured(index: str, article: str, arguments: dict[str, Any]) -> Any:
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("sitemap-fast-changing.xml"):
            return httpx.Response(200, text=index)
        return httpx.Response(200, text=article)

    def connect() -> PageClient:
        return PageClient(httpx.AsyncClient(transport=httpx.MockTransport(answer)))

    result = anyio.run(
        build_server(connect).call_tool, "football_get_game_day_inactives", arguments
    )
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.mark.usefixtures("configured")
def test_nothing_published_reaches_the_agent_as_unknown_and_not_as_nobody_out() -> None:
    view = structured(EMPTY_INDEX, "", {"clubs": ["TEN", "JAX"], "week": WEEK})
    assert view["published"] == "not_published"
    assert view["games"] == []
    assert view["clubs_without_a_listed_game"] == ["JAX", "TEN"]


@pytest.mark.usefixtures("configured")
def test_a_listed_player_reaches_the_agent_under_the_game_he_was_listed_for() -> None:
    view = structured(INDEX, fixtures.PUBLISHED, {"clubs": ["TEN"], "week": WEEK})

    assert view["published"] == "published"
    assert view["published_at"] == "2026-01-04T16:35:00+00:00"
    assert view["games"] == [
        {
            "away": "TEN",
            "home": "JAX",
            "inactive": [
                {"player": "Amani Hooker", "club": "TEN", "position": "S"},
                {"player": "Arden Key", "club": "TEN", "position": "LB"},
            ],
        }
    ]
    assert view["clubs_without_a_listed_game"] == []


@pytest.mark.usefixtures("configured")
def test_a_club_with_no_list_is_named_rather_than_returned_as_an_empty_one() -> None:
    """An empty list under a club's own name reads as nobody being out, which
    is the one thing this source must never be made to say."""
    view = structured(
        INDEX, fixtures.PUBLISHED, {"clubs": ["TEN", "BUF"], "week": WEEK}
    )
    assert [game["away"] for game in view["games"]] == ["TEN"]
    assert view["clubs_without_a_listed_game"] == ["BUF"]


@pytest.mark.usefixtures("configured")
def test_an_earlier_weeks_list_does_not_reach_the_agent_as_this_weeks() -> None:
    view = structured(INDEX, fixtures.PUBLISHED, {"clubs": ["TEN"], "week": 17})
    assert view["games"] == []
    assert view["clubs_without_a_listed_game"] == ["TEN"]
