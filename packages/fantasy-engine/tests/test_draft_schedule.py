"""One-shots that fire against a draft that moved, or never fire at all."""

from datetime import UTC, datetime, timedelta

from fantasy_engine import (
    DraftDay,
    DraftPrepMode,
    DraftProcedure,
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
    league_id: int = LEAGUE_ID,
    season: int = SEASON,
) -> DraftDay:
    return derive_draft_day(
        date=date,
        available_date=available_date,
        in_progress=in_progress,
        drafted=drafted,
        now=now,
        league_id=league_id,
        season=season,
    )


def keys(day: DraftDay) -> set[str]:
    return {job.declaration_key for job in day.jobs}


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


def test_an_anchor_already_behind_the_moment_is_reported_not_scheduled() -> None:
    # A draft first seen three days out has no rehearsal left to schedule, and
    # a one-shot at a past instant would fire again every time it is derived.
    day = derive(now=DRAFT_AT - timedelta(days=3))

    assert [job.mode for job in day.jobs] == [
        DraftPrepMode.PRIMARY,
        DraftPrepMode.FINAL,
    ]
    assert day.elapsed == (DraftPrepMode.REHEARSAL,)


def test_a_draft_scheduled_inside_its_own_margin_still_says_so() -> None:
    day = derive(now=ROOM_OPENS_AT - timedelta(minutes=10))

    assert day.state is DraftState.SCHEDULED
    assert day.jobs == ()
    assert day.elapsed == (
        DraftPrepMode.REHEARSAL,
        DraftPrepMode.PRIMARY,
        DraftPrepMode.FINAL,
    )


def test_moving_the_draft_moves_the_jobs_rather_than_adding_more() -> None:
    before = derive()
    after = derive(
        date=DRAFT_AT + timedelta(days=2),
        available_date=ROOM_OPENS_AT + timedelta(days=2),
    )

    stable = [job.declaration_key for job in before.jobs]
    assert [job.declaration_key for job in after.jobs] == stable
    assert len(set(stable)) == len(stable)
    for earlier, later in zip(before.jobs, after.jobs, strict=True):
        assert earlier.at is not None
        assert later.at == earlier.at + timedelta(days=2)


def test_a_key_is_answerable_to_one_league_and_one_season() -> None:
    # The key is create-or-converge, so one shared with next season's draft
    # would silently move this season's jobs rather than sit beside them.
    ours = keys(derive())

    assert ours.isdisjoint(keys(derive(season=SEASON + 1)))
    assert ours.isdisjoint(keys(derive(league_id=LEAGUE_ID + 1)))


def test_a_deleted_schedule_is_a_state_rather_than_an_empty_answer() -> None:
    day = derive(date=None, available_date=None)

    assert day.state is DraftState.UNSCHEDULED
    assert day.jobs == ()


def test_a_running_draft_takes_the_preparation_jobs_off_the_schedule() -> None:
    day = derive(in_progress=True)

    assert day.state is DraftState.IN_PROGRESS
    assert day.jobs == ()


def test_a_finished_draft_routes_to_the_recap_over_a_schedule_espn_kept() -> None:
    day = derive(drafted=True)

    assert day.state is DraftState.COMPLETED
    (recap,) = day.jobs
    assert recap.procedure is DraftProcedure.RECAP
    assert recap.mode is None


def test_the_recap_is_derived_the_same_however_late_it_is_read() -> None:
    # An instant of its own would move under every derivation, and a job whose
    # schedule moved is one the scheduler arms again.
    late = derive(drafted=True, now=DRAFT_AT + timedelta(days=40))

    assert late.jobs == derive(drafted=True).jobs


def test_the_recap_shares_no_identity_with_a_preparation_run() -> None:
    # One key across the two would leave the league holding whichever was
    # derived last, and the recap is only derived once all three already have
    # been.
    assert keys(derive(drafted=True)).isdisjoint(keys(derive()))


def test_a_recap_key_is_answerable_to_one_league_and_one_season() -> None:
    ours = keys(derive(drafted=True))

    assert ours.isdisjoint(keys(derive(drafted=True, season=SEASON + 1)))
    assert ours.isdisjoint(keys(derive(drafted=True, league_id=LEAGUE_ID + 1)))
