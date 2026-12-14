"""The service failing in a way that stops it polling, or starting too loudly."""

import json
import sqlite3
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from espn_fantasy import EspnCredentials
from espn_fantasy.transport import EspnHttpClient
from fantasy_data import PageClient
from fantasy_events import serve
from fantasy_events.events import (
    CREDENTIALS,
    FEED,
    INJURY_REPORT,
    OFFERS,
    REPORT_CHECKS,
    SETTINGS,
    STATUS,
    VOTES,
    Deliver,
    Wake,
)
from fantasy_events.gateway import DeliveryFailed
from fantasy_state import (
    CREDENTIALS_PATH_VARIABLE,
    OBSERVATIONS_PATH_VARIABLE,
    PROFILE_PATH_VARIABLE,
    STATE_PATH_VARIABLE,
    UnknownSchema,
    install_credentials,
)
from league_feed import (
    HAPPENED_AT,
    JETS,
    LINEUP,
    REVISION_HOURS_CHANGED,
    RUNNING_BACK,
    WIDE_RECEIVER,
    add_and_drop,
    feed,
    message,
    player,
    players,
    pro_teams,
    record,
    topic,
)

sys.path.append(
    str(Path(__file__).resolve().parents[3] / "packages" / "fantasy-data" / "tests")
)

import fixtures

pytestmark = pytest.mark.anyio

SEASON = 2026
PAIR = EspnCredentials(swid="{SWID}", espn_s2="S2")
LEAGUE_ID = 9998887
EXISTING = add_and_drop("existing", team=1, added=4683243, dropped=4685307)
NEW = add_and_drop("new", team=1, added=4685307, dropped=4683243)
NEW_SUBJECTS = ("new-add", "new-drop")
WILSON = 4683243
HALL = 4685307


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def league_body() -> dict[str, Any]:
    return {
        "id": LEAGUE_ID,
        "scoringPeriodId": 3,
        "seasonId": SEASON,
        "status": {
            "currentMatchupPeriod": 3,
            "finalScoringPeriod": 17,
            "firstScoringPeriod": 1,
            "isActive": True,
            "isWaiverOrderEdited": False,
            "transactionScoringPeriod": 3,
            "waiverLastExecutionDate": 1787209249760,
        },
        "settings": {
            "name": "Test League",
            "size": 4,
            "acquisitionSettings": {
                "acquisitionBudget": 100,
                "acquisitionLimit": -1,
                "acquisitionType": "WAIVERS_TRADITIONAL",
                "isUsingAcquisitionBudget": False,
                "matchupAcquisitionLimit": -1.0,
                "matchupLimitPerScoringPeriod": True,
                "transactionLockingEnabled": False,
                "finalPlaceTransactionEligible": 0,
                "minimumBid": 1,
                "waiverHours": 24,
                "waiverOrderReset": True,
                "waiverProcessDays": ["WEDNESDAY"],
                "waiverProcessHour": 11,
            },
            "rosterSettings": {
                "isUsingUndroppableList": True,
                "lineupLocktimeType": "INDIVIDUAL_GAME",
                "lineupSlotCounts": {"0": 1, "20": 7},
                "rosterLocktimeType": "INDIVIDUAL_GAME",
            },
            "scheduleSettings": {
                "playoffTeamCount": 4,
                "playoffSeedingRule": "TOTAL_POINTS_SCORED",
                "playoffReseed": False,
                "consolationLadderDisabled": False,
                "divisions": [{"id": 0, "name": "League Standings"}],
            },
            "scoringSettings": {
                "matchupTieRule": "NONE",
                "matchupTieRuleBy": 0,
                "playoffMatchupTieRule": "NONE",
                "playoffMatchupTieRuleBy": 0,
                "scoringType": "H2H_POINTS",
                "scoringItems": [],
            },
            "tradeSettings": {
                "deadlineDate": 1796230800000,
                "max": -1,
                "revisionHours": 24,
                "vetoVotesRequired": 1,
            },
        },
    }


def teams_body() -> dict[str, Any]:
    return {
        "teams": [
            {
                "id": 1,
                "abbrev": "JST",
                "name": "John's Supreme Team",
                "owners": [PAIR.swid],
                "playoffSeed": 1,
                "divisionId": 0,
                "waiverRank": 1,
                "isTransactionLocked": False,
                "transactionCounter": {"acquisitionBudgetSpent": 0},
                "record": {
                    "division": {"wins": 0, "losses": 0, "ties": 0},
                    "overall": {
                        "wins": 0,
                        "losses": 0,
                        "ties": 0,
                        "pointsFor": 0.0,
                        "pointsAgainst": 0.0,
                        "gamesBack": 0.0,
                        "streakType": "WIN",
                        "streakLength": 1,
                    },
                },
            }
        ]
    }


class Clock:
    """Time that passes only when the client waits, so the request budget
    paces the stand-in without the test waiting on it."""

    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds


def league(
    topics: list[dict[str, Any]],
    asked: list[str] | None = None,
    *,
    players_unreadable: bool = False,
    history: list[dict[str, Any]] | None = None,
    pending: list[dict[str, Any]] | None = None,
    history_unreadable: bool = False,
    refusal: Mapping[str, tuple[int, str]] | None = None,
    roster: Mapping[int, str | None] | None = None,
    injuries: Mapping[int, str | None] | None = None,
    kickoffs: Sequence[tuple[int, datetime]] = (),
) -> Callable[[], EspnHttpClient]:
    """A stand-in whose activity feed the caller can grow between polls, and
    which pages it the way ESPN does. A view named in `refusal` is refused with
    that status and ESPN error type instead. `roster` is the installation's
    team, each player with his ESPN status, and `injuries` the status any other
    read gives a player. `kickoffs` are the Jets' games, by week."""

    def pool_entry(player_id: int, injury: str | None) -> dict[str, Any]:
        name, position = {
            WILSON: ("Garrett Wilson", WIDE_RECEIVER),
            HALL: ("Breece Hall", RUNNING_BACK),
        }[player_id]
        return player(player_id, name, position=position, pro_team=JETS, injury=injury)

    def handle(request: httpx.Request) -> httpx.Response:
        views = request.url.params.get_list("view")
        for view, (status, error_type) in (refusal or {}).items():
            if view in views:
                return httpx.Response(
                    status,
                    json={
                        "messages": ["You are not authorized to view this."],
                        "details": [{"message": "", "type": error_type}],
                    },
                )
        if asked is not None:
            asked.extend(views)
        if "kona_league_communication" in views:
            window = json.loads(request.headers["X-Fantasy-Filter"])["topics"]
            newest_first = list(reversed(topics))
            page = newest_first[window["offset"] : window["offset"] + window["limit"]]
            return httpx.Response(200, json=feed(*page))
        if "kona_player_info" in views and players_unreadable:
            return httpx.Response(200, json={})
        if "kona_player_info" in views:
            return httpx.Response(
                200,
                json=players(
                    *(
                        pool_entry(one, (injuries or {}).get(one))
                        for one in (WILSON, HALL)
                    )
                ),
            )
        if "mRoster" in views:
            entries = [
                {
                    "lineupSlotId": 20,
                    "status": "NORMAL",
                    "playerPoolEntry": pool_entry(one, injury),
                }
                for one, injury in (roster or {}).items()
            ]
            return httpx.Response(200, json={"id": 1, "roster": {"entries": entries}})
        if "proTeamSchedules_wl" in views:
            schedule = pro_teams((JETS, "NYJ"))
            schedule["settings"]["proTeams"][0]["proGamesByScoringPeriod"] = {
                str(week): [
                    {
                        "id": week,
                        "scoringPeriodId": week,
                        "homeProTeamId": JETS,
                        "awayProTeamId": 1,
                        "date": int(kickoff.timestamp() * 1000),
                        "startTimeTBD": False,
                        "validForLocking": True,
                    }
                ]
                for week, kickoff in kickoffs
            }
            return httpx.Response(200, json=schedule)
        if "mTeam" in views:
            return httpx.Response(200, json=teams_body())
        if "mPendingTransactions" in views:
            return httpx.Response(200, json={"pendingTransactions": pending or []})
        if "mTransactions2" in views and history_unreadable:
            return httpx.Response(200, json={})
        if "mTransactions2" in views:
            # Each record answers for the scoring period it was filed in.
            period = int(request.url.params.get("scoringPeriodId", "3"))
            return httpx.Response(
                200,
                json={
                    "transactions": [
                        one for one in history or [] if one["scoringPeriodId"] == period
                    ]
                },
            )
        return httpx.Response(200, json=league_body())

    def connect() -> EspnHttpClient:
        clock = Clock()
        return EspnHttpClient(
            credentials=lambda: PAIR,
            transport=httpx.MockTransport(handle),
            telemetry=lambda record: None,
            sleep=clock.sleep,
            monotonic=clock.monotonic,
        )

    return connect


def _isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every path this reads, including the credential file: `serve`'s default
    client resolves that one from `HOME`, and a maintainer's own is there."""
    monkeypatch.setenv(CREDENTIALS_PATH_VARIABLE, str(tmp_path / "absent-cookies.json"))
    monkeypatch.setenv(
        OBSERVATIONS_PATH_VARIABLE, str(tmp_path / "observations.sqlite3")
    )
    monkeypatch.setenv(STATE_PATH_VARIABLE, str(tmp_path / "state.sqlite3"))


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    profile = tmp_path / "espn-profile.json"
    profile.write_text(
        json.dumps({"season": SEASON, "league_id": LEAGUE_ID, "team_id": 1})
    )
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(profile))
    _isolated(tmp_path, monkeypatch)
    # A refusal is checked by matching this pair's SWID to the stand-in team's owner.
    monkeypatch.setenv(CREDENTIALS_PATH_VARIABLE, str(tmp_path / "cookies.json"))
    install_credentials(PAIR)


FEED_HIDDEN = {"kona_league_communication": (401, "AUTH_COMMUNICATION_NOT_VISIBLE")}
REFUSED_PAIR = {**FEED_HIDDEN, "mSettings": (401, "AUTH_LEAGUE_NOT_VISIBLE")}


def collector(announced: list[Wake]) -> Deliver:
    async def deliver(wake: Wake) -> None:
        announced.append(wake)

    return deliver


def refusing(announced: list[Wake]) -> Deliver:
    """A delivery that admits nothing, so the checkpoint has nothing to advance
    on."""

    async def deliver(wake: Wake) -> None:
        announced.append(wake)
        raise DeliveryFailed("gateway down")

    return deliver


@pytest.mark.usefixtures("configured")
async def test_a_first_poll_announces_nothing_it_merely_found_there() -> None:
    # The feed returns its recent topics every time, so a restart that treats
    # them as new tells the owner about everything the league did lately.
    announced: list[Wake] = []

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)

    assert announced == []


@pytest.mark.usefixtures("configured")
async def test_a_move_that_appeared_between_polls_reaches_delivery_named() -> None:
    topics = [EXISTING]
    announced: list[Wake] = []

    async def add_one(_: float) -> None:
        topics.append(NEW)

    await serve(
        connect=league(topics),
        deliver=collector(announced),
        polls=2,
        sleep=add_one,
    )

    (wake,) = announced
    assert wake.subjects[FEED] == NEW_SUBJECTS
    assert '"Breece Hall" (RB, NYJ, 4685307)' in wake.message


@pytest.mark.usefixtures("configured")
async def test_everything_one_poll_found_arrives_as_one_message() -> None:
    # One injection per move would wake the agent once per move and have it
    # decide about each without seeing the rest.
    announced: list[Wake] = []
    later = add_and_drop(
        "later", team=1, added=4683243, dropped=4685307, at=HAPPENED_AT + 60_000
    )

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)
    await serve(
        connect=league([EXISTING, NEW, later]), deliver=collector(announced), polls=1
    )

    (wake,) = announced
    assert wake.subjects[FEED] == (*NEW_SUBJECTS, "later-add", "later-drop")


@pytest.mark.usefixtures("configured")
async def test_a_backlog_longer_than_one_page_is_announced_whole() -> None:
    # The feed answers a page at a time, newest first, so a read that stops at
    # the first page loses whatever an outage pushed past it.
    announced: list[Wake] = []
    backlog = [
        add_and_drop(
            f"move-{number}",
            team=1,
            added=4683243,
            dropped=4685307,
            at=HAPPENED_AT + number * 60_000,
        )
        for number in range(1, 31)
    ]

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)
    await serve(
        connect=league([EXISTING, *backlog]), deliver=collector(announced), polls=1
    )

    (wake,) = announced
    assert len(wake.subjects[FEED]) == 2 * len(backlog)


@pytest.mark.usefixtures("configured")
async def test_a_refused_backlog_is_offered_whole_past_newer_quiet_activity() -> None:
    # Recording the lineup change while the moves behind it went undelivered
    # would stop the next read at the first page, short of the older moves.
    refused: list[Wake] = []
    announced: list[Wake] = []
    backlog = [
        add_and_drop(
            f"move-{number}",
            team=1,
            added=4683243,
            dropped=4685307,
            at=HAPPENED_AT + number * 60_000,
        )
        for number in range(1, 31)
    ]
    lineup = topic(
        "lineup",
        message("lineup", LINEUP, target=4683243, source=20, to=1),
        at=HAPPENED_AT + 31 * 60_000,
    )
    later = [EXISTING, *backlog, lineup]

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)
    await serve(connect=league(later), deliver=refusing(refused), polls=1)
    await serve(connect=league(later), deliver=collector(announced), polls=1)

    (wake,) = announced
    assert len(wake.subjects[FEED]) == 2 * len(backlog)


@pytest.mark.usefixtures("configured")
async def test_an_offer_ending_in_the_history_reaches_delivery_once() -> None:
    # The first poll takes what the history already holds as known, so only an
    # ending that appears afterwards is news, and only once.
    announced: list[Wake] = []
    earlier = record("old", "TRADE_PROPOSAL", team=4, related="a", moves=((1, 4, 2),))
    ending = record(
        "pulled", "TRADE_PROPOSAL", team=2, related="b", moves=((4683243, 2, 1),)
    )

    await serve(
        connect=league([EXISTING], history=[earlier]),
        deliver=collector(announced),
        polls=1,
    )
    for _ in range(2):
        await serve(
            connect=league([EXISTING], history=[earlier, ending]),
            deliver=collector(announced),
            polls=1,
        )

    (wake,) = announced
    assert wake.subjects[OFFERS] == ("pulled",)
    assert FEED not in wake.subjects
    assert "withdrawn" in wake.message


@pytest.mark.usefixtures("configured")
async def test_an_ending_filed_in_the_week_just_closed_is_still_found() -> None:
    announced: list[Wake] = []
    ending = dict(
        record(
            "pulled", "TRADE_PROPOSAL", team=2, related="b", moves=((4683243, 2, 1),)
        ),
        scoringPeriodId=2,
    )

    await serve(
        connect=league([EXISTING], history=[]), deliver=collector(announced), polls=1
    )
    await serve(
        connect=league([EXISTING], history=[ending]),
        deliver=collector(announced),
        polls=1,
    )

    (wake,) = announced
    assert wake.subjects == {OFFERS: ("pulled",)}


@pytest.mark.usefixtures("configured")
async def test_an_unreadable_history_does_not_cost_the_feed() -> None:
    announced: list[Wake] = []

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)
    await serve(
        connect=league([EXISTING, NEW], history_unreadable=True),
        deliver=collector(announced),
        polls=1,
    )

    assert [wake.subjects[FEED] for wake in announced] == [NEW_SUBJECTS]


@pytest.mark.usefixtures("configured")
async def test_a_veto_vote_in_the_tally_reaches_delivery_once() -> None:
    # A vote already in the tally when the source is first read is known, not
    # news, and a later one is announced a single time.
    announced: list[Wake] = []

    def reviewing(**actions: str) -> list[dict[str, Any]]:
        return [
            record(
                "trade",
                "TRADE_ACCEPT",
                team=2,
                status="PENDING",
                moves=((4683243, 2, 3), (4685307, 3, 2)),
                processed=HAPPENED_AT + 86_400_000,
                actions=actions,
            )
        ]

    await serve(
        connect=league([EXISTING], pending=reviewing(**{"4": "VETOED"})),
        deliver=collector(announced),
        polls=1,
    )
    for _ in range(2):
        await serve(
            connect=league(
                [EXISTING], pending=reviewing(**{"4": "VETOED", "1": "VETOED"})
            ),
            deliver=collector(announced),
            polls=1,
        )

    (wake,) = announced
    assert wake.subjects == {VOTES: ("trade:1",)}


@pytest.mark.usefixtures("configured")
async def test_a_refused_pair_is_said_once_and_its_return_once() -> None:
    # A standing fault is said when it begins and when it clears, so a refusal
    # announced on every poll, or again after a restart, is noise.
    announced: list[Wake] = []

    async def no_wait(_: float) -> None:
        pass

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)
    await serve(
        connect=league([EXISTING], refusal=REFUSED_PAIR),
        deliver=collector(announced),
        polls=3,
        sleep=no_wait,
    )
    await serve(
        connect=league([EXISTING], refusal=REFUSED_PAIR),
        deliver=collector(announced),
        polls=1,
    )
    for _ in range(2):
        await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)

    assert [wake.subjects for wake in announced] == [
        {CREDENTIALS: ("refused:1",)},
        {CREDENTIALS: ("restored:1",)},
    ]
    assert "stopped working" in announced[0].message
    assert "again" in announced[1].message


@pytest.mark.usefixtures("configured")
async def test_a_pair_refused_again_after_recovering_is_said_again() -> None:
    announced: list[Wake] = []

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)
    for _ in range(2):
        await serve(
            connect=league([EXISTING], refusal=REFUSED_PAIR),
            deliver=collector(announced),
            polls=1,
        )
        await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)

    assert [wake.subjects[CREDENTIALS] for wake in announced] == [
        ("refused:1",),
        ("restored:1",),
        ("refused:2",),
        ("restored:2",),
    ]


@pytest.mark.usefixtures("configured")
async def test_what_happened_while_refused_arrives_with_the_recovery() -> None:
    # One message per poll, and the checkpoint held still through the refusal,
    # so the move made meanwhile is still news.
    announced: list[Wake] = []

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)
    await serve(
        connect=league([EXISTING, NEW], refusal=REFUSED_PAIR),
        deliver=collector(announced),
        polls=1,
    )
    await serve(connect=league([EXISTING, NEW]), deliver=collector(announced), polls=1)

    _, recovered = announced
    assert recovered.subjects == {
        CREDENTIALS: ("restored:1",),
        FEED: NEW_SUBJECTS,
    }
    assert '"Breece Hall" (RB, NYJ, 4685307)' in recovered.message


@pytest.mark.usefixtures("configured")
async def test_a_refusal_the_gateway_did_not_admit_is_offered_again() -> None:
    refused: list[Wake] = []
    announced: list[Wake] = []

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)
    await serve(
        connect=league([EXISTING], refusal=REFUSED_PAIR),
        deliver=refusing(refused),
        polls=1,
    )
    await serve(
        connect=league([EXISTING], refusal=REFUSED_PAIR),
        deliver=collector(announced),
        polls=1,
    )

    assert [wake.subjects for wake in announced] == [{CREDENTIALS: ("refused:1",)}]


@pytest.mark.parametrize(
    "refusal",
    [
        # The league still opens, so the feed's refusal is about the feed.
        FEED_HIDDEN,
        {"kona_league_communication": (403, "AUTH_LEAGUE_NOT_VISIBLE")},
    ],
)
@pytest.mark.usefixtures("configured")
async def test_a_refusal_a_healthy_pair_explains_says_nothing(
    refusal: Mapping[str, tuple[int, str]],
) -> None:
    announced: list[Wake] = []

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)
    await serve(
        connect=league([EXISTING], refusal=refusal),
        deliver=collector(announced),
        polls=1,
    )

    assert announced == []


@pytest.mark.usefixtures("configured")
async def test_settings_changed_before_they_were_read_are_not_news(
    tmp_path: Path,
) -> None:
    # Dropping the settings source leaves a feed source established without one.
    announced: list[Wake] = []
    old = topic(
        "old",
        message("old", REVISION_HOURS_CHANGED, target=0, to=24),
        kind="ACTIVITY_SETTINGS",
        at=HAPPENED_AT - 60_000,
    )
    later = topic(
        "later",
        message("later", REVISION_HOURS_CHANGED, target=0, to=12),
        kind="ACTIVITY_SETTINGS",
        at=HAPPENED_AT + 60_000,
    )
    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)
    with sqlite3.connect(tmp_path / "observations.sqlite3") as kept:
        kept.execute("DELETE FROM event_sources WHERE source LIKE 'espn.settings:%'")

    await serve(connect=league([old, EXISTING]), deliver=collector(announced), polls=1)
    await serve(
        connect=league([old, EXISTING, later]), deliver=collector(announced), polls=1
    )

    (wake,) = announced
    assert wake.subjects == {SETTINGS: ("later",)}


@pytest.mark.usefixtures("configured")
async def test_a_move_the_names_could_not_be_read_for_is_offered_again() -> None:
    # The players named are read before anything is sent, and a failure there
    # must leave the move unrecorded rather than lose it.
    announced: list[Wake] = []

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)
    await serve(
        connect=league([EXISTING, NEW], players_unreadable=True),
        deliver=collector(announced),
        polls=1,
    )
    await serve(connect=league([EXISTING, NEW]), deliver=collector(announced), polls=1)

    assert [wake.subjects[FEED] for wake in announced] == [NEW_SUBJECTS]


@pytest.mark.usefixtures("configured")
async def test_a_move_that_landed_while_the_service_was_down_is_announced() -> None:
    # A restart that adopted whatever ESPN then showed would lose everything
    # that happened while the process was stopped, which is the whole of what
    # the kept checkpoint is for.
    announced: list[Wake] = []

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)
    await serve(connect=league([EXISTING, NEW]), deliver=collector(announced), polls=1)

    assert [wake.subjects[FEED] for wake in announced] == [NEW_SUBJECTS]


@pytest.mark.usefixtures("configured")
async def test_a_restart_does_not_re_announce_what_was_already_delivered() -> None:
    announced: list[Wake] = []

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)
    await serve(connect=league([EXISTING, NEW]), deliver=collector(announced), polls=1)
    await serve(connect=league([EXISTING, NEW]), deliver=collector(announced), polls=1)

    assert [wake.subjects[FEED] for wake in announced] == [NEW_SUBJECTS]


@pytest.mark.usefixtures("configured")
async def test_an_event_the_gateway_refused_is_offered_again() -> None:
    # Send before save: an injection that was never admitted ran no turn, so
    # the checkpoint must not move past it.
    refused: list[Wake] = []
    announced: list[Wake] = []

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)
    await serve(connect=league([EXISTING, NEW]), deliver=refusing(refused), polls=1)
    await serve(connect=league([EXISTING, NEW]), deliver=collector(announced), polls=1)

    assert [wake.subjects[FEED] for wake in refused] == [NEW_SUBJECTS]
    assert [wake.subjects[FEED] for wake in announced] == [NEW_SUBJECTS]


@pytest.mark.usefixtures("configured")
async def test_rebinding_to_another_league_does_not_inject_its_whole_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The checkpoint's subjects belong to one league. A source established
    # under a name that ignored the league would find every id in the new one
    # unseen, and announce its recent activity as news.
    announced: list[Wake] = []

    await serve(connect=league([EXISTING]), deliver=collector(announced), polls=1)

    rebound = tmp_path / "espn-profile.json"
    rebound.write_text(
        json.dumps({"season": SEASON, "league_id": LEAGUE_ID + 1, "team_id": 1})
    )
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(rebound))
    await serve(connect=league([NEW]), deliver=collector(announced), polls=1)

    assert announced == []


@pytest.mark.usefixtures("configured")
async def test_a_poll_reads_the_surfaces_kept_for_the_record_as_well() -> None:
    # Nothing consumes four of these six reads on a quiet poll, so a tidy-up
    # that drops them fails no test and stops the record accumulating.
    asked: list[str] = []

    await serve(connect=league([EXISTING], asked), deliver=collector([]), polls=1)

    assert set(asked) == {
        "kona_league_communication",
        "mTransactions2",
        "mSettings",
        "mTeam",
        "mStandings",
        "mPendingTransactions",
        "mRoster",
        # Which games could be ending, for their projection snapshots.
        "proTeamSchedules_wl",
    }


@pytest.mark.usefixtures("configured")
async def test_a_rostered_players_status_change_reaches_delivery_once() -> None:
    # The first poll finds the roster as it stands, which is no news.
    announced: list[Wake] = []

    await serve(
        connect=league([EXISTING], roster={HALL: "QUESTIONABLE"}),
        deliver=collector(announced),
        polls=1,
    )
    for _ in range(2):
        await serve(
            connect=league([EXISTING], roster={HALL: "OUT"}),
            deliver=collector(announced),
            polls=1,
        )

    (wake,) = announced
    assert wake.subjects == {STATUS: (f"{HALL}:2:OUT",)}
    assert '"Breece Hall" (RB, NYJ, 4685307): questionable → out' in wake.message


@pytest.mark.usefixtures("configured")
async def test_the_target_of_a_pending_claim_is_watched() -> None:
    announced: list[Wake] = []
    claim = record(
        "claim",
        "WAIVER",
        team=1,
        status="PENDING",
        moves=((WILSON, 0, 1), (HALL, 1, 0)),
    )

    for status in ("QUESTIONABLE", "OUT"):
        await serve(
            connect=league(
                [EXISTING],
                pending=[claim],
                roster={HALL: "ACTIVE"},
                injuries={WILSON: status},
            ),
            deliver=collector(announced),
            polls=1,
        )

    (wake,) = announced
    assert wake.subjects == {STATUS: (f"{WILSON}:2:OUT",)}


@pytest.mark.usefixtures("configured")
async def test_a_status_change_and_a_move_found_together_are_one_message() -> None:
    announced: list[Wake] = []

    await serve(
        connect=league([EXISTING], roster={HALL: "QUESTIONABLE"}),
        deliver=collector(announced),
        polls=1,
    )
    await serve(
        connect=league([EXISTING, NEW], roster={HALL: "OUT"}),
        deliver=collector(announced),
        polls=1,
    )

    (wake,) = announced
    assert wake.subjects == {FEED: NEW_SUBJECTS, STATUS: (f"{HALL}:2:OUT",)}


@pytest.mark.usefixtures("configured")
async def test_a_status_change_the_gateway_refused_is_offered_again() -> None:
    refused: list[Wake] = []
    announced: list[Wake] = []

    await serve(
        connect=league([EXISTING], roster={HALL: "QUESTIONABLE"}),
        deliver=collector(announced),
        polls=1,
    )
    await serve(
        connect=league([EXISTING], roster={HALL: "OUT"}),
        deliver=refusing(refused),
        polls=1,
    )
    await serve(
        connect=league([EXISTING], roster={HALL: "OUT"}),
        deliver=collector(announced),
        polls=1,
    )

    assert [wake.subjects for wake in announced] == [{STATUS: (f"{HALL}:2:OUT",)}]


REPORT_WEEK = 7
SEASON_GAMES = (
    (1, datetime(2026, 9, 13, 17, 0, tzinfo=UTC)),
    (REPORT_WEEK, datetime(2026, 10, 25, 17, 0, tzinfo=UTC)),
)
FIRST_CHECK = datetime(2026, 10, 21, 20, 20, tzinfo=UTC)
"""Five minutes after the Wednesday 4:15 p.m. Eastern check."""

SECOND_CHECK = datetime(2026, 10, 21, 21, 35, tzinfo=UTC)
"""Five minutes after the 5:30 p.m. one."""


def report_page(practice: str, game: str) -> str:
    return fixtures.page(
        fixtures.strip(("NYJ", "Jets"), ("ATL", "Falcons")),
        fixtures.club(
            "Jets",
            fixtures.row(
                player="Breece Hall",
                slug="breece-hall",
                position="RB",
                injury="Ankle",
                practice=practice,
                game=game,
            ),
        ),
        week=REPORT_WEEK,
    )


def nfl_com(document: str, asked: list[str]) -> Callable[[], PageClient]:
    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        return httpx.Response(200, text=document)

    return lambda: PageClient(httpx.AsyncClient(transport=httpx.MockTransport(answer)))


async def report_poll(
    deliver: Deliver, at: datetime, document: str, asked: list[str]
) -> None:
    await serve(
        connect=league(
            [EXISTING], roster={HALL: "QUESTIONABLE"}, kickoffs=SEASON_GAMES
        ),
        deliver=deliver,
        polls=1,
        pages=nfl_com(document, asked),
        now=lambda: at,
    )


LIMITED = "Limited Participation in Practice"
SAT_OUT = "Did Not Participate In Practice"


@pytest.mark.usefixtures("configured")
async def test_a_report_row_that_changed_between_checks_reaches_delivery_once() -> None:
    announced: list[Wake] = []
    asked: list[str] = []

    await report_poll(
        collector(announced), FIRST_CHECK, report_page(LIMITED, ""), asked
    )
    for _ in range(2):
        await report_poll(
            collector(announced),
            SECOND_CHECK,
            report_page(SAT_OUT, "Questionable"),
            asked,
        )

    (wake,) = announced
    assert wake.subjects[INJURY_REPORT] == (
        f"{HALL}:2:{REPORT_WEEK}:did_not_participate:questionable",
    )
    assert (
        '"Breece Hall" (RB, NYJ, 4685307): limited practice, no designation'
        ' → did not practice, questionable ("Ankle")'
    ) in wake.message
    # One read per scheduled check, not one per poll.
    assert (
        asked == [f"https://www.nfl.com/injuries/league/{SEASON}/REG{REPORT_WEEK}"] * 2
    )


@pytest.mark.usefixtures("configured")
async def test_a_report_change_the_gateway_refused_is_read_and_offered_again() -> None:
    refused: list[Wake] = []
    announced: list[Wake] = []
    asked: list[str] = []
    changed = report_page(SAT_OUT, "Questionable")

    await report_poll(
        collector(announced), FIRST_CHECK, report_page(LIMITED, ""), asked
    )
    await report_poll(refusing(refused), SECOND_CHECK, changed, asked)
    await report_poll(collector(announced), SECOND_CHECK, changed, asked)

    (wake,) = announced
    assert wake.subjects.keys() == {INJURY_REPORT, REPORT_CHECKS}
    assert len(asked) == 3


async def test_a_deployment_with_no_league_yet_waits_instead_of_failing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The host installs this service before the owner has connected anything.
    # A run that exits there is restarted until systemd gives up on the unit,
    # and nothing polls again.
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(tmp_path / "absent.json"))
    _isolated(tmp_path, monkeypatch)

    await serve(deliver=collector([]), polls=1)


@pytest.mark.usefixtures("configured")
async def test_a_state_file_this_build_cannot_open_costs_a_poll_not_the_process(
    tmp_path: Path,
) -> None:
    # Composing the client before the loop would put this outside the handler,
    # and systemd stops restarting a unit that fails five times in ten seconds.
    def refuse() -> EspnHttpClient:
        raise UnknownSchema("state schema version 9")

    await serve(connect=refuse, deliver=collector([]), polls=1)
