"""A draft ESPN unscheduled, read as a draft ESPN never answered about."""

from datetime import UTC, datetime

import pytest
from espn_fantasy.draft import parse_draft_schedule

DRAFT_AT = datetime(2026, 9, 1, 1, 0, tzinfo=UTC)
ROOM_OPENS_AT = datetime(2026, 9, 1, 0, 0, tzinfo=UTC)


def draft_body(**settings: object) -> dict[str, object]:
    return {
        "settings": {"draftSettings": {"type": "SNAKE"} | settings},
        "draftDetail": {"drafted": False, "inProgress": False, "picks": []},
    }


def test_epoch_milliseconds_become_instants() -> None:
    schedule = parse_draft_schedule(
        draft_body(date=1788224400000, availableDate=1788220800000)
    )

    assert schedule.date == DRAFT_AT
    assert schedule.available_date == ROOM_OPENS_AT


def test_a_reset_schedule_parses_as_a_league_with_no_draft_time() -> None:
    # ESPN drops both fields when the league is not full an hour ahead. Raising
    # here would turn the state the owner most needs told about into an outage.
    schedule = parse_draft_schedule(draft_body())

    assert schedule.date is None
    assert schedule.available_date is None
    assert schedule.draft_type == "SNAKE"


def test_a_body_missing_the_draft_views_is_refused() -> None:
    with pytest.raises(ValueError):
        parse_draft_schedule({"settings": {"name": "AGM Draft Test 02"}})
