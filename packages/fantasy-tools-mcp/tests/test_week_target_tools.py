"""Who to roster for the week, answered from the wrong pool, reads exactly like
the answer.

What the engine's suite cannot see is which league facts reached it: the pool
token that calls a free agent `ONTEAM`, the waiver run a player on waivers
clears at, the kickoff that has already locked a seat or a free agent, and the
designation that holds a player out. Each of those, dropped or swapped,
answers with a lineup that looks ordinary.
"""

import json
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import anyio
import league_fixture
import pytest
from fantasy_state import EASTERN, INJURY_REPORT, Fact, open_history_store
from fantasy_tools_mcp import (
    _final_report_out,
    _first_report_out,
    _reset_done,
    build_server,
)
from league_fixture import (
    EARLY_TEAM,
    LATE_TEAM,
    PERIOD,
    SEASON,
    connection,
    install,
    player,
)
from mcp.types import CallToolResult

LOCKED_QUARTERBACK, RUNNER, FLEX_RUNNER, BENCH_RUNNER = 101, 102, 103, 104
RIVAL_RECEIVER = 204
UPGRADE, PLAYED_RECEIVER, LATE_RECEIVER, SECOND_UPGRADE = 400, 401, 402, 403
WEEKS = 17
"""What the fixture's season figures are spread over, so a week is a
seventeenth of one."""

CLEARS = datetime(2026, 10, 21, 9, 0, tzinfo=UTC)


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def offer(monkeypatch: pytest.MonkeyPatch, *entries: dict[str, Any]) -> None:
    monkeypatch.setattr(
        league_fixture, "EVERY_ENTRY", [*league_fixture.EVERY_ENTRY, *entries]
    )


@pytest.fixture
def upgrade_available(monkeypatch: pytest.MonkeyPatch) -> None:
    """A runner nobody holds, worth more than anybody the roster starts."""
    offer(
        monkeypatch,
        player(UPGRADE, "RB", team_id=0, pro_team_id=LATE_TEAM, season_points=400.0),
    )


@pytest.fixture
def upgrade_on_waivers(monkeypatch: pytest.MonkeyPatch) -> None:
    """The same runner, waiting for a waiver run to clear."""
    entry = player(UPGRADE, "RB", team_id=0, pro_team_id=LATE_TEAM, season_points=400.0)
    offer(
        monkeypatch,
        entry
        | {"status": "WAIVERS", "waiverProcessDate": int(CLEARS.timestamp() * 1000)},
    )


def call(tool: str, **arguments: Any) -> Any:
    result = anyio.run(build_server(connection()).call_tool, tool, arguments)
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def seats(targets: dict[str, Any]) -> dict[int, Any]:
    return {seat["player_id"]: seat for seat in targets["lineup"]}


def target(targets: dict[str, Any], player_id: int) -> Any:
    return next(row for row in targets["targets"] if row["player_id"] == player_id)


def designate(monkeypatch: pytest.MonkeyPatch, player_id: int, status: str) -> None:
    for entry in league_fixture.EVERY_ENTRY:
        if entry["id"] == player_id:
            monkeypatch.setitem(entry["player"], "injuryStatus", status)


@pytest.mark.usefixtures("configured", "upgrade_available")
def test_a_runner_nobody_holds_enters_the_lineup_as_a_target() -> None:
    # The league-scoped bodies call him `ONTEAM` like every rostered player,
    # so a pool read off that token would never offer him at all.
    targets = call("fantasy_find_week_targets")

    assert targets["scoring_period"] == PERIOD
    assert seats(targets)[UPGRADE]["held_by"] == "free agent"
    assert seats(targets)[UPGRADE]["projection"] == pytest.approx(400 / WEEKS)
    upgrade = target(targets, UPGRADE)
    assert upgrade["adds"] == pytest.approx((400 - 150) / WEEKS)
    assert upgrade["clears_at"] is None
    assert targets["targets"][0]["player_id"] == UPGRADE


@pytest.mark.usefixtures("configured", "upgrade_available")
def test_the_roster_alone_is_reported_beside_the_lineup_the_wire_makes() -> None:
    targets = call("fantasy_find_week_targets")

    assert targets["total_points"] == pytest.approx((300 + 400 + 200) / WEEKS)
    assert targets["roster_only_points"] == pytest.approx((300 + 200 + 150) / WEEKS)


@pytest.mark.usefixtures("configured")
def test_a_seat_whose_game_has_started_is_left_out_but_counted() -> None:
    targets = call("fantasy_find_week_targets")

    assert LOCKED_QUARTERBACK not in seats(targets)
    assert targets["total_points"] == pytest.approx((300 + 200 + 150) / WEEKS)


@pytest.mark.usefixtures("configured", "upgrade_available")
def test_a_target_names_who_to_fall_back_on_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    offer(
        monkeypatch,
        player(
            SECOND_UPGRADE, "RB", team_id=0, pro_team_id=LATE_TEAM, season_points=175.0
        ),
    )

    fallbacks = target(call("fantasy_find_week_targets"), UPGRADE)["fallbacks"]

    # The second upgrade takes the flex only once the first is gone, and
    # without either the flex runner already on the roster starts, ending the
    # chain.
    assert [(f["player_id"], f["held_by"]) for f in fallbacks] == [
        (SECOND_UPGRADE, "free agent"),
        (FLEX_RUNNER, "yours"),
    ]
    assert fallbacks[0]["total_points"] == pytest.approx((300 + 200 + 175) / WEEKS)
    assert fallbacks[1]["total_points"] == pytest.approx((300 + 200 + 150) / WEEKS)


def withdraw(monkeypatch: pytest.MonkeyPatch, player_id: int) -> None:
    """ESPN stops projecting him for the week, keeping his season figure."""
    for entry in league_fixture.EVERY_ENTRY:
        if entry["id"] == player_id:
            season = [
                line for line in entry["player"]["stats"] if not line["statSplitTypeId"]
            ]
            monkeypatch.setitem(entry["player"], "stats", season)


def kick_off_in(monkeypatch: pytest.MonkeyPatch, delay: timedelta) -> None:
    """Moves the late club's game, which decides which reports are out."""
    monkeypatch.setattr(league_fixture, "AHEAD", datetime.now(UTC) + delay)


def report_practice(
    tmp_path: Path, player_id: int, practice: str, reason: str, game: str
) -> None:
    """The late club files his last practice on the week's report, as the
    recorder keeps it; only the final filing carries a game status."""
    filing = {
        f"player-{player_id}": [f"Player {player_id}", "RB", reason, practice, game]
    }
    with closing(open_history_store(tmp_path / "history.sqlite3")) as history:
        now = datetime.now(UTC).timestamp()
        history.record_attempt(
            source=INJURY_REPORT,
            started_at=now,
            finished_at=now,
            outcome="read",
            season=SEASON,
            facts=[
                Fact("injury_reports", (SEASON, PERIOD, "DET"), (json.dumps(filing),))
            ],
        )


@pytest.mark.usefixtures("configured")
def test_a_questionable_starter_counts_and_is_listed_in_doubt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Far enough ahead that no practice report is out.
    kick_off_in(monkeypatch, timedelta(days=6))
    designate(monkeypatch, RUNNER, "QUESTIONABLE")

    targets = call("fantasy_find_week_targets")

    (doubt,) = targets["doubts"]
    # His club has no game before this one, so he missed nothing.
    assert doubt["player_id"] == RUNNER
    assert doubt["chance"] == pytest.approx(0.4)
    assert doubt["basis"].startswith("questionable, played his club's last game")
    assert doubt["in_lineup"]
    assert RUNNER in seats(targets)


@pytest.mark.parametrize(
    ("practice", "reason", "game", "chance"),
    [
        ("Did Not Participate In Practice", "Hamstring", "Questionable", 0.5),
        ("Did Not Participate In Practice", "Illness", "Questionable", 0.18),
        ("Did Not Participate In Practice", "Hamstring, Illness", "Questionable", 0.5),
        ("Limited Participation in Practice", "Hamstring", "Questionable", 0.16),
        ("Full Participation in Practice", "Hamstring", "Questionable", 0.05),
        # The final filing has not been kept yet, so the line is midweek's.
        ("Did Not Participate In Practice", "Hamstring", "", 0.21),
    ],
)
@pytest.mark.usefixtures("configured")
def test_a_questionable_starters_last_practice_on_the_final_report_sets_his_chance(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    practice: str,
    reason: str,
    game: str,
    chance: float,
) -> None:
    kick_off_in(monkeypatch, timedelta(hours=3))
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    report_practice(tmp_path, RUNNER, practice, reason, game)

    (doubt,) = call("fantasy_find_week_targets")["doubts"]

    assert doubt["player_id"] == RUNNER
    assert doubt["chance"] == pytest.approx(chance)
    assert doubt["basis"].startswith(
        "questionable, played his club's last game, after the final report"
    )


@pytest.mark.usefixtures("configured")
def test_with_no_report_recorded_the_final_report_rate_stands_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kick_off_in(monkeypatch, timedelta(hours=3))
    designate(monkeypatch, RUNNER, "QUESTIONABLE")

    (doubt,) = call("fantasy_find_week_targets")["doubts"]

    assert doubt["chance"] == pytest.approx(0.21)


@pytest.mark.usefixtures("configured")
def test_a_starter_whose_line_espn_withdrew_is_listed_in_doubt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    withdraw(monkeypatch, RUNNER)

    targets = call("fantasy_find_week_targets")

    (doubt,) = targets["doubts"]
    assert doubt["player_id"] == RUNNER
    assert doubt["chance"] == pytest.approx(0.76)
    assert not doubt["in_lineup"]
    assert "ESPN projects nothing for him" in doubt["basis"]
    assert RUNNER not in seats(targets)


@pytest.mark.usefixtures("configured")
def test_a_bye_since_a_missed_game_lowers_the_chance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    played_before = league_fixture.nfl_body

    def two_weeks_back() -> dict[str, Any]:
        """The late club last played two weeks back, without him."""
        body = played_before()
        for club in body["settings"]["proTeams"]:
            if club["id"] == LATE_TEAM:
                club["proGamesByScoringPeriod"][str(PERIOD - 2)] = [
                    {
                        "id": 3,
                        "scoringPeriodId": PERIOD - 2,
                        "homeProTeamId": LATE_TEAM,
                        "awayProTeamId": 99,
                        "date": int(
                            (datetime.now(UTC) - timedelta(days=12)).timestamp() * 1000
                        ),
                        "startTimeTBD": False,
                        "validForLocking": True,
                    }
                ]
        return body

    monkeypatch.setattr(league_fixture, "nfl_body", two_weeks_back)
    # Far enough ahead that no practice report is out.
    kick_off_in(monkeypatch, timedelta(days=6))
    designate(monkeypatch, RUNNER, "QUESTIONABLE")

    # Every one of the club's players missed that game, so the others are in
    # doubt too, untagged.
    doubts = call("fantasy_find_week_targets")["doubts"]
    doubt = next(doubt for doubt in doubts if doubt["player_id"] == RUNNER)

    assert doubt["chance"] == pytest.approx(0.2)
    assert doubt["basis"].startswith("questionable, missed his club's last game")
    assert "after a bye" in doubt["basis"]


@pytest.mark.usefixtures("configured")
def test_a_doubtful_starter_is_held_out_and_listed_as_one_who_would_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    designate(monkeypatch, RUNNER, "DOUBTFUL")

    targets = call("fantasy_find_week_targets")

    (doubt,) = targets["doubts"]
    assert doubt["player_id"] == RUNNER
    assert doubt["chance"] >= 0.5
    assert not doubt["in_lineup"]
    assert RUNNER not in seats(targets)
    assert BENCH_RUNNER in seats(targets)


@pytest.mark.usefixtures("configured")
def test_a_player_whose_game_has_started_is_no_doubt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    designate(monkeypatch, LOCKED_QUARTERBACK, "QUESTIONABLE")

    assert call("fantasy_find_week_targets")["doubts"] == []


@pytest.mark.usefixtures("configured", "upgrade_on_waivers")
def test_a_player_on_waivers_says_when_he_clears() -> None:
    targets = call("fantasy_find_week_targets")

    upgrade = target(targets, UPGRADE)
    assert upgrade["held_by"] == "waivers"
    assert datetime.fromisoformat(upgrade["clears_at"]) == CLEARS
    assert seats(targets)[UPGRADE]["held_by"] == "waivers"


@pytest.mark.usefixtures("configured")
def test_a_free_agent_whose_game_has_started_crowds_out_nobody(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The flex is the only seat a receiver fills, so one receiver nobody holds
    # is kept for it. Kept for his projection, the one who has already played
    # takes that place and the one who can still be added never reaches the
    # search.
    offer(
        monkeypatch,
        player(
            PLAYED_RECEIVER,
            "WR",
            team_id=0,
            pro_team_id=EARLY_TEAM,
            season_points=500.0,
        ),
        player(
            LATE_RECEIVER, "WR", team_id=0, pro_team_id=LATE_TEAM, season_points=300.0
        ),
    )

    targets = call("fantasy_find_week_targets")

    assert PLAYED_RECEIVER not in seats(targets)
    assert seats(targets)[LATE_RECEIVER]["slot"] == "FLEX"


@pytest.mark.parametrize(
    ("kickoff", "filed"),
    [
        # Thursday night: filed Wednesday afternoon.
        (
            datetime(2026, 10, 22, 20, 15, tzinfo=EASTERN),
            datetime(2026, 10, 21, 16, 0, tzinfo=EASTERN),
        ),
        # Sunday: filed Friday.
        (
            datetime(2026, 10, 25, 13, 0, tzinfo=EASTERN),
            datetime(2026, 10, 23, 16, 0, tzinfo=EASTERN),
        ),
        # Monday night: filed Saturday.
        (
            datetime(2026, 10, 26, 20, 15, tzinfo=EASTERN),
            datetime(2026, 10, 24, 16, 0, tzinfo=EASTERN),
        ),
    ],
)
def test_the_final_report_lands_a_day_before_thursday_and_two_before_others(
    kickoff: datetime, filed: datetime
) -> None:
    assert not _final_report_out(kickoff, now=filed - timedelta(minutes=1))
    assert _final_report_out(kickoff, now=filed)


@pytest.mark.parametrize(
    ("kickoff", "filed"),
    [
        # Thursday night: filed Monday afternoon.
        (
            datetime(2026, 10, 22, 20, 15, tzinfo=EASTERN),
            datetime(2026, 10, 19, 16, 0, tzinfo=EASTERN),
        ),
        # Sunday: filed Wednesday.
        (
            datetime(2026, 10, 25, 13, 0, tzinfo=EASTERN),
            datetime(2026, 10, 21, 16, 0, tzinfo=EASTERN),
        ),
        # Monday night: filed Thursday.
        (
            datetime(2026, 10, 26, 20, 15, tzinfo=EASTERN),
            datetime(2026, 10, 22, 16, 0, tzinfo=EASTERN),
        ),
    ],
)
def test_the_first_practice_report_lands_two_days_before_the_final_one(
    kickoff: datetime, filed: datetime
) -> None:
    assert not _first_report_out(kickoff, now=filed - timedelta(minutes=1))
    assert _first_report_out(kickoff, now=filed)


def test_espns_reset_has_landed_by_tuesday_late_morning_of_the_games_week() -> None:
    monday_night = datetime(2026, 10, 26, 20, 15, tzinfo=EASTERN)
    tuesday = datetime(2026, 10, 20, 11, 0, tzinfo=EASTERN)

    assert not _reset_done(monday_night, now=tuesday - timedelta(minutes=1))
    assert _reset_done(monday_night, now=tuesday)
