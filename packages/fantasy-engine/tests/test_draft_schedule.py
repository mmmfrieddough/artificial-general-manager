"""One-shots that fire against a draft that moved, or never fire at all."""

from datetime import UTC, datetime, timedelta

from fantasy_engine import (
    DraftDay,
    DraftPrepMode,
    DraftState,
    derive_draft_day,
)

LEAGUE_ID = 9998887
SEASON = 2026
DRAFT_AT = datetime(2026, 9, 1, 1, 0, tzinfo=UTC)
ROOM_OPENS_AT = DRAFT_AT - timedelta(hours=1)
"""A snake draft, whose room opens an hour ahead of the first pick."""

WELL_AHEAD = DRAFT_AT - timedelta(days=30)


def derive(
    *,
    date: datetime | None = DRAFT_AT,
    available_date: datetime | None = ROOM_OPENS_AT,
    in_progress: bool = False,
    drafted: bool = False,
    now: datetime = WELL_AHEAD,
) -> DraftDay:
    return derive_draft_day(
        date=date,
        available_date=available_date,
        in_progress=in_progress,
        drafted=drafted,
        now=now,
        league_id=LEAGUE_ID,
        season=SEASON,
    )


def test_the_anchors_hang_off_the_two_live_timestamps() -> None:
    day = derive()

    assert day.state is DraftState.SCHEDULED
    assert [(job.mode, job.at) for job in day.jobs] == [
        (DraftPrepMode.REHEARSAL, datetime(2026, 8, 25, 1, 0, tzinfo=UTC)),
        (DraftPrepMode.PRIMARY, datetime(2026, 8, 31, 1, 0, tzinfo=UTC)),
        (DraftPrepMode.FINAL, datetime(2026, 8, 31, 23, 30, tzinfo=UTC)),
    ]


def test_the_final_anchor_follows_the_room_rather_than_the_first_pick() -> None:
    # An autopick draft opens no room, so its two timestamps are equal. An
    # anchor computed as an hour before the draft would invent margin here.
    day = derive(available_date=DRAFT_AT)

    (final,) = [job for job in day.jobs if job.mode is DraftPrepMode.FINAL]
    assert final.at == DRAFT_AT - timedelta(minutes=30)


def test_an_anchor_already_past_is_due_rather_than_dropped() -> None:
    day = derive(now=DRAFT_AT - timedelta(days=3))

    assert [(job.mode, job.due) for job in day.jobs] == [
        (DraftPrepMode.REHEARSAL, True),
        (DraftPrepMode.PRIMARY, False),
        (DraftPrepMode.FINAL, False),
    ]


def test_moving_the_draft_moves_the_jobs_rather_than_adding_more() -> None:
    before = derive()
    after = derive(
        date=DRAFT_AT + timedelta(days=2),
        available_date=ROOM_OPENS_AT + timedelta(days=2),
    )

    keys = [job.declaration_key for job in before.jobs]
    assert [job.declaration_key for job in after.jobs] == keys
    assert len(set(keys)) == len(keys)
    assert all(
        later.at == earlier.at + timedelta(days=2)
        for earlier, later in zip(before.jobs, after.jobs, strict=True)
    )


def test_a_deleted_schedule_is_a_state_rather_than_an_empty_answer() -> None:
    day = derive(date=None, available_date=None)

    assert day.state is DraftState.UNSCHEDULED
    assert day.jobs == ()


def test_a_running_draft_takes_the_preparation_jobs_off_the_schedule() -> None:
    day = derive(in_progress=True)

    assert day.state is DraftState.IN_PROGRESS
    assert day.jobs == ()


def test_a_finished_draft_reports_completion_over_a_schedule_espn_kept() -> None:
    day = derive(drafted=True, in_progress=True)

    assert day.state is DraftState.COMPLETED
    assert day.jobs == ()
