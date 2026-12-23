"""The agent weighs a move or a hypothetical on what the season model returns,
so an override that lands in the wrong stage, or detail that describes a
different run, misleads it without any sign."""

import math
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import anyio
import fantasy_tools_mcp
import httpx
import league_fixture
import pytest
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from fantasy_engine import SeasonOdds, TeamOdds
from fantasy_state import (
    LEAGUE,
    ROSTERS,
    TEMPLATE,
    Fact,
    Installation,
    model_version,
    open_history,
    open_model_runs,
    read_credentials,
    season_runner,
)
from fantasy_tools_mcp import build_server
from league_fixture import (
    LEAGUE_ID,
    OTHER_TEAM_ID,
    PERIOD,
    SEASON,
    TEAM_ID,
    connection,
    games_feed,
)
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

TOOL = "fantasy_run_season_model"
FINAL = 15
LISTED_SCHEDULE = league_fixture.schedule_body


def schedule_with_final() -> dict[str, Any]:
    """The fixture's one listed matchup, with a final after the fourteen-week
    regular season so the two-team bracket has a round to play."""
    body = LISTED_SCHEDULE()
    body["settings"]["scheduleSettings"]["matchupPeriods"][str(FINAL)] = [FINAL]
    return body


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    league_fixture.install(tmp_path, monkeypatch)
    monkeypatch.setattr(league_fixture, "schedule_body", schedule_with_final)


def server() -> Any:
    return build_server(connection(), games_feed())


def call(**arguments: Any) -> Any:
    result = anyio.run(server().call_tool, TOOL, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def refusal(**arguments: Any) -> str:
    with pytest.raises(ToolError) as refused:
        anyio.run(server().call_tool, TOOL, arguments)
    return str(refused.value)


def weekly(season_points: float) -> float:
    """Every weekly projection in the fixture is the season figure over 17."""
    return season_points / 17


@pytest.mark.usefixtures("configured")
def test_with_nothing_set_every_team_gets_its_odds_and_their_sampling_error() -> None:
    report = call()

    assert (report["runs"], report["seed"]) == (2_000, 0)
    teams = {row["team_id"]: row for row in report["teams"]}
    assert teams.keys() == {TEAM_ID, OTHER_TEAM_ID}
    # Both teams of two make a two-team bracket, so there is nothing to sample.
    assert all(
        row["playoffs"] == {"chance": 1.0, "error": 0.0} for row in teams.values()
    )
    assert sum(row["title"]["chance"] for row in teams.values()) == pytest.approx(1.0)
    assert teams[TEAM_ID]["title"]["error"] > 0
    assert teams[TEAM_ID]["name"]
    assert report["players"] is None and report["games"] is None


@pytest.mark.usefixtures("configured")
def test_stopping_at_the_games_returns_each_matchup_without_playing_the_season() -> (
    None
):
    report = call(through="games")

    assert report["runs"] is None
    assert [(row["team_id"], row["title"]) for row in report["teams"]] == [
        (TEAM_ID, None),
        (OTHER_TEAM_ID, None),
    ]
    (game,) = report["games"]
    assert (game["home_team_id"], game["away_team_id"]) == (TEAM_ID, OTHER_TEAM_ID)
    # Every starter is healthy, and each still misses a game now and then.
    home = weekly(300.0) + weekly(200.0) + weekly(150.0)
    away = weekly(290.0) + weekly(195.0) + weekly(185.0)
    assert 0.95 * home < game["home_expected"] < home
    assert 0.95 * away < game["away_expected"] < away
    assert 0.0 < game["home_win_chance"] < 0.5
    assert not game["set"]


@pytest.mark.usefixtures("configured")
def test_a_matchup_set_to_a_result_decides_the_seeding_it_carries() -> None:
    report = call(
        matchups=[
            {"team_id": OTHER_TEAM_ID, "matchup_period": PERIOD, "win_chance": 1.0}
        ],
        detail=["season", "games"],
        team_ids=[TEAM_ID, OTHER_TEAM_ID],
    )

    season = {row["team_id"]: row for row in report["season"]}
    assert season[OTHER_TEAM_ID]["finish"][0] == {"chance": 1.0, "error": 0.0}
    assert season[OTHER_TEAM_ID]["wins"] == [
        {"wins": 1.0, "chance": {"chance": 1.0, "error": 0.0}}
    ]
    (game,) = report["games"]
    assert (game["home_win_chance"], game["set"]) == (0.0, True)


@pytest.mark.usefixtures("configured")
def test_a_set_projection_reaches_that_week_s_lineup_alone() -> None:
    report = call(
        projections=[{"player_id": 103, "points": 30.0, "weeks": [5]}],
        detail=["players", "lineups"],
        weeks=[5, 7],
    )

    rows = {(row["player_id"], row["week"]): row for row in report["players"]}
    assert rows[(103, 5)]["projection"] == 30.0
    assert rows[(103, 5)]["projection_set"]
    assert rows[(103, 7)]["projection"] == pytest.approx(weekly(150.0))
    assert rows[(103, 5)]["name"] == "Player 103"
    lineups = {row["week"]: row for row in report["lineups"]}
    # The starters less the odd game a healthy player misses.
    assert (
        lineups[7]["expected"]
        < lineups[5]["expected"]
        < weekly(300.0) + weekly(200.0) + 30.0
    )
    assert set(lineups[5]["starters"]) == {101, 102, 103}


@pytest.mark.usefixtures("configured")
def test_a_scoring_rule_set_by_name_rescores_the_positions_it_names() -> None:
    """Every line in the fixture counts its points in rushing yards."""
    report = call(
        scoring=[
            {"category": "Rushing Yards", "points": 1.0, "by_position": {"RB": 2.0}}
        ],
        detail=["players"],
        weeks=[5],
    )

    rows = {row["player_id"]: row for row in report["players"]}
    assert rows[103]["projection"] == pytest.approx(2 * weekly(150.0))
    assert rows[101]["projection"] == pytest.approx(weekly(300.0))


@pytest.mark.usefixtures("configured")
def test_a_scoring_category_or_position_espn_gives_no_such_name_is_refused() -> None:
    assert "no scoring category is named 'Rushing Yard'" in refusal(
        scoring=[{"category": "Rushing Yard", "points": 1.0}]
    )
    assert "no position is named 'RB1'" in refusal(
        scoring=[
            {"category": "Rushing Yards", "points": 1.0, "by_position": {"RB1": 2.0}}
        ]
    )


@pytest.mark.usefixtures("configured")
def test_a_player_set_to_sit_gives_up_his_seat_and_a_bye_scores_nothing() -> None:
    report = call(
        statuses=[{"player_id": 101, "plays": False, "weeks": [5]}],
        detail=["players"],
        weeks=[5, 6, 7],
    )

    rows = {(row["player_id"], row["week"]): row for row in report["players"]}
    assert (rows[(101, 5)]["sits"], rows[(101, 5)]["started"]) == ("set", False)
    assert rows[(101, 5)]["spread"] == 0.0
    # Kansas City's bye.
    assert rows[(101, 6)]["sits"] == "no game"
    assert (rows[(101, 7)]["sits"], rows[(101, 7)]["started"]) == (None, True)
    assert rows[(101, 7)]["spread"] > 0


@pytest.mark.usefixtures("configured")
def test_a_player_dropped_and_one_picked_up_change_the_lineup_from_that_week() -> None:
    report = call(
        rosters=[
            {"player_id": 101, "team_id": None, "weeks": [5]},
            {"player_id": 300, "team_id": TEAM_ID, "weeks": [5]},
        ],
        detail=["players", "lineups"],
        weeks=[4, 5],
    )

    rows = {(row["player_id"], row["week"]): row for row in report["players"]}
    assert rows[(101, 4)]["started"]
    assert (101, 5) not in rows and (300, 4) not in rows
    assert (rows[(300, 5)]["team_id"], rows[(300, 5)]["started"]) == (TEAM_ID, True)
    assert rows[(300, 5)]["projection"] == pytest.approx(weekly(60.0))
    lineups = {row["week"]: row for row in report["lineups"]}
    assert 300 in lineups[5]["starters"]


@pytest.mark.usefixtures("configured")
def test_a_set_lineup_starts_whom_it_names_and_says_it_was_set() -> None:
    report = call(
        lineups=[{"team_id": TEAM_ID, "starters": [101, 104], "weeks": [5]}],
        detail=["lineups"],
        weeks=[5, 6],
    )

    lineups = {row["week"]: row for row in report["lineups"]}
    assert (set(lineups[5]["starters"]), lineups[5]["set"]) == ({101, 104}, True)
    full = weekly(300.0) + weekly(100.0)
    assert 0.95 * full < lineups[5]["expected"] < full
    assert not lineups[6]["set"]


@pytest.mark.usefixtures("configured")
def test_a_lineup_left_as_set_starts_the_players_espn_shows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Player 104 in the flex seat and player 103, projected higher, on the
    bench."""
    swapped = {103: league_fixture.BENCH, 104: league_fixture.FLEX}
    monkeypatch.setitem(
        league_fixture.ROSTERS,
        TEAM_ID,
        [
            (swapped.get(entry["id"], slot), entry)
            for slot, entry in league_fixture.ROSTERS[TEAM_ID]
        ],
    )

    as_set = call(lineups=[{"team_id": TEAM_ID}], detail=["lineups"], weeks=[5])
    best = call(detail=["lineups"], weeks=[5])

    assert set(as_set["lineups"][0]["starters"]) == {101, 102, 104}
    assert set(best["lineups"][0]["starters"]) == {101, 102, 103}


@pytest.mark.usefixtures("configured")
def test_a_lineup_left_as_set_leaves_a_dropped_starter_s_seat_to_its_others() -> None:
    report = call(
        rosters=[{"player_id": 102, "team_id": None}],
        lineups=[{"team_id": TEAM_ID}],
        detail=["lineups"],
        weeks=[5],
    )

    (lineup,) = report["lineups"]
    assert set(lineup["starters"]) == {101, 103}


def teams_by_week(report: dict[str, Any], player_id: int) -> dict[int, int]:
    return {
        row["week"]: row["team_id"]
        for row in report["players"]
        if row["player_id"] == player_id
    }


@pytest.mark.usefixtures("configured")
def test_a_trade_moves_both_sides_together_from_the_week_it_lands() -> None:
    """Player 101's game kicked off an hour ago, so a day's review outlasts it
    and the trade waits for the week's end."""
    traded = [{"player_id": 101, "team_id": 2}, {"player_id": 201, "team_id": 1}]

    report = call(
        trades=[{"moves": traded}],
        detail=["players"],
        team_ids=[TEAM_ID, OTHER_TEAM_ID],
        weeks=[PERIOD, PERIOD + 1],
    )

    assert teams_by_week(report, 101) == {PERIOD: TEAM_ID, PERIOD + 1: OTHER_TEAM_ID}
    assert teams_by_week(report, 201) == {PERIOD: OTHER_TEAM_ID, PERIOD + 1: TEAM_ID}


def under_review(transaction_id: str) -> dict[str, Any]:
    """Players 102 and 202 swapped, accepted and due to process within the
    hour, before either's game."""
    now = datetime.now(UTC)
    return {
        "id": transaction_id,
        "teamId": TEAM_ID,
        "memberId": league_fixture.SWID,
        "type": "TRADE_ACCEPT",
        "status": "PENDING",
        "executionType": "EXECUTE",
        "scoringPeriodId": PERIOD,
        "bidAmount": 0,
        "isLeagueManager": False,
        "proposedDate": league_fixture._epoch_millis(now - timedelta(days=1)),
        "acceptedDate": league_fixture._epoch_millis(now - timedelta(hours=23)),
        "processDate": league_fixture._epoch_millis(now + timedelta(hours=1)),
        "items": [
            {
                "playerId": player_id,
                "type": "TRADE",
                "fromTeamId": from_team,
                "toTeamId": to_team,
                "fromLineupSlotId": league_fixture.BENCH,
                "toLineupSlotId": -1,
            }
            for player_id, from_team, to_team in (
                (102, TEAM_ID, OTHER_TEAM_ID),
                (202, OTHER_TEAM_ID, TEAM_ID),
            )
        ],
    }


@pytest.mark.usefixtures("configured")
def test_a_trade_under_review_plays_out_unless_set_vetoed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(league_fixture, "PENDING", [under_review("t1")])

    played = call(detail=["players"], team_ids=[TEAM_ID, OTHER_TEAM_ID])
    vetoed = call(
        vetoed=["t1"],
        against={},
        detail=["players"],
        team_ids=[TEAM_ID, OTHER_TEAM_ID],
    )

    assert teams_by_week(played, 102) == {PERIOD: OTHER_TEAM_ID}
    assert teams_by_week(vetoed, 102) == {PERIOD: TEAM_ID}
    assert teams_by_week(vetoed["against"], 102) == {PERIOD: OTHER_TEAM_ID}
    assert vetoed["teams"][0]["title"]["change"] != 0.0


@pytest.mark.usefixtures("configured")
def test_a_team_s_path_is_who_it_meets_in_each_playoff_round() -> None:
    report = call(detail=["paths"])

    teams = {row["team_id"]: row for row in report["teams"]}
    (path,) = report["paths"]
    assert (path["team_id"], path["matchup_period"]) == (TEAM_ID, FINAL)
    (opponent,) = path["opponents"]
    assert opponent["team_id"] == OTHER_TEAM_ID
    assert opponent["met"]["chance"] == 1.0
    # Two teams always meet in the final, so beating him there is the title.
    assert opponent["beaten"] == teams[TEAM_ID]["title"]


@pytest.mark.usefixtures("configured")
def test_a_run_compared_against_another_gives_each_chance_its_change() -> None:
    report = call(
        matchups=[{"team_id": TEAM_ID, "matchup_period": FINAL, "win_chance": 1.0}],
        against={},
        detail=["season"],
    )

    title = report["teams"][0]["title"]
    then = report["against"]["teams"][0]["title"]["chance"]
    assert (title["chance"], title["change"]) == (1.0, pytest.approx(1.0 - then))
    assert title["change_error"] > 0
    assert report["against"]["against"] is None
    (season,) = report["season"]
    assert {"change", "change_error"} <= season["finish"][0].keys()
    assert {"change", "change_error"} <= season["expected_points"].keys()


@pytest.mark.usefixtures("configured")
def test_a_run_compared_with_itself_changes_nothing() -> None:
    report = call(against={}, team_ids=[TEAM_ID, OTHER_TEAM_ID], detail=["paths"])

    for row in report["teams"]:
        assert (row["title"]["change"], row["title"]["change_error"]) == (0.0, 0.0)
    for path in report["paths"]:
        for opponent in path["opponents"]:
            assert opponent["beaten"]["change"] == 0.0


@pytest.mark.usefixtures("configured")
def test_a_pickup_set_in_the_run_compared_against_is_read_for_it() -> None:
    report = call(
        against={
            "rosters": [
                {"player_id": 101, "team_id": None, "weeks": [5]},
                {"player_id": 300, "team_id": TEAM_ID, "weeks": [5]},
            ]
        },
        detail=["lineups"],
        weeks=[5],
    )

    (this,) = report["lineups"]
    (then,) = report["against"]["lineups"]
    assert 101 in this["starters"]
    assert {300} <= set(then["starters"]) - {101}


@pytest.mark.usefixtures("configured")
def test_a_value_left_out_of_against_reads_as_nothing_set() -> None:
    report = call(against={"rosters": None})

    assert report["teams"][0]["title"]["change"] == 0.0


@pytest.mark.usefixtures("configured")
def test_any_number_of_runs_from_one_is_played() -> None:
    assert call(runs=1)["runs"] == 1
    assert call(runs=20_001)["runs"] == 20_001


@pytest.mark.usefixtures("configured")
def test_a_call_that_would_run_out_of_time_stops_early_saying_how_far_it_got(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fantasy_tools_mcp, "MODEL_SECONDS", -1.0)

    comparison: dict[str, object] | None
    for comparison in (None, {}):
        pending = call(runs=500, against=comparison)
        assert pending["runs"] == 0
        assert pending["progress"]["continuing"]
        assert pending["progress"]["target"] == 500
        assert all(team["title"] is None for team in pending["teams"])
        assert season_runner.work(deadline=0)
        partial = call(runs=500, against=comparison)
        assert partial["runs"] == 1
        assert partial["progress"]["snapshot"] == pending["progress"]["snapshot"]
        while season_runner.work():
            pass
        done = call(runs=500, against=comparison)
        assert done["runs"] == 500
        assert not done["progress"]["continuing"]


@pytest.mark.usefixtures("configured")
def test_one_seed_and_run_count_give_the_same_answer() -> None:
    assert call(runs=500, seed=4) == call(runs=500, seed=4)


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize(
    ("arguments", "said"),
    [
        ({"projections": [{"player_id": 999, "points": 9.0}]}, "player 999 is on no"),
        ({"detail": ["players"], "weeks": [3]}, "week 3 is not one the model"),
        ({"team_ids": [7]}, "team 7 is not in this league"),
        ({"rosters": [{"player_id": 300, "team_id": 7}]}, "team 7 is not in this"),
        ({"rosters": [{"player_id": 101}]}, "Field required"),
        ({"lineups": [{"team_id": 7}]}, "team 7 is not in this league"),
        ({"vetoed": ["nope"]}, "no trade under review is nope"),
        (
            {"against": {"vetoed": ["nope"]}},
            "in `against`: no trade under review is nope",
        ),
        (
            {"trades": [{"moves": [{"player_id": 999, "team_id": 2}]}]},
            "player 999 is on no roster as read, and a trade moves only",
        ),
        ({"trades": [{"moves": []}]}, "at least 1 item"),
        (
            {
                "trades": [
                    {
                        "moves": [
                            {"player_id": 102, "team_id": 2},
                            {"player_id": 102, "team_id": 1},
                        ]
                    }
                ]
            },
            "is set more than once",
        ),
        ({"against": {"roster": []}}, "unexpected_keyword_argument"),
        (
            {"against": {"lineups": [{"team_id": 7}]}},
            "in `against`: team 7 is not in this league",
        ),
        (
            {"matchups": [{"team_id": TEAM_ID, "matchup_period": 9, "win_chance": 1}]},
            "no matchup still to be played",
        ),
        (
            {
                "statuses": [
                    {"player_id": 101, "plays": False, "weeks": [5]},
                    {"player_id": 101, "plays": True, "weeks": [5]},
                ]
            },
            "is set more than once",
        ),
        (
            {
                "matchups": [
                    {"team_id": TEAM_ID, "matchup_period": PERIOD, "win_chance": 2}
                ]
            },
            "less than or equal to 1",
        ),
        (
            {"statuses": [{"player_id": 101, "plays": False, "weeks": []}]},
            "at least 1 item",
        ),
        (
            {"projections": [{"player_id": 103, "points": 30.0, "week": 5}]},
            "Unexpected keyword argument",
        ),
        (
            {"matchups": [{"team_id": 99, "matchup_period": FINAL, "win_chance": 1}]},
            "team 99 is not in this league",
        ),
        (
            {
                "matchups": [
                    {"team_id": TEAM_ID, "matchup_period": FINAL, "win_chance": 1}
                ],
                "through": "games",
            },
            "matchup period 15 is in the playoffs",
        ),
    ],
)
def test_a_question_the_model_cannot_answer_is_refused_saying_why(
    arguments: dict[str, Any], said: str
) -> None:
    assert said in refusal(**arguments)


@pytest.mark.usefixtures("configured")
def test_a_result_past_what_one_call_returns_is_refused_before_it_is_played(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unplayed(*_: Any, **__: Any) -> Any:
        raise AssertionError("the seasons were played before the refusal")

    monkeypatch.setattr(fantasy_tools_mcp, "MAX_RESULT_CHARACTERS", 2_000)
    monkeypatch.setattr(season_runner, "submit", unplayed)

    assert "the result runs to" in refusal(detail=["players"])
    assert "the result runs to" in refusal(detail=["players"], against={})


def test_a_chance_is_shown_as_finely_as_its_error_and_never_as_certain() -> None:
    """1,999 runs of 2,000 rounds to 1.0 at three places."""
    assert fantasy_tools_mcp._chance(1_999 / 2_000, 2_000) == fantasy_tools_mcp.Chance(
        chance=0.9995, error=0.0005
    )
    assert fantasy_tools_mcp._chance(1 / 20_000, 20_000) == fantasy_tools_mcp.Chance(
        chance=0.00005, error=0.00005
    )


def changed(
    share: float, then: float, error: float, runs: int
) -> fantasy_tools_mcp.ChangedChance:
    shown = fantasy_tools_mcp._figure(share, then, error, runs, compared=True)
    assert isinstance(shown, fantasy_tools_mcp.ChangedChance)
    return shown


def test_a_change_is_shown_as_finely_as_its_error_and_never_as_none_or_a_flip() -> None:
    fine = changed(0.4663, 0.4652, 0.000033, 1_000_000)
    assert (fine.change, fine.change_error) == (0.0011, 0.000033)
    assert changed(1_999 / 2_000, 0.0, 0.0005, 2_000).change == 0.9995
    assert changed(1.0, 0.0, 0.0, 2_000).change == 1.0
    assert changed(0.46601, 0.466, 0.01, 2_000).change == 0.001
    assert math.copysign(1.0, changed(0.5, 0.5, 0.0, 2_000).change) == 1.0


MONDAY = datetime(2026, 12, 14, 18, tzinfo=UTC)


def keep(as_of: datetime, playoffs: float, *, model: str = "a1b2c3d4e5f6") -> None:
    """A run the reference kept, giving this team `playoffs` and the other the
    rest."""
    with closing(open_model_runs()) as runs:
        runs.record(
            season=SEASON,
            league_id=LEAGUE_ID,
            as_of=as_of,
            model=model,
            odds=SeasonOdds(
                runs=2_000,
                seed=0,
                teams=(
                    TeamOdds(TEAM_ID, playoffs, 0.0, playoffs / 2),
                    TeamOdds(OTHER_TEAM_ID, 1 - playoffs, 0.0, 1 - playoffs / 2),
                ),
            ),
        )


@pytest.mark.usefixtures("configured")
def test_a_run_now_names_the_version_of_the_model_that_played_it() -> None:
    assert call()["model"] == model_version()


@pytest.mark.usefixtures("configured")
def test_as_of_a_time_every_team_gets_the_odds_kept_for_the_league_then() -> None:
    keep(MONDAY, 0.5)
    keep(MONDAY + timedelta(hours=2), 0.75, model="f6e5d4c3b2a1")

    report = call(as_of=(MONDAY + timedelta(hours=1)).isoformat())

    assert (report["runs"], report["seed"], report["model"]) == (
        2_000,
        0,
        "a1b2c3d4e5f6",
    )
    assert datetime.fromisoformat(report["as_of"]) == MONDAY
    teams = {row["team_id"]: row for row in report["teams"]}
    assert teams[TEAM_ID]["playoffs"] == {"chance": 0.5, "error": 0.011}
    assert teams[OTHER_TEAM_ID]["playoffs"]["chance"] == 0.5
    assert teams[TEAM_ID]["name"]


@pytest.mark.usefixtures("configured")
def test_since_a_time_each_kept_run_follows_the_one_in_force_then() -> None:
    for hour, playoffs in ((0, 0.5), (2, 0.75), (4, 0.9)):
        keep(MONDAY + timedelta(hours=hour), playoffs)

    report = call(
        since=(MONDAY + timedelta(hours=1)).isoformat(),
        as_of=(MONDAY + timedelta(hours=3)).isoformat(),
    )

    assert [
        (datetime.fromisoformat(run["as_of"]), [row["team_id"] for row in run["teams"]])
        for run in report["kept"]
    ] == [(MONDAY, [TEAM_ID]), (MONDAY + timedelta(hours=2), [TEAM_ID])]
    assert [run["teams"][0]["playoffs"]["chance"] for run in report["kept"]] == [
        0.5,
        0.75,
    ]


@pytest.mark.usefixtures("configured")
def test_a_time_before_any_run_was_kept_is_answered_with_none_kept() -> None:
    keep(MONDAY, 0.5)

    assert "no run of the season model was kept" in refusal(
        as_of=(MONDAY - timedelta(days=1)).isoformat()
    )


@pytest.mark.usefixtures("configured")
def test_a_value_set_beside_as_of_is_refused_since_a_kept_run_holds_none() -> None:
    keep(MONDAY, 0.5)

    refused = refusal(
        as_of=MONDAY.isoformat(),
        statuses=[{"player_id": 101, "plays": False}],
    )

    assert "`statuses` cannot be given with `as_of` or `since`" in refused


@pytest.mark.usefixtures("configured")
def test_a_run_kept_for_another_team_s_change_is_left_out_of_yours() -> None:
    keep(MONDAY, 0.5)
    with closing(open_model_runs()) as runs:
        runs.record(
            season=SEASON,
            league_id=LEAGUE_ID,
            as_of=MONDAY + timedelta(hours=1),
            model="a1b2c3d4e5f6",
            odds=SeasonOdds(
                runs=2_000,
                seed=0,
                teams=(
                    TeamOdds(TEAM_ID, 0.5, 0.0, 0.25),
                    TeamOdds(OTHER_TEAM_ID, 0.5, 0.0, 0.5),
                ),
            ),
        )
    keep(MONDAY + timedelta(hours=2), 0.75)

    report = call(since=MONDAY.isoformat())

    assert [datetime.fromisoformat(run["as_of"]) for run in report["kept"]] == [
        MONDAY,
        MONDAY + timedelta(hours=2),
    ]


def test_what_was_kept_answers_while_espn_does_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    league_fixture.install(tmp_path, monkeypatch)
    keep(MONDAY, 0.5)

    def refused() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1),
            transport=httpx.MockTransport(lambda request: httpx.Response(503)),
            telemetry=lambda record: None,
        )

    result = anyio.run(
        build_server(refused, games_feed()).call_tool,
        TOOL,
        {"as_of": MONDAY.isoformat()},
    )

    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    teams = result.structured_content["teams"]
    assert [(row["team_id"], row["name"]) for row in teams] == [
        (TEAM_ID, f"team {TEAM_ID}"),
        (OTHER_TEAM_ID, f"team {OTHER_TEAM_ID}"),
    ]


NOW = datetime.now(UTC)
EARLIER = NOW - timedelta(minutes=20)
STAGES = ["players", "lineups", "games", "season", "paths"]


@pytest.mark.usefixtures("configured")
def test_the_league_as_recorded_plays_out_as_the_same_league_read_live() -> None:
    league_fixture.record(EARLIER)
    both = [TEAM_ID, OTHER_TEAM_ID]

    # Player 302 is on no roster, so his later weeks are read from the history
    # only because the run brings him in.
    for asked in ({}, {"rosters": [{"player_id": 302, "team_id": TEAM_ID}]}):
        live = call(detail=STAGES, team_ids=both, **asked)
        recorded = call(
            detail=STAGES, team_ids=both, league_as_of=NOW.isoformat(), **asked
        )

        read_at = recorded.pop("league_as_of")
        assert datetime.fromisoformat(read_at) == EARLIER
        assert live.pop("league_as_of") is None
        assert recorded.pop("progress")["snapshot"] != live.pop("progress")["snapshot"]
        for report in (live, recorded):
            report["players"].sort(key=lambda row: (row["week"], row["player_id"]))
        assert recorded == live


@pytest.mark.usefixtures("configured")
def test_a_past_run_knows_nothing_recorded_after_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    league_fixture.record(EARLIER)
    without_back = {
        **league_fixture.ROSTERS,
        TEAM_ID: [
            one for one in league_fixture.ROSTERS[TEAM_ID] if one[1]["id"] != 102
        ],
    }
    monkeypatch.setattr(league_fixture, "ROSTERS", without_back)
    league_fixture.record(EARLIER + timedelta(minutes=10))

    def starters(**asked: Any) -> set[int]:
        (row,) = call(detail=["lineups"], **asked)["lineups"]
        return set(row["starters"])

    before = (EARLIER + timedelta(minutes=5)).isoformat()
    assert 102 in starters(league_as_of=before)
    assert 102 not in starters(league_as_of=NOW.isoformat())


@pytest.mark.usefixtures("configured")
def test_a_run_now_is_compared_with_the_league_as_it_stood() -> None:
    league_fixture.record(EARLIER)

    report = call(
        projections=[{"player_id": 102, "points": 40.0}],
        against={"league_as_of": NOW.isoformat()},
    )

    assert report["league_as_of"] is None
    assert datetime.fromisoformat(report["against"]["league_as_of"]) == EARLIER
    mine = next(row for row in report["teams"] if row["team_id"] == TEAM_ID)
    assert mine["title"]["change"] > 0


@pytest.mark.usefixtures("configured")
def test_rosters_from_before_locks_were_recorded_still_play_out() -> None:
    league_fixture.record(EARLIER, locks=False)

    assert call(league_as_of=NOW.isoformat())["teams"] == call()["teams"]


@pytest.mark.usefixtures("configured")
def test_a_time_before_something_needed_was_recorded_is_refused_with_its_start() -> (
    None
):
    league_fixture.record(EARLIER, nfl=False)
    league_fixture.record(EARLIER + timedelta(minutes=10))
    starts = f"{EARLIER + timedelta(minutes=10):%Y-%m-%dT%H:%M:%SZ}"

    refused = refusal(league_as_of=(EARLIER + timedelta(minutes=5)).isoformat())
    assert "had not kept the NFL's games" in refused and starts in refused
    assert "had not kept the league's settings" in refusal(
        league_as_of=(EARLIER - timedelta(days=1)).isoformat()
    )
    assert "is yet to come" in refusal(
        league_as_of=(NOW + timedelta(days=1)).isoformat()
    )


@pytest.mark.usefixtures("configured")
def test_a_past_run_is_as_old_as_the_oldest_read_it_was_played_from() -> None:
    league_fixture.record(EARLIER)
    with closing(open_history()) as history:
        history.record_attempt(
            source=LEAGUE,
            started_at=NOW.timestamp(),
            finished_at=NOW.timestamp(),
            outcome="failed",
            season=SEASON,
            scope={
                "league_id": LEAGUE_ID,
                "scoring_period": PERIOD,
                "failed": {ROSTERS: "transport"},
            },
        )

    read_at = call(league_as_of=NOW.isoformat())["league_as_of"]
    assert datetime.fromisoformat(read_at) == EARLIER


@pytest.mark.usefixtures("configured")
def test_a_finished_game_counts_as_played_before_results_were_recorded() -> None:
    """Read as missed, it would keep a player in doubt out for longer."""
    league_fixture.record(EARLIER)
    with closing(open_history()) as history:
        # The first results kept can lack the older weeks a later read brings.
        for week in (PERIOD, PERIOD - 1, PERIOD - 2):
            history.record_attempt(
                source=TEMPLATE,
                started_at=NOW.timestamp(),
                finished_at=NOW.timestamp(),
                outcome="read",
                season=SEASON,
                scope={"scoring_period": PERIOD},
                facts=[Fact("results", (SEASON, 102, week), ('{"24": 9.0}',))],
            )
        standing = fantasy_tools_mcp._recorded_standing(
            history, Installation(SEASON, LEAGUE_ID, TEAM_ID), EARLIER
        )

    (player,) = (
        entry.player
        for roster in standing.rosters
        for entry in roster.entries
        if entry.player.player_id == 102
    )
    results = player.recent_results(season=SEASON, scoring_period=PERIOD)
    assert [one.surface.scoring_period for one in results] == [PERIOD - 1, PERIOD - 2]
    # The week in play had not finished, so its result was not known then.
    assert player.weekly_result(season=SEASON, scoring_period=PERIOD) is None


@pytest.mark.usefixtures("configured")
def test_a_refresh_records_all_three_reads_and_leaves_the_past_pinned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fantasy_state import MATCHUPS, Reading

    league_fixture.record(EARLIER)
    at = NOW.isoformat()
    past = call(league_as_of=at)
    seen = []

    def current(source: str, scope: dict[str, int]) -> Any:
        async def read(*_: object) -> Reading:
            seen.append(source)
            return Reading(season=SEASON, scope=scope, entries=0, facts=())

        return read

    monkeypatch.setattr(
        fantasy_tools_mcp,
        "read_template",
        current(TEMPLATE, {"scoring_period": PERIOD}),
    )
    monkeypatch.setattr(
        fantasy_tools_mcp,
        "read_bound_league",
        current(LEAGUE, {"league_id": LEAGUE_ID, "scoring_period": PERIOD}),
    )
    monkeypatch.setattr(
        fantasy_tools_mcp,
        "read_bound_matchups",
        current(MATCHUPS, {"league_id": LEAGUE_ID, "matchup_period": PERIOD}),
    )
    refreshed = call(refresh=True, against={"league_as_of": at})
    assert seen == [TEMPLATE, LEAGUE, MATCHUPS]
    assert datetime.fromisoformat(refreshed["league_as_of"]) > NOW
    assert refreshed["against"]["teams"] == past["teams"]
    assert refreshed["against"]["league_as_of"] == past["league_as_of"]
    assert call(refresh=True, league_as_of=at) == past
    assert len(seen) == 3
