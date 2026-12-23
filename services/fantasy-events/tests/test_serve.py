"""The service failing in a way that stops it checking, starting too loudly, or
losing or repeating what it has to say."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fantasy_events import CHECK_INTERVAL, RETRY_INTERVAL, SETTLE_TIME, serve
from fantasy_events.events import Deliver, Wake
from fantasy_events.gateway import DeliveryFailed
from fantasy_state import (
    STATE_DIR_VARIABLE,
    Installation,
    install_profile,
    open_cursors,
    open_history,
)
from recorded_league import (
    INSTALLATION,
    LEAGUE_ID,
    NOON,
    RIVAL,
    SEASON,
    RecordedLeague,
    item,
    record,
)

pytestmark = pytest.mark.anyio

WILSON = 4683243


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def state_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(STATE_DIR_VARIABLE, str(tmp_path))


@pytest.fixture
def league() -> RecordedLeague:
    install_profile(INSTALLATION)
    return RecordedLeague(open_history())


def pickup(league: RecordedLeague, transaction_id: str) -> None:
    league.transactions[transaction_id] = record(
        transaction_id,
        "FREEAGENT",
        team=RIVAL,
        items=[item(WILSON, "ADD", source=0, to=RIVAL)],
    )


def collector(announced: list[Wake]) -> Deliver:
    async def deliver(wake: Wake) -> None:
        announced.append(wake)

    return deliver


def refusing(announced: list[Wake]) -> Deliver:
    """A delivery that admits nothing, so the cursor has nothing to advance
    on."""

    async def deliver(wake: Wake) -> None:
        announced.append(wake)
        raise DeliveryFailed("gateway down")

    return deliver


async def check(deliver: Deliver, checks: int = 1, *, now: datetime = NOON) -> None:
    async def sleep(seconds: float) -> None:
        pass

    await serve(deliver=deliver, checks=checks, sleep=sleep, now=lambda: now)


def cursor(league_id: int = LEAGUE_ID) -> int | None:
    """The attempt the league's cursor stands at."""
    held = open_cursors().cursor(season=SEASON, league_id=league_id)
    return None if held is None else held.attempt_id


async def test_a_first_check_starts_after_what_the_history_already_holds(
    league: RecordedLeague,
) -> None:
    pickup(league, "old")
    league.poll()
    announced: list[Wake] = []

    await check(collector(announced))

    assert announced == []
    assert cursor() == league.latest()


async def test_a_poll_still_being_kept_is_announced_once_it_is_done(
    league: RecordedLeague,
) -> None:
    league.poll()
    await check(collector([]))
    pickup(league, "new")
    league.poll()
    kept_at = datetime.fromtimestamp(league.clock, UTC)
    announced: list[Wake] = []

    await check(collector(announced), now=kept_at + timedelta(seconds=SETTLE_TIME - 1))
    assert announced == []
    await check(collector(announced), now=kept_at + timedelta(seconds=SETTLE_TIME))

    assert len(announced) == 1


async def test_a_message_that_did_not_land_is_not_retried_at_every_look(
    league: RecordedLeague,
) -> None:
    league.poll()
    await check(collector([]))
    pickup(league, "new")
    league.poll()
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    await serve(deliver=refusing([]), checks=2, sleep=sleep, now=lambda: NOON)
    await serve(deliver=collector([]), checks=2, sleep=sleep, now=lambda: NOON)

    assert waits == [RETRY_INTERVAL, CHECK_INTERVAL]


async def test_a_first_check_waits_for_a_read_of_the_league_in_full(
    league: RecordedLeague,
) -> None:
    # Rosters not yet read would make every player traded onto them arrive at once.
    league.poll(failed={"rosters": "transport"})
    await check(collector([]))
    assert cursor() is None

    league.poll()
    await check(collector([]))
    assert cursor() == league.latest()


async def test_what_the_recorder_kept_since_reaches_delivery_once(
    league: RecordedLeague,
) -> None:
    league.poll()
    announced: list[Wake] = []
    await check(collector(announced))
    pickup(league, "new")
    league.poll()

    await check(collector(announced), checks=2)

    assert len(announced) == 1
    assert "added" in announced[0].message
    assert cursor() == league.latest()


async def test_what_the_gateway_did_not_admit_is_offered_again_under_its_key(
    league: RecordedLeague,
) -> None:
    league.poll()
    await check(collector([]))
    before = cursor()
    pickup(league, "new")
    league.poll()
    refused: list[Wake] = []

    await check(refusing(refused), checks=2)
    assert cursor() == before
    announced: list[Wake] = []
    await check(collector(announced))

    assert [wake.key for wake in refused] == [announced[0].key] * 2
    assert cursor() == league.latest()


async def test_a_restart_says_nothing_already_delivered_and_all_that_came_since(
    league: RecordedLeague,
) -> None:
    league.poll()
    await check(collector([]))
    pickup(league, "first")
    league.poll()
    await check(collector([]))
    # The service is down while two polls keep a move each.
    pickup(league, "second")
    league.poll()
    league.transactions["third"] = record(
        "third", "ROSTER", team=RIVAL, items=[item(WILSON, "DROP", source=RIVAL, to=0)]
    )
    league.poll()
    announced: list[Wake] = []

    await check(collector(announced))

    [wake] = announced
    assert wake.message.count("added") == 1
    assert wake.message.count("dropped") == 1


def replace_history(league: RecordedLeague, state: Path) -> RecordedLeague:
    """Another history file put in place of the one the cursor was kept on, as
    restoring a backup does."""
    league.history.close()
    for suffix in ("", "-wal", "-shm"):
        (state / f"history.sqlite3{suffix}").unlink(missing_ok=True)
    # A backup is of an earlier time, so no attempt in it finished when one of
    # the same id in this file did.
    return RecordedLeague(open_history(), clock=league.clock - 86400)


async def test_a_history_put_in_place_of_the_cursor_s_is_not_announced_whole(
    league: RecordedLeague, tmp_path: Path
) -> None:
    league.poll()
    await check(collector([]))
    restored = replace_history(league, tmp_path)
    # Another installation's, longer, and holding nothing of this league.
    for _ in range(3):
        restored.template()
    pickup(restored, "old")
    restored.poll()
    announced: list[Wake] = []

    await check(collector(announced))

    assert announced == []
    assert cursor() == restored.latest()


async def test_a_history_shorter_than_the_cursor_starts_it_again(
    league: RecordedLeague, tmp_path: Path
) -> None:
    for _ in range(3):
        league.template()
    league.poll()
    await check(collector([]))
    restored = replace_history(league, tmp_path)
    restored.poll()
    await check(collector([]))
    pickup(restored, "new")
    restored.poll()
    announced: list[Wake] = []

    await check(collector(announced))

    [wake] = announced
    assert "added" in wake.message


async def test_rebinding_to_another_league_starts_after_what_it_already_holds(
    league: RecordedLeague,
) -> None:
    league.poll()
    await check(collector([]))
    install_profile(Installation(season=SEASON, league_id=777, team_id=2))
    league.history.record_attempt(
        source="league",
        started_at=1.0,
        finished_at=2.0,
        outcome="read",
        season=SEASON,
        scope={"league_id": 777},
    )
    announced: list[Wake] = []

    await check(collector(announced))

    assert announced == []
    assert cursor(777) == league.latest()


async def test_a_deployment_with_no_league_yet_waits_instead_of_failing() -> None:
    # The host installs this service before the owner has connected anything.
    # A run that exits there is restarted until systemd gives up on the unit,
    # and nothing checks again.
    await check(collector([]), checks=2)


async def test_a_history_not_yet_written_costs_a_check_not_the_process() -> None:
    install_profile(INSTALLATION)

    await check(collector([]), checks=2)

    assert cursor() is None
