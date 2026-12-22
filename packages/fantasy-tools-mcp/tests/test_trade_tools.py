"""A trade priced from the wrong league facts reads exactly like one that is not.

What the engine's suite cannot see is which of them reached it: the lock ESPN
publishes for a trade rather than the two beside it, the slot an arriving player
held on the roster he is leaving, the injured reserve place carried outside the
roster, the deadline the league itself sets, and the projection for this week
rather than the season one beside it.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import anyio
import fantasy_tools_mcp
import league_fixture
import pytest
from espn_fantasy import Player
from fantasy_data.playing import health_by_player
from fantasy_engine.availability import VACANT_SLOT_SHARE
from fantasy_engine.playing_chance import Health
from fantasy_tools_mcp import build_server
from league_fixture import (
    OTHER_TEAM_ID,
    PERIOD,
    TEAM_ID,
    connection,
    games_feed,
    install,
    league_body,
)
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

LOCKED_QUARTERBACK, RUNNER, FLEX_RUNNER = 101, 102, 103
BENCH_RUNNER, BENCH_RECEIVER, RESERVE_RUNNER = 104, 105, 106
RIVAL_FLEX_RECEIVER, RIVAL_BENCH_RECEIVER, RIVAL_LAST_RECEIVER = 203, 204, 205
WEEKS = 17
"""Every season projection in the fixture is this week's, seventeen times."""

RIVAL_QUARTERBACK = 201
FINAL_PERIOD = 17
LATE_BYE = 8
"""The bye of the club every player but the locked quarterback plays for."""


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


@pytest.fixture
def trade_locked_receiver(monkeypatch: pytest.MonkeyPatch) -> None:
    """A player ESPN reports as locked out of a trade and into a lineup, which
    is the pair of flags it publishes separately."""
    # The roster read and the player pool are served from the same entry
    # objects, so the flag is set on the entry rather than on either view.
    for _, entry in league_fixture.ROSTERS[OTHER_TEAM_ID]:
        if entry["id"] == RIVAL_FLEX_RECEIVER:
            monkeypatch.setitem(entry, "tradeLocked", True)


def seated_league() -> dict[str, Any]:
    """The same league with a receiver seat of its own.

    The fixture's lineup starts a quarterback, a runner and a flex, so no seat
    demands a receiver and a roster carrying one is short of nothing. A search
    reads where a team is thin from the seats its lineup demands, so without
    this the two rosters have nothing either of them needs.
    """
    return league_body(
        lineup_slot_counts={"0": 1, "2": 1, "4": 1, "23": 1, "20": 2, "21": 1}
    )


def closed_league() -> dict[str, Any]:
    """The same league, a day after it stopped accepting trades."""
    body = league_body()
    body["settings"]["tradeSettings"]["deadlineDate"] = int(
        (datetime.now(UTC) - timedelta(days=1)).timestamp() * 1000
    )
    return body


def call(tool: str, league: dict[str, Any] | None = None, **arguments: Any) -> Any:
    server = build_server(connection(league), games_feed())
    result = anyio.run(server.call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def swap(**arguments: Any) -> Any:
    """A bench runner for the receiver the other team starts in its flex."""
    return call(
        "fantasy_evaluate_trade",
        sides=[
            {"team_id": TEAM_ID, "sends": [BENCH_RUNNER]},
            {"team_id": OTHER_TEAM_ID, "sends": [RIVAL_FLEX_RECEIVER]},
        ],
        **arguments,
    )


@pytest.mark.usefixtures("configured")
def test_a_package_is_priced_on_both_rosters_and_on_this_week() -> None:
    # The season figure beside the weekly one would make every total here
    # seventeen times too large, and one side's answer says nothing about the
    # other's: this package improves the roster receiving the better player
    # and costs the roster sending him.
    report = swap()
    mine, theirs = report["teams"]

    assert report["check"]["legal"]
    assert mine["current"]["total_points"] == pytest.approx((300 + 200 + 150) / WEEKS)
    assert mine["lineup"]["total_points"] == pytest.approx((300 + 200 + 185) / WEEKS)
    assert mine["gain"] == pytest.approx((185 - 150) / WEEKS)
    assert theirs["current"]["total_points"] == pytest.approx((290 + 195 + 185) / WEEKS)
    assert theirs["lineup"]["total_points"] == pytest.approx((290 + 195 + 100) / WEEKS)
    assert theirs["gain"] == pytest.approx((100 - 185) / WEEKS)


@pytest.mark.usefixtures("configured")
def test_an_arriving_player_lands_on_the_bench_rather_than_in_the_slot_he_held() -> (
    None
):
    # He holds the flex on the roster he is leaving, and this roster already
    # seats somebody there. Carried across in that slot he fills a seat twice
    # over, and what the platform actually does is bench him and leave the
    # lineup to be set afterwards.
    report = swap()
    mine = report["teams"][0]

    assert [
        (seat["slot"], seat["player_id"], seat["name"], seat["position"])
        for seat in mine["lineup"]["placements"]
    ] == [
        ("QB", LOCKED_QUARTERBACK, "Player 101", "QB"),
        ("RB", RUNNER, "Player 102", "RB"),
        ("FLEX", RIVAL_FLEX_RECEIVER, "Player 203", "WR"),
    ]
    assert mine["lineup"]["changes"] == [
        {
            "player_id": FLEX_RUNNER,
            "name": "Player 103",
            "position": "RB",
            "pro_team": "DET",
            "from_slot": "FLEX",
            "to_slot": None,
        },
        {
            "player_id": RIVAL_FLEX_RECEIVER,
            "name": "Player 203",
            "position": "WR",
            "pro_team": "DET",
            "from_slot": None,
            "to_slot": "FLEX",
        },
    ]


@pytest.mark.usefixtures("configured")
def test_a_package_reports_the_weeks_it_changes_what_a_side_can_start() -> None:
    # A runner for a receiver leaves this roster one runner thinner and the
    # other one deeper, every week left but the bye both players share. The
    # quarterback is the cell that says why only changed ones are carried: this
    # league starts one, the only one here has a bye of his own, and the trade
    # does not touch him, so a deficit that is real belongs to the coverage
    # tool rather than to an answer about this package.
    report = swap()
    mine, theirs = report["teams"]

    assert {row["scoring_period"] for row in mine["coverage"]} == (
        set(range(PERIOD, FINAL_PERIOD + 1)) - {LATE_BYE}
    )
    assert {row["position"] for row in mine["coverage"]} == {"RB", "WR"}
    assert [row for row in mine["coverage"] if row["scoring_period"] == PERIOD] == [
        {
            "position": "RB",
            "scoring_period": PERIOD,
            "required": 1,
            "before": 3,
            "after": 2,
        },
        {
            "position": "WR",
            "scoring_period": PERIOD,
            "required": 0,
            "before": 1,
            "after": 2,
        },
    ]
    assert [row for row in theirs["coverage"] if row["scoring_period"] == PERIOD] == [
        {
            "position": "RB",
            "scoring_period": PERIOD,
            "required": 1,
            "before": 1,
            "after": 2,
        },
        {
            "position": "WR",
            "scoring_period": PERIOD,
            "required": 0,
            "before": 3,
            "after": 2,
        },
    ]


@pytest.mark.usefixtures("configured", "trade_locked_receiver")
def test_the_trade_lock_is_read_rather_than_the_lineup_one_beside_it() -> None:
    # His game is ahead and his lineup flag is clear, so every other read here
    # says he can be moved. Only the trade flag says the exchange is closed.
    report = swap()

    assert report["check"]["problems"] == [
        {
            "fault": "locked",
            "team_id": OTHER_TEAM_ID,
            "player_id": RIVAL_FLEX_RECEIVER,
            "name": "Player 203",
            "position": "WR",
            "pro_team": "DET",
        }
    ]
    assert [
        player["player_id"] for player in report["check"]["deadline"]["locked"]
    ] == [RIVAL_FLEX_RECEIVER]
    assert report["teams"][0]["gain"] == pytest.approx((185 - 150) / WEEKS)


@pytest.mark.usefixtures("configured")
def test_a_player_the_other_side_holds_is_not_a_free_agent_to_take_beside_it() -> None:
    # ESPN's pool token says `ONTEAM` for a free agent in this league's own
    # bodies, so an acquisition read off the token alone offers this as legal
    # and takes a player off a roster without paying for him.
    report = call(
        "fantasy_evaluate_trade",
        sides=[
            {
                "team_id": TEAM_ID,
                "sends": [BENCH_RUNNER],
                "adds": [RIVAL_BENCH_RECEIVER],
            },
            {"team_id": OTHER_TEAM_ID, "sends": [RIVAL_FLEX_RECEIVER]},
        ],
    )

    assert report["check"]["problems"] == [
        {
            "fault": "not_available",
            "team_id": TEAM_ID,
            "player_id": RIVAL_BENCH_RECEIVER,
            "name": "Player 204",
            "position": "WR",
            "pro_team": "DET",
        }
    ]


@pytest.mark.usefixtures("configured")
def test_two_players_for_one_leaves_a_full_roster_short_of_a_place() -> None:
    report = call(
        "fantasy_evaluate_trade",
        sides=[
            {"team_id": TEAM_ID, "sends": [BENCH_RUNNER]},
            {
                "team_id": OTHER_TEAM_ID,
                "sends": [RIVAL_FLEX_RECEIVER, RIVAL_BENCH_RECEIVER],
            },
        ],
    )
    mine, theirs = report["teams"]

    assert report["check"]["problems"] == [
        {
            "fault": "over_roster_limit",
            "team_id": TEAM_ID,
            "player_id": None,
            "name": None,
            "position": None,
            "pro_team": None,
        }
    ]
    assert (mine["open_spots"], mine["open_spots_after"]) == (0, -1)
    assert mine["lineup"] is not None and theirs["lineup"] is not None


@pytest.mark.usefixtures("configured")
def test_a_side_left_over_a_limit_is_named_whichever_positions_move() -> None:
    # Three runners outside injured reserve against a limit of two. A runner
    # sent fits only because the one in reserve is not counted, and receiver
    # for receiver leaves all three, which ESPN refuses until one is dropped.
    limited = league_body(position_limits={"2": 2})
    receivers = [
        {"team_id": OTHER_TEAM_ID, "sends": [RIVAL_BENCH_RECEIVER]},
    ]

    runner_sent = swap(league=limited)
    receiver_sent = call(
        "fantasy_evaluate_trade",
        limited,
        sides=[{"team_id": TEAM_ID, "sends": [BENCH_RECEIVER]}, *receivers],
    )
    runner_dropped = call(
        "fantasy_evaluate_trade",
        limited,
        sides=[
            {"team_id": TEAM_ID, "sends": [BENCH_RECEIVER], "drops": [BENCH_RUNNER]},
            *receivers,
        ],
    )

    assert runner_sent["check"]["legal"]
    assert receiver_sent["check"]["problems"] == [
        {
            "fault": "over_position_limit",
            "team_id": TEAM_ID,
            "player_id": None,
            "name": None,
            "position": "RB",
            "pro_team": None,
        }
    ]
    assert runner_dropped["check"]["legal"]


@pytest.mark.usefixtures("configured")
def test_a_player_on_injured_reserve_is_held_outside_the_roster_and_refused() -> None:
    # ESPN carries the injured reserve place beside the roster's own, so he is
    # held and occupies none of it. Answered as an ordinary trade this prices a
    # place on the other roster that nothing here reads.
    with pytest.raises(ToolError, match="injured reserve"):
        call(
            "fantasy_evaluate_trade",
            sides=[
                {"team_id": TEAM_ID, "sends": [RESERVE_RUNNER]},
                {"team_id": OTHER_TEAM_ID, "sends": [RIVAL_FLEX_RECEIVER]},
            ],
        )


@pytest.mark.usefixtures("configured")
def test_nothing_is_legal_once_the_league_has_stopped_accepting_trades() -> None:
    report = swap(league=closed_league())

    assert report["check"]["problems"] == [
        {
            "fault": "past_deadline",
            "team_id": None,
            "player_id": None,
            "name": None,
            "position": None,
            "pro_team": None,
        }
    ]
    assert report["teams"][0]["gain"] == pytest.approx((185 - 150) / WEEKS)


@pytest.mark.usefixtures("configured")
def test_an_id_espn_does_not_know_is_refused_rather_than_left_out() -> None:
    with pytest.raises(ToolError, match="knows no player"):
        call(
            "fantasy_evaluate_trade",
            sides=[
                {"team_id": TEAM_ID, "sends": [BENCH_RUNNER], "adds": [999999]},
                {"team_id": OTHER_TEAM_ID, "sends": [RIVAL_FLEX_RECEIVER]},
            ],
        )


@pytest.mark.usefixtures("configured")
def test_a_bench_runner_who_starts_nowhere_costs_the_lineup_nothing() -> None:
    # ESPN projects him for a hundred points across the season, which is what a
    # roster reading its own players would think it was giving up. This lineup
    # starts three, and he is the fourth-best of the four who could fill them.
    report = call("fantasy_calculate_roster_surplus")
    costs = {player["player_id"]: player["cost"] for player in report["players"]}

    assert report["lineup"]["total_points"] == pytest.approx((300 + 200 + 150) / WEEKS)
    assert costs[BENCH_RUNNER] == pytest.approx(0.0)
    assert costs[BENCH_RECEIVER] == pytest.approx(0.0)
    assert costs[FLEX_RUNNER] == pytest.approx((150 - 100) / WEEKS)
    assert costs[LOCKED_QUARTERBACK] == pytest.approx(300 / WEEKS)
    assert RESERVE_RUNNER not in costs
    quarterback = next(
        player
        for player in report["players"]
        if player["player_id"] == LOCKED_QUARTERBACK
    )
    assert (quarterback["name"], quarterback["position"]) == ("Player 101", "QB")


@pytest.mark.usefixtures("configured")
def test_another_team_is_priced_the_same_way_as_your_own() -> None:
    report = call("fantasy_calculate_roster_surplus", team_id=OTHER_TEAM_ID)
    costs = {player["player_id"]: player["cost"] for player in report["players"]}

    assert report["team_id"] == OTHER_TEAM_ID
    assert report["lineup"]["total_points"] == pytest.approx((290 + 195 + 185) / WEEKS)
    assert costs[RIVAL_FLEX_RECEIVER] == pytest.approx((185 - 20) / WEEKS)
    assert costs[RIVAL_BENCH_RECEIVER] == pytest.approx(0.0)


@pytest.mark.usefixtures("configured")
def test_the_search_offers_a_bench_runner_for_the_receiver_it_can_start() -> None:
    # The season figure beside the weekly one would make every figure here
    # seventeen times too large, and the other team is the counterparty by
    # default rather than by being named.
    report = call("fantasy_enumerate_trade_packages", seated_league())
    package = report["packages"][0]

    assert package["owner"]["sends"] == [BENCH_RUNNER]
    assert package["counterparty"]["sends"] == [RIVAL_FLEX_RECEIVER]
    assert package["owner"]["gain"] == pytest.approx((185 - 90) / WEEKS)
    assert package["counterparty"]["gain"] == pytest.approx((100 - 185) / WEEKS)
    assert package["owner"]["drops_at"] == package["counterparty"]["drops_at"] == []
    assert report["owner_thin"] == ["QB", "WR"]
    assert report["counterparties"][0]["team_id"] == OTHER_TEAM_ID
    assert report["counterparties"][0]["thin"] == ["QB", "RB"]


@pytest.mark.usefixtures("configured")
def test_neither_a_reserved_player_nor_a_locked_one_is_ever_offered() -> None:
    # The quarterback's game has started and the runner is held beside the
    # roster rather than in it, so no package the search builds can carry
    # either. ESPN reports the reserve place and the kickoff separately.
    report = call("fantasy_enumerate_trade_packages", seated_league())
    offered = report["counterparties"][0]["offered"]

    assert sorted(offered) == [RUNNER, FLEX_RUNNER, BENCH_RUNNER]
    assert (LOCKED_QUARTERBACK not in offered) and (RESERVE_RUNNER not in offered)
    assert report["locked_out"] == 1


@pytest.mark.usefixtures("configured")
def test_a_player_neither_side_gains_from_does_not_make_a_second_package() -> None:
    # The other team's last receiver adds nothing to either lineup, so the
    # bench receiver with him is the bench receiver alone written longer. Both
    # score the same for both sides, and only the smaller one comes back.
    report = call("fantasy_enumerate_trade_packages", seated_league())
    exchanges = [
        (package["owner"]["sends"], package["counterparty"]["sends"])
        for package in report["packages"]
    ]

    assert ([BENCH_RUNNER], [RIVAL_BENCH_RECEIVER]) in exchanges
    assert (
        [BENCH_RUNNER],
        [RIVAL_BENCH_RECEIVER, RIVAL_LAST_RECEIVER],
    ) not in exchanges


@pytest.mark.usefixtures("configured", "trade_locked_receiver")
def test_a_receiver_espn_has_locked_out_of_a_trade_is_never_asked_for() -> None:
    # He is the best receiver the other roster holds, and his trade flag is the
    # one that decides it: his kickoff is still ahead and ESPN reports him
    # movable into a lineup. The count is per roster, so it is the
    # counterparty's rather than the owner's.
    report = call("fantasy_enumerate_trade_packages", seated_league())

    assert RIVAL_FLEX_RECEIVER not in report["counterparties"][0]["wanted"]
    assert (report["locked_out"], report["counterparties"][0]["locked_out"]) == (1, 1)
    assert all(
        RIVAL_FLEX_RECEIVER not in package["counterparty"]["sends"]
        for package in report["packages"]
    )


@pytest.mark.usefixtures("configured")
def test_a_league_that_has_stopped_accepting_trades_is_still_searched() -> None:
    report = call("fantasy_enumerate_trade_packages", closed_league())

    assert report["past_deadline"]
    assert report["counterparties"]


@pytest.mark.usefixtures("configured")
def test_a_counterparty_this_league_does_not_field_is_refused() -> None:
    with pytest.raises(ToolError, match="fields no team 99; it fields 1, 2"):
        call("fantasy_enumerate_trade_packages", counterparty_team_ids=[99])


@pytest.mark.usefixtures("configured")
def test_a_trade_between_opponents_moves_both_sides_chance_of_winning_this_week() -> (
    None
):
    # The two sides meet this week, so each one's after is against the lineup
    # the trade leaves the other, and the receiver moving changes both.
    mine, theirs = swap()["teams"]

    for side, opponent in ((mine, OTHER_TEAM_ID), (theirs, TEAM_ID)):
        assert side["win_chance"]["opponent_team_id"] == opponent
        assert side["win_chance"]["formula_version"] == "win-chance/1"
    assert mine["win_chance"]["after"] > mine["win_chance"]["before"]
    assert mine["win_chance"]["before"] + theirs["win_chance"]["before"] == (
        pytest.approx(1.0)
    )
    assert mine["win_chance"]["after"] + theirs["win_chance"]["after"] == (
        pytest.approx(1.0)
    )


@pytest.mark.usefixtures("configured")
def test_a_trade_leaving_no_roster_has_no_chance_after_it() -> None:
    report = call(
        "fantasy_evaluate_trade",
        sides=[
            {"team_id": TEAM_ID, "sends": [BENCH_RUNNER, RIVAL_BENCH_RECEIVER]},
            {"team_id": OTHER_TEAM_ID, "sends": [RIVAL_FLEX_RECEIVER]},
        ],
    )

    mine, _ = report["teams"]
    assert mine["win_chance"]["after"] is None
    assert mine["win_chance"]["before"] is not None


@pytest.mark.usefixtures("configured")
def test_a_package_is_priced_over_every_week_left_in_the_season() -> None:
    # The receiver arriving takes the flex from the runner who held it, and the
    # runner falls to the bench in place of the one leaving. Every player but
    # the quarterback shares a bye, which leaves no lineup to change that week.
    season = swap()["teams"][0]["season"]
    weeks = {week["scoring_period"]: week["raw"] for week in season["weeks"]}

    assert sorted(weeks) == list(range(PERIOD + 1, FINAL_PERIOD + 1))
    assert weeks[PERIOD + 1] == pytest.approx(
        (185 - 150 + VACANT_SLOT_SHARE * (150 - 100)) / WEEKS
    )
    assert weeks[LATE_BYE] == 0.0
    assert season["raw"] == pytest.approx(sum(weeks.values()))


@pytest.mark.usefixtures("configured")
def test_a_player_whose_game_has_kicked_off_is_traded_once_the_week_is_over() -> None:
    # His game has started and ESPN reports his trade open.
    report = call(
        "fantasy_evaluate_trade",
        sides=[
            {"team_id": TEAM_ID, "sends": [LOCKED_QUARTERBACK]},
            {"team_id": OTHER_TEAM_ID, "sends": [RIVAL_QUARTERBACK]},
        ],
    )
    mine, _ = report["teams"]

    assert report["check"]["legal"]
    assert [player["player_id"] for player in report["check"]["held_by_kickoff"]] == [
        LOCKED_QUARTERBACK
    ]
    assert mine["gain"] == 0.0
    assert mine["season"]["raw"] < 0
    assert all(row["scoring_period"] > PERIOD for row in mine["coverage"])


@pytest.mark.usefixtures("configured")
def test_a_trade_reads_how_long_its_players_have_been_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A roster read carries no results, and without them every hurt player
    looks out for the season so far."""
    seen: list[Player] = []

    def spying(players: Sequence[Player], **rest: Any) -> dict[int, Health]:
        seen.extend(players)
        return health_by_player(players, **rest)

    monkeypatch.setattr(fantasy_tools_mcp, "health_by_player", spying)
    swap()

    assert seen
    assert all(player.stats for player in seen)
