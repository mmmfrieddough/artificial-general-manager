"""What the lineup check would approve if it read the league wrongly.

Each failure here is one the platform refuses afterwards while the answer that
produced it looks well formed: a bench place counted as a seat, a locked
player moved, a slot this league does not field taken for one it does.
"""

from pathlib import Path
from typing import Any

import anyio
import pytest
from fantasy_tools_mcp import build_server
from league_fixture import connection, install, league_body
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

CURRENT = [
    {"slot": "QB", "player_id": 101},
    {"slot": "RB", "player_id": 102},
    {"slot": "FLEX", "player_id": 103},
]


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def check(
    placements: list[dict[str, Any]], league: dict[str, Any] | None = None
) -> Any:
    result = anyio.run(
        build_server(connection(league)).call_tool,
        "fantasy_validate_lineup_change",
        {"placements": placements},
    )
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


@pytest.mark.usefixtures("configured")
def test_the_bench_is_not_a_seat_the_lineup_can_be_placed_into() -> None:
    # The league's slot counts carry Bench and IR with real counts. Counted as
    # starting slots, this proposal is legal, the roster reads as eighteen
    # seats rather than three, and nothing in the answer shows it.
    checked = check([*CURRENT, {"slot": "Bench", "player_id": 104}])

    assert not checked["legal"]
    assert checked["problems"] == [
        {
            "fault": "not_a_starting_slot",
            "player_id": 104,
            "name": "Player 104",
            "position": "RB",
            "pro_team": "DET",
            "slot": "Bench",
        }
    ]


@pytest.mark.usefixtures("configured")
def test_the_empty_seats_are_the_ones_that_score() -> None:
    # A lineup naming one starter leaves the other two scoring seats empty.
    # With the bench among them the count would be five, and a report of the
    # seats an owner still has to fill would be wrong by the bench's size.
    checked = check(CURRENT[:1])

    assert sorted(checked["vacant"]) == ["FLEX", "RB"]


@pytest.mark.usefixtures("configured")
def test_a_roster_over_a_limit_is_refused_every_change_that_moves_somebody() -> None:
    # Three runners outside injured reserve and one in it. At a limit of three
    # the one in reserve is not counted and the swap stands; at two the roster
    # is over.
    swap = [*CURRENT[:2], {"slot": "FLEX", "player_id": 104}]

    within = check(swap, league_body(position_limits={"2": 3}))
    over = check(swap, league_body(position_limits={"2": 2}))

    assert within["legal"]
    assert over["problems"] == [
        {
            "fault": "over_position_limit",
            "player_id": None,
            "name": None,
            "position": "RB",
            "pro_team": None,
            "slot": None,
        }
    ]


@pytest.mark.usefixtures("configured")
def test_a_player_whose_game_has_started_cannot_be_moved() -> None:
    # The kickoff comes from the NFL schedule this tool reads; no agent-facing
    # read publishes one, so a check fed from the agent's own reads could only
    # assume he was still movable.
    checked = check(
        [{"slot": "RB", "player_id": 102}, {"slot": "FLEX", "player_id": 103}]
    )

    assert not checked["legal"]
    assert checked["problems"] == [
        {
            "fault": "locked",
            "player_id": 101,
            "name": "Player 101",
            "position": "QB",
            "pro_team": "KC",
            "slot": None,
        }
    ]
    assert [player["player_id"] for player in checked["deadline"]["locked"]] == [101]


@pytest.mark.usefixtures("configured")
def test_a_legal_swap_carries_the_deadline_of_the_players_it_moves() -> None:
    swapped = [*CURRENT[:2], {"slot": "FLEX", "player_id": 104}]

    checked = check(swapped)

    assert checked["legal"]
    assert {
        (move["player_id"], move["name"], move["position"]) for move in checked["moves"]
    } == {(103, "Player 103", "RB"), (104, "Player 104", "RB")}
    assert checked["deadline"]["at"] is not None
    assert checked["deadline"]["locked"] == []


@pytest.mark.usefixtures("configured")
def test_a_player_the_roster_does_not_hold_is_named_where_espn_knows_him() -> None:
    # Neither is on the roster the check reads, so a name for either has to be
    # read separately, and an id ESPN does not know has none to read.
    checked = check([*CURRENT[:2], {"slot": "FLEX", "player_id": 302}])
    unknown = check([*CURRENT[:2], {"slot": "FLEX", "player_id": 999}])

    assert checked["problems"] == [
        {
            "fault": "not_rostered",
            "player_id": 302,
            "name": "Player 302",
            "position": "RB",
            "pro_team": "DET",
            "slot": "FLEX",
        }
    ]
    assert unknown["problems"] == [
        {
            "fault": "not_rostered",
            "player_id": 999,
            "name": None,
            "position": None,
            "pro_team": None,
            "slot": "FLEX",
        }
    ]


@pytest.mark.usefixtures("configured")
def test_a_slot_this_league_does_not_field_is_refused() -> None:
    # `TE` is a slot ESPN defines and this league zeroes. Silently treating it
    # as unknown would report a lineup as illegal for the wrong reason.
    with pytest.raises(ToolError, match="fields no slot named 'TE'"):
        check([{"slot": "TE", "player_id": 102}])


@pytest.mark.usefixtures("configured")
def test_injured_reserve_is_not_part_of_a_lineup_change() -> None:
    # A player on injured reserve is activated by a roster move. Left in the
    # roster the check reads, benching him would read as a legal lineup.
    checked = check(CURRENT)

    assert checked["legal"]
    assert 106 not in {move["player_id"] for move in checked["moves"]}


@pytest.mark.usefixtures("configured")
def test_the_superflex_league_is_refused_by_the_board_rather_than_ranked() -> None:
    superflex = league_body(
        lineup_slot_counts={"0": 1, "7": 1, "2": 1, "20": 2, "21": 1}
    )
    with pytest.raises(ToolError):
        anyio.run(
            build_server(connection(superflex)).call_tool,
            "fantasy_build_draft_board",
            {},
        )
