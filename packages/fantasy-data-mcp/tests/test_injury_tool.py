"""What the injury tool could lose or soften on the way to the agent."""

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

import fixtures

SEASON = 2026
WEEK = 2


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    profile = tmp_path / "espn-profile.json"
    profile.write_text(
        json.dumps({"season": SEASON, "league_id": 9998887, "team_id": 4})
    )
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(profile))
    monkeypatch.setenv(STATE_PATH_VARIABLE, str(tmp_path / "state.sqlite3"))


def structured(document: str, arguments: dict[str, Any]) -> Any:
    def answer(request: httpx.Request) -> httpx.Response:
        # The season and week the page is addressed by are the ones the rows
        # are stamped with, and neither is read back off the page, so a pair
        # transposed here returns another week's report under this week's
        # label and every other assertion still holds.
        assert str(request.url) == (
            f"https://www.nfl.com/injuries/league/{SEASON}/REG{arguments['week']}"
        )
        return httpx.Response(200, text=document)

    def connect() -> PageClient:
        return PageClient(httpx.AsyncClient(transport=httpx.MockTransport(answer)))

    result = anyio.run(
        build_server(connect).call_tool, "football_get_injury_report", arguments
    )
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.mark.usefixtures("configured")
def test_a_reported_player_reaches_the_agent_with_the_club_own_words() -> None:
    view = structured(
        fixtures.PUBLISHED, {"players": ["CeeDee Lamb", "A.J. Brown"], "week": WEEK}
    )

    assert view["published"] == "published"
    assert view["reported"] == [
        {
            "player": "CeeDee Lamb",
            "club": "Cowboys",
            "position": "WR",
            "practice": "limited",
            "designation": "questionable",
            "reason": "Ankle",
        },
        {
            "player": "A.J. Brown",
            "club": "Eagles",
            "position": "WR",
            "practice": "did_not_participate",
            "designation": "out",
            "reason": "Not injury related - personal matter",
        },
    ]
    assert view["season"] == SEASON
    assert view["week"] == WEEK


@pytest.mark.usefixtures("configured")
def test_an_unpublished_page_is_never_reported_as_a_week_nobody_is_hurt_in() -> None:
    # Absence here and absence from a published report read identically, and
    # only `published` separates them.
    view = structured(
        fixtures.SCAFFOLD_ONLY, {"players": ["CeeDee Lamb"], "week": WEEK}
    )

    assert view["published"] == "not_published"
    assert view["reported"] == []
    assert view["absent"] == ["CeeDee Lamb"]


@pytest.mark.usefixtures("configured")
def test_a_club_that_has_not_filed_is_named_beside_its_absent_players() -> None:
    view = structured(
        fixtures.PARTIALLY_PUBLISHED, {"players": ["CeeDee Lamb"], "week": WEEK}
    )

    assert view["published"] == "published"
    assert view["absent"] == ["CeeDee Lamb"]
    assert view["clubs_awaited"] == ["Cowboys"]
