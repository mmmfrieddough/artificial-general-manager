"""Who to roster for the week, answered from the wrong pool, reads exactly like
the answer.

What the engine's suite cannot see is which league facts reached it: the pool
token that calls a free agent `ONTEAM`, the waiver run a player on waivers
clears at, the kickoff that has already locked a seat or a free agent, and the
designation that holds a player out. Each of those, dropped or swapped,
answers with a lineup that looks ordinary.
"""

import json
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from typing import Any

import anyio
import league_fixture
import pytest
from fantasy_data.playing import _tag_since
from fantasy_state import (
    EASTERN,
    INACTIVES,
    INJURY_LISTINGS,
    INJURY_REPORT,
    TEMPLATE,
    Fact,
    open_history,
)
from fantasy_tools_mcp import build_server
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


def keep(source: str, at: datetime, fact: Fact) -> None:
    """One read the recorder kept, at a moment the test chooses."""
    with closing(open_history()) as history:
        history.record_attempt(
            source=source,
            started_at=at.timestamp(),
            finished_at=at.timestamp(),
            outcome="read",
            season=SEASON,
            facts=[fact],
        )


def file(club: str, at: datetime, *rows: list[str]) -> None:
    """A club files the week's report; only its final filing carries game
    statuses."""
    filing = {row[0].lower().replace(" ", "-"): row for row in rows}
    keep(
        INJURY_REPORT,
        at,
        Fact("injury_reports", (SEASON, PERIOD, club), (json.dumps(filing),)),
    )


def report(player_id: int, practice: str, reason: str, game: str, at: datetime) -> None:
    file("DET", at, [f"Player {player_id}", "RB", reason, practice, game])


def list_injury(
    player_id: int, injury: str | None, note: str = "", status: str = "Questionable"
) -> None:
    """His entry on ESPN's injury listings, as the recorder kept it."""
    entry = json.dumps({"injury": injury, "note": note, "status": status})
    keep(
        INJURY_LISTINGS,
        datetime.now(UTC),
        Fact("injury_listings", (SEASON, player_id), (entry,)),
    )


def reported_without_him(at: datetime) -> None:
    """His club's first practice report of the week, which does not list him."""
    report(FLEX_RUNNER, "Limited Participation in Practice", "Knee", "", at)


def tag(player_id: int, status: str, at: datetime) -> None:
    """ESPN's tag on him as the recorder saw it change, from none a day before."""
    for seen, shown in ((at - timedelta(days=1), None), (at, status)):
        keep(
            TEMPLATE,
            seen,
            Fact(
                "players",
                (SEASON, player_id),
                (None, LATE_TEAM, 2, "[]", shown, None, None),
            ),
        )


def late_club_last_played(
    monkeypatch: pytest.MonkeyPatch, *, weeks_back: int
) -> datetime:
    """The late club's last game, which every one of its players missed, and
    its kickoff."""
    kickoff = datetime.now(UTC) - timedelta(days=7 * weeks_back - 2)
    played_before = league_fixture.nfl_body

    def with_it() -> dict[str, Any]:
        body = played_before()
        for club in body["settings"]["proTeams"]:
            if club["id"] == LATE_TEAM:
                club["proGamesByScoringPeriod"][str(PERIOD - weeks_back)] = [
                    league_fixture.pro_game(
                        3, LATE_TEAM, kickoff, period=PERIOD - weeks_back
                    )
                ]
        return body

    monkeypatch.setattr(league_fixture, "nfl_body", with_it)
    return kickoff


def played_last_week(monkeypatch: pytest.MonkeyPatch, player_id: int) -> None:
    """The late club's game of last week, five days ago, with a result of his."""
    late_club_last_played(monkeypatch, weeks_back=1)
    for entry in league_fixture.EVERY_ENTRY:
        if entry["id"] == player_id:
            # An actual result, keyed by the game the late club played.
            result = league_fixture.stat(split=1, total=10.0, period=PERIOD - 1) | {
                "statSourceId": 0,
                "externalId": "3",
            }
            monkeypatch.setitem(
                entry["player"], "stats", [*entry["player"]["stats"], result]
            )


def declare_inactive(club: str, *players: tuple[str, str]) -> None:
    """A club's inactive list for the week's game, as the recorder kept it."""
    listing = json.dumps(players)
    keep(
        INACTIVES,
        datetime.now(UTC),
        Fact("inactives", (SEASON, PERIOD, club), (listing,)),
    )


def yesterday_at(hour: int, minute: int = 0) -> datetime:
    """A time of yesterday in Eastern time, which is where a day ends here."""
    day = (datetime.now(UTC) - timedelta(days=1)).astimezone(EASTERN).date()
    return datetime.combine(day, time(hour, minute), tzinfo=EASTERN)


def doubt_of(player_id: int) -> Any:
    doubts = call("fantasy_find_week_targets")["doubts"]
    return next(doubt for doubt in doubts if doubt["player_id"] == player_id)


@pytest.mark.usefixtures("configured")
def test_a_questionable_starter_counts_and_is_listed_in_doubt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")

    targets = call("fantasy_find_week_targets")

    (doubt,) = targets["doubts"]
    # Nothing is recorded, so nothing says when he was tagged, and no report
    # is in.
    assert doubt["player_id"] == RUNNER
    assert doubt["chance"] == pytest.approx(0.2)
    assert doubt["basis"].startswith(
        "questionable, played his club's last game, tagged at a time not "
        "recorded, no final report seen"
    )
    assert doubt["in_lineup"]
    assert RUNNER in seats(targets)


@pytest.mark.parametrize(
    ("tagged_after", "chance"),
    [
        # Tagged the day before his club reported: an injury from the game.
        (timedelta(days=-1), 0.38),
        # Tagged from the practice report, which lists everyone held back.
        (timedelta(minutes=5), 0.14),
        # ESPN takes the report into its tags before NFL.com's page shows it.
        (timedelta(hours=-1, minutes=-40), 0.14),
    ],
)
@pytest.mark.usefixtures("configured")
def test_a_questionable_tag_reads_by_when_espn_set_it(
    monkeypatch: pytest.MonkeyPatch, tagged_after: timedelta, chance: float
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    played_last_week(monkeypatch, RUNNER)
    sunday_game(monkeypatch)
    filed = yesterday_at(17, 36)
    reported_without_him(filed)
    tag(RUNNER, "QUESTIONABLE", filed + tagged_after)

    assert doubt_of(RUNNER)["chance"] == pytest.approx(chance)


@pytest.mark.parametrize(
    ("tagged_on", "chance"),
    [
        # The day the report is for.
        (timedelta(days=-1), 0.14),
        # The day before it: an injury from the game.
        (timedelta(days=-2), 0.38),
    ],
)
@pytest.mark.parametrize(("hour", "minute"), [(0, 7), (9, 46)])
@pytest.mark.usefixtures("configured")
def test_a_report_first_seen_in_the_morning_is_the_day_before_s(
    monkeypatch: pytest.MonkeyPatch,
    hour: int,
    minute: int,
    tagged_on: timedelta,
    chance: float,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    played_last_week(monkeypatch, RUNNER)
    sunday_game(monkeypatch)
    reported_without_him(yesterday_at(hour, minute))
    tag(RUNNER, "QUESTIONABLE", yesterday_at(16, 30) + tagged_on)

    assert doubt_of(RUNNER)["chance"] == pytest.approx(chance)


@pytest.mark.usefixtures("configured")
def test_a_tag_he_carried_when_the_recorder_first_saw_him_takes_the_rate_over_every_age(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    played_last_week(monkeypatch, RUNNER)
    filed = yesterday_at(17, 36)
    reported_without_him(filed)
    keep(
        TEMPLATE,
        filed + timedelta(minutes=5),
        Fact(
            "players",
            (SEASON, RUNNER),
            (None, LATE_TEAM, 2, "[]", "QUESTIONABLE", None, None),
        ),
    )

    assert doubt_of(RUNNER)["chance"] == pytest.approx(0.2)


@pytest.mark.parametrize(
    ("practice", "reason", "game", "chance"),
    [
        ("Did Not Participate In Practice", "Hamstring", "Questionable", 0.5),
        ("Did Not Participate In Practice", "Illness", "Questionable", 0.18),
        ("Did Not Participate In Practice", "Hamstring, Illness", "Questionable", 0.5),
        ("Limited Participation in Practice", "Hamstring", "Questionable", 0.16),
        ("Full Participation in Practice", "Hamstring", "Questionable", 0.05),
    ],
)
@pytest.mark.usefixtures("configured")
def test_a_questionable_starters_last_practice_on_the_final_report_sets_his_chance(
    monkeypatch: pytest.MonkeyPatch,
    practice: str,
    reason: str,
    game: str,
    chance: float,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    report(RUNNER, practice, reason, game, datetime.now(UTC))

    doubt = doubt_of(RUNNER)

    assert doubt["chance"] == pytest.approx(chance)
    assert ("his club's final report in" in doubt["basis"]) is bool(game)


@pytest.mark.usefixtures("configured")
def test_a_tag_espn_shows_that_the_recorder_has_not_kept_dates_from_its_last_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    played_last_week(monkeypatch, RUNNER)
    sunday_game(monkeypatch)
    filed = yesterday_at(17, 36)
    reported_without_him(filed)
    # The recorder last read him untagged, that evening.
    tag(RUNNER, "ACTIVE", yesterday_at(21))

    assert doubt_of(RUNNER)["chance"] == pytest.approx(0.14)


def test_a_value_the_next_read_took_back_does_not_redate_a_tag() -> None:
    monday = datetime(2026, 10, 19, 21, tzinfo=UTC).timestamp()
    thursday = datetime(2026, 10, 22, 14, tzinfo=UTC).timestamp()
    statuses = [
        ("ACTIVE", monday - 86400),
        ("QUESTIONABLE", monday),
        ("ACTIVE", thursday),
        ("QUESTIONABLE", thursday + 300),
    ]

    since = datetime.fromtimestamp(monday, UTC)
    assert _tag_since(statuses) == ("QUESTIONABLE", since, since)


def test_a_player_is_first_listed_when_his_unbroken_run_of_tags_began() -> None:
    monday, friday = 1_000_000.0, 1_000_000.0 + 4 * 86400
    statuses = [("ACTIVE", monday - 86400), ("OUT", monday), ("QUESTIONABLE", friday)]

    assert _tag_since(statuses) == (
        "QUESTIONABLE",
        datetime.fromtimestamp(friday, UTC),
        datetime.fromtimestamp(monday, UTC),
    )


@pytest.mark.usefixtures("configured")
def test_once_the_final_report_is_in_his_club_s_designation_stands_over_espn_s(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    report(
        RUNNER,
        "Did Not Participate In Practice",
        "Ankle",
        "Doubtful",
        datetime.now(UTC),
    )

    doubt = doubt_of(RUNNER)

    assert doubt["chance"] == pytest.approx(0.98)
    assert doubt["basis"].startswith(
        "doubtful, played his club's last game, ESPN still shows questionable"
    )


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize(("espn_moved", "doubted"), [(-1, True), (1, False)])
def test_a_tag_espn_set_after_his_club_s_final_report_stands_over_it(
    monkeypatch: pytest.MonkeyPatch, espn_moved: int, doubted: bool
) -> None:
    filed = datetime.now(UTC) - timedelta(hours=3)
    report(RUNNER, "Limited Participation in Practice", "Ankle", "Questionable", filed)
    designate(monkeypatch, RUNNER, "OUT")
    tag(RUNNER, "OUT", filed + timedelta(hours=espn_moved))

    targets = call("fantasy_find_week_targets")

    assert (RUNNER in {row["player_id"] for row in targets["doubts"]}) is doubted
    assert (RUNNER in seats(targets)) is doubted


@pytest.mark.usefixtures("configured")
def test_a_player_his_club_s_final_report_rules_out_is_held_out_before_espn_follows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    report(RUNNER, "Did Not Participate In Practice", "Ankle", "Out", datetime.now(UTC))

    targets = call("fantasy_find_week_targets")

    doubt = next(row for row in targets["doubts"] if row["player_id"] == RUNNER)
    assert doubt["chance"] == pytest.approx(1.0)
    assert doubt["basis"].startswith(
        "out, played his club's last game, ESPN still shows questionable"
    )
    assert RUNNER not in seats(targets)


@pytest.mark.usefixtures("configured")
def test_a_player_his_club_declared_inactive_is_held_out_before_espn_follows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    declare_inactive(
        "DET", (f"Player {RUNNER}", "RB"), (f"Player {BENCH_RUNNER}", "RB")
    )

    targets = call("fantasy_find_week_targets")

    doubt = next(row for row in targets["doubts"] if row["player_id"] == RUNNER)
    assert doubt["chance"] == pytest.approx(1.0)
    assert "inactive" in doubt["basis"].split(", ")
    assert RUNNER not in seats(targets)
    # Untagged and fresh from playing, he is in doubt only through the list.
    bench = next(row for row in targets["doubts"] if row["player_id"] == BENCH_RUNNER)
    assert bench["chance"] == pytest.approx(1.0)
    assert BENCH_RUNNER not in seats(targets)


@pytest.mark.usefixtures("configured")
def test_a_questionable_player_left_off_his_club_s_inactive_list_counts_as_playing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    declare_inactive("DET", (f"Player {BENCH_RUNNER}", "RB"))

    doubt = doubt_of(RUNNER)

    assert doubt["chance"] == pytest.approx(0.01)
    assert "active" in doubt["basis"].split(", ")


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize(
    "versions",
    [
        # His name spelled another way.
        [[(f"Marquise {RUNNER}", "RB")]],
        # A later version of the list read without him.
        [
            [(f"Player {RUNNER}", "RB"), (f"Player {BENCH_RUNNER}", "RB")],
            [(f"Player {BENCH_RUNNER}", "RB")],
        ],
    ],
)
def test_a_list_that_could_still_be_naming_him_does_not_make_him_active(
    monkeypatch: pytest.MonkeyPatch, versions: list[list[tuple[str, str]]]
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    for listing in versions:
        declare_inactive("DET", *listing)

    basis = doubt_of(RUNNER)["basis"].split(", ")

    assert "active" not in basis
    assert "inactive" not in basis


@pytest.mark.usefixtures("configured")
def test_within_four_hours_of_kickoff_a_questionable_player_still_listed_sits_less(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(league_fixture, "AHEAD", datetime.now(UTC) + timedelta(hours=2))
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    report(
        RUNNER,
        "Limited Participation in Practice",
        "Ankle",
        "Questionable",
        datetime.now(UTC),
    )

    doubt = doubt_of(RUNNER)

    assert doubt["chance"] == pytest.approx(0.16 * 0.55 / (0.84 + 0.16 * 0.55))
    assert "kickoff within four hours" in doubt["basis"]


@pytest.mark.usefixtures("configured")
def test_a_player_his_club_s_final_report_clears_is_in_no_doubt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    file(
        "DET",
        datetime.now(UTC),
        [f"Player {RUNNER}", "RB", "Ankle", "Full Participation in Practice", ""],
        [
            f"Player {FLEX_RUNNER}",
            "RB",
            "Knee",
            "Did Not Participate In Practice",
            "Out",
        ],
    )

    doubts = call("fantasy_find_week_targets")["doubts"]

    assert RUNNER not in {doubt["player_id"] for doubt in doubts}


@pytest.mark.usefixtures("configured")
def test_another_club_s_player_of_his_name_does_not_lend_him_a_practice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    now = datetime.now(UTC)
    file(
        "DET",
        now,
        [
            f"Player {FLEX_RUNNER}",
            "RB",
            "Knee",
            "Did Not Participate In Practice",
            "Out",
        ],
    )
    file(
        "KC",
        now,
        [
            f"Player {RUNNER}",
            "RB",
            "Hamstring",
            "Did Not Participate In Practice",
            "Questionable",
        ],
    )

    assert doubt_of(RUNNER)["chance"] == pytest.approx(0.21)


@pytest.mark.parametrize(
    ("tagged_after_kickoff", "chance"),
    [
        # The Out from the game he missed, not yet moved by ESPN.
        (timedelta(0), 0.33),
        # An Out set since, which is news about this week.
        (timedelta(days=1, hours=12), 0.9),
    ],
)
@pytest.mark.usefixtures("configured")
def test_an_out_reads_by_whether_it_dates_from_the_game_he_missed(
    monkeypatch: pytest.MonkeyPatch, tagged_after_kickoff: timedelta, chance: float
) -> None:
    kickoff = late_club_last_played(monkeypatch, weeks_back=1)
    designate(monkeypatch, RUNNER, "OUT")
    tag(RUNNER, "OUT", kickoff + tagged_after_kickoff)

    assert doubt_of(RUNNER)["chance"] == pytest.approx(chance)


def thursday_game(monkeypatch: pytest.MonkeyPatch) -> datetime:
    """Puts the week's game on a Thursday night at least a week out, and gives
    its kickoff."""
    today = datetime.now(EASTERN)
    thursday = today + timedelta(days=(3 - today.weekday()) % 7 + 7)
    kickoff = thursday.replace(hour=20, minute=15, second=0, microsecond=0)
    monkeypatch.setattr(league_fixture, "AHEAD", kickoff.astimezone(UTC))
    return kickoff


def friday_game(monkeypatch: pytest.MonkeyPatch) -> datetime:
    """The same a day later."""
    kickoff = thursday_game(monkeypatch) + timedelta(days=1)
    monkeypatch.setattr(league_fixture, "AHEAD", kickoff.astimezone(UTC))
    return kickoff


def sunday_game(monkeypatch: pytest.MonkeyPatch) -> datetime:
    """Puts the week's game on a Sunday at least three days out, and gives the
    Thursday before it, when a midweek report comes."""
    today = datetime.now(EASTERN)
    days = (6 - today.weekday()) % 7
    sunday = today + timedelta(days=days if days >= 3 else days + 7)
    kickoff = sunday.replace(hour=13, minute=0, second=0, microsecond=0)
    monkeypatch.setattr(league_fixture, "AHEAD", kickoff.astimezone(UTC))
    return (kickoff - timedelta(days=3)).astimezone(UTC)


@pytest.mark.parametrize(
    ("practice", "chance", "words"),
    [
        ("Limited Participation in Practice", 0.08, "limited in practice"),
        ("Did Not Participate In Practice", 0.5, "did not practice"),
    ],
)
@pytest.mark.usefixtures("configured")
def test_before_the_final_report_his_latest_midweek_line_sets_his_chance(
    monkeypatch: pytest.MonkeyPatch, practice: str, chance: float, words: str
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    report(RUNNER, practice, "Hamstring", "", sunday_game(monkeypatch))

    doubt = doubt_of(RUNNER)

    assert doubt["chance"] == pytest.approx(chance)
    # A midweek filing carries no game status, which clears nobody.
    assert doubt["basis"].startswith("questionable, played his club's last game")
    assert words in doubt["basis"]


@pytest.mark.parametrize(
    ("injury", "note", "chance", "listed"),
    [
        ("Knee", "", 0.41, "ESPN lists knee"),
        ("Hamstring", "", 0.709, "ESPN lists hamstring"),
        # Listed with one thing and kept out of practice by another.
        (
            "Finger",
            "He isn't practicing Thursday due to an illness.",
            0.122,
            "ESPN lists illness",
        ),
        # An illness beside the injury that keeps him out.
        (
            "Knee",
            "He (knee/illness) didn't practice Thursday.",
            0.41,
            "ESPN lists knee",
        ),
        # With no injury named, the line reads as it does without a listing.
        (None, "He (illness) didn't practice Thursday.", 0.5, None),
        ("Coach's Decision", "", 0.5, None),
    ],
)
@pytest.mark.usefixtures("configured")
def test_before_the_final_report_the_injury_espn_lists_sets_his_chance(
    monkeypatch: pytest.MonkeyPatch,
    injury: str | None,
    note: str,
    chance: float,
    listed: str | None,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    filed = sunday_game(monkeypatch)
    report(RUNNER, "Did Not Participate In Practice", "", "", filed)
    list_injury(RUNNER, injury, note)

    doubt = doubt_of(RUNNER)

    assert doubt["chance"] == pytest.approx(chance, abs=0.001)
    if listed is None:
        assert "ESPN lists" not in doubt["basis"]
    else:
        assert listed in doubt["basis"].split(", ")


@pytest.mark.usefixtures("configured")
def test_a_listing_espn_has_not_caught_up_with_names_no_injury(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    sunday_game(monkeypatch)
    list_injury(RUNNER, "Hamstring", status="Active")

    doubt = doubt_of(RUNNER)

    assert doubt["chance"] == pytest.approx(0.2)
    assert "ESPN lists" not in doubt["basis"]


@pytest.mark.usefixtures("configured")
def test_before_a_thursday_game_the_injury_is_read_and_the_tag_s_timing_is_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kickoff = thursday_game(monkeypatch)
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    played_last_week(monkeypatch, RUNNER)
    list_injury(RUNNER, "Hamstring")
    filed = kickoff.astimezone(UTC) - timedelta(days=3)
    reported_without_him(filed)
    tag(RUNNER, "QUESTIONABLE", filed - timedelta(days=1))

    assert doubt_of(RUNNER)["chance"] == pytest.approx(0.467, abs=0.001)


@pytest.mark.usefixtures("configured")
def test_a_player_espn_leaves_untagged_is_in_doubt_once_his_final_report_lists_him() -> (
    None
):
    report(
        RUNNER,
        "Limited Participation in Practice",
        "Hamstring",
        "Questionable",
        datetime.now(UTC),
    )

    doubt = doubt_of(RUNNER)

    assert doubt["chance"] == pytest.approx(0.16)
    assert doubt["basis"].startswith(
        "questionable, played his club's last game, ESPN still shows active"
    )


@pytest.mark.parametrize(
    ("tagged_after", "chance", "counted"),
    [
        # Tagged the day before his club reported: hurt in the game he played.
        (timedelta(days=-1), 0.75, False),
        # Tagged from the practice report, which lists everyone held back.
        (timedelta(minutes=5), 0.3, True),
    ],
)
@pytest.mark.usefixtures("configured")
def test_a_missed_practice_reads_by_whether_espn_tagged_him_from_his_game(
    monkeypatch: pytest.MonkeyPatch,
    tagged_after: timedelta,
    chance: float,
    counted: bool,
) -> None:
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    played_last_week(monkeypatch, RUNNER)
    filed = sunday_game(monkeypatch)
    report(RUNNER, "Did Not Participate In Practice", "Hamstring", "", filed)
    tag(RUNNER, "QUESTIONABLE", filed + tagged_after)

    targets = call("fantasy_find_week_targets")

    doubt = next(row for row in targets["doubts"] if row["player_id"] == RUNNER)
    assert doubt["chance"] == pytest.approx(chance)
    assert (RUNNER in seats(targets)) is counted


@pytest.mark.parametrize("before_kickoff", [timedelta(days=1), timedelta(days=2)])
@pytest.mark.parametrize("game_day", [friday_game, sunday_game])
@pytest.mark.usefixtures("configured")
def test_a_report_without_game_statuses_clears_nobody_however_near_the_game(
    monkeypatch: pytest.MonkeyPatch,
    game_day: Callable[[pytest.MonkeyPatch], datetime],
    before_kickoff: timedelta,
) -> None:
    """The one report kept, as on an installation that has just started."""
    game_day(monkeypatch)
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    report(
        RUNNER,
        "Limited Participation in Practice",
        "",
        "",
        league_fixture.AHEAD - before_kickoff,
    )

    doubt = doubt_of(RUNNER)

    assert doubt["chance"] == pytest.approx(0.08)
    assert "no final report seen" in doubt["basis"].split(", ")


@pytest.mark.usefixtures("configured")
def test_a_thursday_games_reports_before_its_final_are_not_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    thursday_game(monkeypatch)
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    report(
        RUNNER,
        "Did Not Participate In Practice",
        "Hamstring",
        "",
        datetime.now(UTC) - timedelta(days=1),
    )

    doubt = doubt_of(RUNNER)

    assert doubt["chance"] == pytest.approx(0.2)
    assert "did not practice" not in doubt["basis"]


@pytest.mark.usefixtures("configured")
def test_a_thursday_games_final_report_reads_no_tag_timing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kickoff = thursday_game(monkeypatch)
    designate(monkeypatch, RUNNER, "QUESTIONABLE")
    played_last_week(monkeypatch, RUNNER)
    filed = kickoff.astimezone(UTC) - timedelta(days=1)
    report(
        RUNNER, "Did Not Participate In Practice", "Hamstring", "Questionable", filed
    )
    tag(RUNNER, "QUESTIONABLE", filed - timedelta(days=2))

    assert doubt_of(RUNNER)["chance"] == pytest.approx(0.5)


@pytest.mark.usefixtures("configured")
def test_an_out_from_the_game_he_missed_reads_his_midweek_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kickoff = late_club_last_played(monkeypatch, weeks_back=1)
    designate(monkeypatch, RUNNER, "OUT")
    tag(RUNNER, "OUT", kickoff)
    report(
        RUNNER, "Did Not Participate In Practice", "Ankle", "", sunday_game(monkeypatch)
    )

    targets = call("fantasy_find_week_targets")

    doubt = next(row for row in targets["doubts"] if row["player_id"] == RUNNER)
    assert doubt["chance"] == pytest.approx(0.94)
    assert RUNNER not in seats(targets)


@pytest.mark.parametrize("practicing", [True, False])
@pytest.mark.usefixtures("configured")
def test_a_player_on_injured_reserve_counts_once_his_club_has_him_practicing(
    monkeypatch: pytest.MonkeyPatch, practicing: bool
) -> None:
    designate(monkeypatch, RUNNER, "INJURY_RESERVE")
    filed = sunday_game(monkeypatch)
    if practicing:
        report(RUNNER, "Full Participation in Practice", "", "", filed)
    else:
        reported_without_him(filed)

    targets = call("fantasy_find_week_targets")

    chances = {doubt["player_id"]: doubt["chance"] for doubt in targets["doubts"]}
    assert chances == ({RUNNER: 0.32} if practicing else {})
    assert (RUNNER in seats(targets)) is practicing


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
    late_club_last_played(monkeypatch, weeks_back=2)
    designate(monkeypatch, RUNNER, "QUESTIONABLE")

    doubt = doubt_of(RUNNER)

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
