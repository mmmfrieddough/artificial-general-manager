"""A draft ESPN unscheduled, read as a draft ESPN never answered about."""

from datetime import UTC, datetime

import pytest
from espn_fantasy.draft import parse_draft_schedule

DRAFT_AT = datetime(2026, 9, 1, 1, 0, tzinfo=UTC)
ROOM_OPENS_AT = datetime(2026, 9, 1, 0, 0, tzinfo=UTC)


def draft_body(*, in_progress: bool = False, **settings: object) -> dict[str, object]:
    return {
        "settings": {"draftSettings": settings},
        "draftDetail": {"drafted": False, "inProgress": in_progress, "picks": []},
    }


def test_epoch_milliseconds_become_instants() -> None:
    schedule = parse_draft_schedule(
        draft_body(date=1788224400000, availableDate=1788220800000)
    )

    assert schedule.date == DRAFT_AT
    assert schedule.available_date == ROOM_OPENS_AT


def test_a_reset_schedule_parses_as_a_league_with_no_draft_time() -> None:
    # ESPN drops both fields when the league is not full an hour ahead, so
    # absence is a state to report rather than a body to refuse.
    schedule = parse_draft_schedule(draft_body())

    assert schedule.date is None
    assert schedule.available_date is None


def test_the_two_draft_flags_are_told_apart() -> None:
    # They differ only during the draft, and reading a running one as finished
    # would report a record ESPN does not publish until it ends.
    running = parse_draft_schedule(draft_body(in_progress=True))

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
def test_a_body_missing_either_draft_view_is_refused(payload: object) -> None:
    # A view ESPN did not honour and a schedule ESPN deleted both arrive as
    # absence, and only the sub-objects tell them apart.
    with pytest.raises(ValueError):
        parse_draft_schedule(payload)
