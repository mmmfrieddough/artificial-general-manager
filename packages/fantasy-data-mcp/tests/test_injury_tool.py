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

LAMB = {"name": "CeeDee Lamb", "club": "DAL", "position": "WR"}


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
        # Every fixture page carries the week the tests ask for whatever
        # address reached it, so only this shows the request named that week.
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
        fixtures.PUBLISHED,
        {
            "players": [
                LAMB,
                {"name": "A.J. Brown", "club": "PHI", "position": "WR"},
            ],
            "week": WEEK,
        },
    )

    assert view["published"] == "published"
    assert view["reported"] == [
        {
            "player": "CeeDee Lamb",
            "club": "DAL",
            "position": "WR",
            "practice": "limited",
            "designation": "questionable",
            "reason": "Ankle",
            "disagreed": [],
        },
        {
            "player": "A.J. Brown",
            "club": "PHI",
            "position": "WR",
            "practice": "did_not_participate",
            "designation": "out",
            "reason": "Not injury related - personal matter",
            "disagreed": [],
        },
    ]
    assert view["season"] == SEASON
    assert view["week"] == WEEK


@pytest.mark.usefixtures("configured")
def test_a_player_whose_name_alone_matched_is_kept_out_of_the_report() -> None:
    view = structured(
        fixtures.PUBLISHED,
        {
            "players": [{"name": "Chris Jones", "club": "MIN", "position": "WR"}],
            "week": WEEK,
        },
    )

    assert view["reported"] == []
    assert view["contradicted"] == ["Chris Jones"]
    assert view["absent"] == []


@pytest.mark.usefixtures("configured")
def test_a_club_is_named_back_in_the_spelling_it_was_asked_for() -> None:
    view = structured(
        fixtures.PUBLISHED,
        {
            "players": [{"name": "Marvin Harrison", "club": "ARI", "position": "WR"}],
            "week": WEEK,
        },
    )

    assert view["reported"][0]["club"] == "ARI"


@pytest.mark.usefixtures("configured")
def test_a_club_still_to_file_is_named_in_the_spelling_the_caller_holds() -> None:
    awaiting_arizona = fixtures.page(
        fixtures.ARIZONA_KANSAS_CITY
        + fixtures.awaited("Cardinals")
        + fixtures.club("Chiefs", fixtures.CHRIS_JONES)
    )
    view = structured(
        awaiting_arizona,
        {
            "players": [{"name": "Marvin Harrison", "club": "ARI", "position": "WR"}],
            "week": WEEK,
        },
    )

    assert view["absent"] == ["Marvin Harrison"]
    assert view["clubs_awaited"] == ["ARI"]


@pytest.mark.usefixtures("configured")
def test_evidence_the_caller_does_not_hold_does_not_refuse_a_player() -> None:
    view = structured(
        fixtures.PUBLISHED,
        {
            "players": [{"name": "CeeDee Lamb", "club": " ", "position": " "}],
            "week": WEEK,
        },
    )

    assert [row["player"] for row in view["reported"]] == ["CeeDee Lamb"]
    assert view["contradicted"] == []


@pytest.mark.usefixtures("configured")
def test_a_join_made_over_a_disagreement_says_which_one() -> None:
    view = structured(
        fixtures.PUBLISHED,
        {
            "players": [{"name": "CeeDee Lamb", "club": "PHI", "position": "WR"}],
            "week": WEEK,
        },
    )

    assert view["reported"][0]["disagreed"] == ["club"]


@pytest.mark.usefixtures("configured")
def test_an_unpublished_page_is_never_reported_as_a_week_nobody_is_hurt_in() -> None:
    # Absence here and absence from a published report read identically, and
    # only `published` separates them.
    view = structured(fixtures.SCAFFOLD_ONLY, {"players": [LAMB], "week": WEEK})

    assert view["published"] == "not_published"
    assert view["reported"] == []
    assert view["absent"] == ["CeeDee Lamb"]


@pytest.mark.usefixtures("configured")
def test_last_week_filing_is_never_reported_as_this_week() -> None:
    view = structured(fixtures.LAST_WEEK, {"players": [LAMB], "week": WEEK})

    assert view["published"] == "not_published"
    assert view["reported"] == []
    assert view["absent"] == ["CeeDee Lamb"]


@pytest.mark.usefixtures("configured")
def test_a_club_that_has_not_filed_is_named_beside_its_absent_players() -> None:
    view = structured(fixtures.PARTIALLY_PUBLISHED, {"players": [LAMB], "week": WEEK})

    assert view["published"] == "published"
    assert view["absent"] == ["CeeDee Lamb"]
    assert view["clubs_awaited"] == ["DAL"]
