"""Draft readings that would pass for a schedule, or for a finished draft."""

from datetime import UTC, datetime

import httpx
import pytest
from conftest import FakeClock, build_client
from espn_fantasy import read_draft_record
from espn_fantasy.draft import parse_draft_record, parse_draft_schedule
from espn_fantasy.transport import EspnUnavailableError

pytestmark = pytest.mark.anyio

DRAFT_AT = datetime(2026, 9, 1, 1, 0, tzinfo=UTC)
ROOM_OPENS_AT = datetime(2026, 9, 1, 0, 0, tzinfo=UTC)

# A two-team, three-round snake, so the second round reverses and each team's
# picks are interleaved in the order ESPN sends them.
COMPLETED_PICKS = [
    (1, 1, 1, 1, 4429795, 2, 0),
    (2, 1, 2, 2, 3139477, 4, 3),
    (3, 2, 1, 2, -16033, 16, 3),
    (4, 2, 2, 1, 4241457, 20, 2),
    (5, 3, 1, 1, 3116385, 0, 6),
    (6, 3, 2, 2, 4362628, 20, 0),
]


def slot_body(
    overall: int,
    round_number: int,
    round_pick: int,
    team_id: int,
    player_id: int,
    lineup_slot: int,
    auto_type: int,
) -> dict[str, object]:
    return {
        "autoDraftTypeId": auto_type,
        "bidAmount": 0,
        "id": overall,
        "keeper": False,
        "lineupSlotId": lineup_slot,
        "nominatingTeamId": 0,
        "overallPickNumber": overall,
        "playerId": player_id,
        "reservedForKeeper": False,
        "roundId": round_number,
        "roundPickNumber": round_pick,
        "teamId": team_id,
        "tradeLocked": False,
    }


def empty_slots() -> list[dict[str, object]]:
    return [
        slot_body(overall, round_number, round_pick, team_id, -1, 0, 0)
        for overall, round_number, round_pick, team_id, _, _, _ in COMPLETED_PICKS
    ]


def completed_body() -> dict[str, object]:
    return {
        "draftDetail": {
            "drafted": True,
            "inProgress": False,
            "picks": [slot_body(*pick) for pick in COMPLETED_PICKS],
        }
    }


def schedule_body(
    *, in_progress: bool = False, **settings: object
) -> dict[str, object]:
    return {
        "settings": {
            "draftSettings": {
                "type": "SNAKE",
                "orderType": "MANUAL",
                "timePerSelection": 90,
            }
            | settings
        },
        "draftDetail": {"drafted": False, "inProgress": in_progress, "picks": []},
    }


def test_epoch_milliseconds_become_instants() -> None:
    schedule = parse_draft_schedule(
        schedule_body(date=1788224400000, availableDate=1788220800000)
    )

    assert schedule.date == DRAFT_AT
    assert schedule.available_date == ROOM_OPENS_AT


def test_a_reset_schedule_parses_as_a_league_with_no_draft_time() -> None:
    # ESPN drops both fields when the league is not full an hour ahead, so
    # absence is a state to report rather than a body to refuse.
    schedule = parse_draft_schedule(schedule_body())

    assert schedule.date is None
    assert schedule.available_date is None


def test_a_reset_schedule_keeps_everything_but_the_two_timestamps() -> None:
    schedule = parse_draft_schedule(schedule_body(type="AUTOPICK"))

    assert schedule.draft_type == "AUTOPICK"
    assert schedule.order_type == "MANUAL"
    assert schedule.time_per_selection == 90


def test_the_schedule_counts_the_slots_the_draft_holds() -> None:
    # ESPN publishes every slot unfilled before the draft starts, so the count
    # is the size of the board rather than its progress.
    schedule = parse_draft_schedule(
        {
            "settings": {
                "draftSettings": {
                    "type": "SNAKE",
                    "orderType": "MANUAL",
                    "timePerSelection": 90,
                }
            },
            "draftDetail": {
                "drafted": False,
                "inProgress": False,
                "picks": empty_slots(),
            },
        }
    )

    assert schedule.slot_count == len(COMPLETED_PICKS)


def test_the_two_draft_flags_are_told_apart() -> None:
    # They differ only during the draft, and reading a running one as finished
    # would report a record ESPN does not publish until it ends.
    running = parse_draft_schedule(schedule_body(in_progress=True))

    assert running.in_progress
    assert not running.drafted


@pytest.mark.parametrize(
    "payload",
    [
        {"settings": {"name": "AGM Draft Test 02"}},
        {"settings": {"draftSettings": {}}},
        {"draftDetail": {"drafted": False, "inProgress": False}},
    ],
    ids=["neither view", "no draft detail", "no draft settings"],
)
def test_a_schedule_missing_either_draft_view_is_refused(payload: object) -> None:
    # A view ESPN did not honour and a schedule ESPN deleted both arrive as
    # absence, and only the sub-objects tell them apart.
    with pytest.raises(ValueError):
        parse_draft_schedule(payload)


def test_a_flags_only_view_still_answers_the_schedule() -> None:
    # `picks` is what the reduced views drop, and only the slot count needs it.
    schedule = parse_draft_schedule(
        {
            "settings": {
                "draftSettings": {
                    "date": 1788224400000,
                    "type": "SNAKE",
                    "orderType": "MANUAL",
                    "timePerSelection": 90,
                }
            },
            "draftDetail": {"drafted": False, "inProgress": False},
        }
    )

    assert schedule.date == DRAFT_AT
    assert schedule.slot_count is None


def test_a_defence_is_a_pick_like_any_other() -> None:
    record = parse_draft_record(completed_body())

    # The positive-id filter that reads naturally here drops every defence.
    assert [pick.player_id for pick in record.picks] == [
        4429795,
        3139477,
        -16033,
        4241457,
        3116385,
        4362628,
    ]


def test_slots_nobody_has_taken_are_not_picks() -> None:
    record = parse_draft_record(
        {"draftDetail": {"drafted": False, "inProgress": True, "picks": empty_slots()}}
    )

    assert record.slot_count == 6
    assert record.picks == ()
    with pytest.raises(ValueError):
        record.drafted_rosters()


def test_each_pick_reaches_the_team_that_made_it() -> None:
    rosters = parse_draft_record(completed_body()).drafted_rosters()

    assert {
        team_id: [pick.player_id for pick in picks]
        for team_id, picks in rosters.items()
    } == {
        1: [4429795, 4241457, 3116385],
        2: [3139477, -16033, 4362628],
    }
    assert [pick.round_number for pick in rosters[1]] == [1, 2, 3]
    assert [pick.auto_draft_type_id for pick in rosters[2]] == [3, 3, 0]


async def test_a_flags_only_view_is_not_a_draft_nobody_picked_in() -> None:
    # Several views reduce `draftDetail` to its two flags and drop `picks`.
    reduced = {"draftDetail": {"drafted": True, "inProgress": False}}
    http = build_client(
        lambda request: httpx.Response(200, json=reduced), clock=FakeClock()
    )
    try:
        with pytest.raises(EspnUnavailableError):
            await read_draft_record(http, season=2026, league_id=9998887)
    finally:
        await http.aclose()


async def test_the_record_is_asked_for_by_the_one_view_that_carries_picks() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=completed_body())

    http = build_client(handler, clock=FakeClock())
    try:
        await read_draft_record(http, season=2026, league_id=9998887)
    finally:
        await http.aclose()

    (request,) = seen
    assert request.url.params.get_list("view") == ["mDraftDetail"]
    assert request.url.path.endswith("/seasons/2026/segments/0/leagues/9998887")
