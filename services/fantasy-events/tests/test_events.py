"""Detection and wording failures that either spam the owner, say nothing, or
send the agent to a tool to find out what happened."""

from datetime import UTC, datetime
from typing import Any

from espn_fantasy import ProTeam
from espn_fantasy.activity import parse_activity
from espn_fantasy.players import parse_players
from espn_fantasy.teams import parse_teams
from fantasy_events.events import (
    Names,
    compose,
    named_players,
    passed_over,
    unannounced,
)
from league_feed import (
    FALCONS,
    HAPPENED_AT,
    JETS,
    LINEUP,
    RUNNING_BACK,
    TRADE_ACCEPTED,
    TRADE_EXECUTED,
    TRADE_OFFERED,
    TRADE_VETO_VOTE,
    WAIVER_ADD,
    WAIVER_DROP,
    WIDE_RECEIVER,
    add_and_drop,
    feed,
    message,
    player,
    players,
    team,
    teams,
    topic,
)

ADDED = 4683243
DROPPED = 4685307
SEEN_AT = datetime(2026, 10, 4, 17, 10, tzinfo=UTC)


def read(*topics: dict[str, Any]) -> Any:
    return parse_activity(feed(*topics))


NAMES = Names(
    teams={
        one.team_id: one
        for one in parse_teams(teams(team(1, "Gridiron Ghosts"), team(4, "Sandbox")))
    },
    players={
        one.player_id: one
        for one in parse_players(
            players(
                player(ADDED, "Garrett Wilson", position=WIDE_RECEIVER, pro_team=JETS),
                player(
                    DROPPED, "Bijan Robinson", position=RUNNING_BACK, pro_team=FALCONS
                ),
            )
        )
    },
    pro_teams={
        JETS: ProTeam(team_id=JETS, abbrev="NYJ", bye_week=9),
        FALCONS: ProTeam(team_id=FALCONS, abbrev="ATL", bye_week=5),
    },
)


def test_a_message_already_seen_is_not_announced_twice() -> None:
    # The feed returns its recent topics on every poll, so anything that does
    # not remember what it read announces them every five minutes.
    pickup = add_and_drop("pickup", team=4, added=ADDED, dropped=DROPPED)

    assert unannounced(read(pickup), {"pickup-add", "pickup-drop"}) == ()


def test_a_pickup_is_one_change_naming_both_halves() -> None:
    (change,) = unannounced(
        read(add_and_drop("pickup", team=4, added=ADDED, dropped=DROPPED)), set()
    )

    assert [one.message_id for one in change.messages] == ["pickup-add", "pickup-drop"]


def test_only_adds_drops_and_executed_trades_wake_the_agent() -> None:
    # A granted claim reaches the agent through the check scheduled after the
    # waiver run, a lineup change is the owner's own business, and every stage
    # of a trade short of executing is a later event of its own.
    quiet = [
        topic("claim", message("claim-add", WAIVER_ADD, target=ADDED, to=4)),
        topic("claim-drop", message("claim-drop", WAIVER_DROP, target=DROPPED, to=4)),
        topic("lineup", message("lineup", LINEUP, target=ADDED, source=20, to=4)),
        topic("offer", message("offer", TRADE_OFFERED, target=ADDED, source=4, to=1)),
        topic(
            "accept", message("accept", TRADE_ACCEPTED, target=ADDED, source=4, to=1)
        ),
        topic("veto", message("veto", TRADE_VETO_VOTE, target=ADDED, source=4, to=1)),
    ]

    assert unannounced(read(*quiet), set()) == ()


def test_what_wakes_nothing_is_offered_for_recording_and_the_rest_is_not() -> None:
    # Unrecorded, a lineup change makes every later read page back past it, and
    # an offer still in the feed when offers start waking the agent arrives as
    # news.
    lineup = topic("lineup", message("lineup", LINEUP, target=ADDED, source=20, to=4))
    pickup = add_and_drop("pickup", team=4, added=ADDED, dropped=DROPPED)

    assert passed_over(read(lineup, pickup), set()) == ("lineup",)
    assert passed_over(read(lineup, pickup), {"lineup"}) == ()


def test_changes_are_announced_oldest_first() -> None:
    # The feed lists newest first, and the agent reads a list top to bottom.
    newer = add_and_drop("newer", team=4, added=ADDED, dropped=DROPPED)
    older = add_and_drop(
        "older", team=1, added=DROPPED, dropped=ADDED, at=HAPPENED_AT - 60_000
    )

    changes = unannounced(read(newer, older), set())

    assert [change.messages[0].message_id for change in changes] == [
        "older-add",
        "newer-add",
    ]


def test_detection_leaves_marking_seen_to_whoever_delivers() -> None:
    # A change marked seen before it is delivered is one a failed delivery
    # loses for good.
    seen: set[str] = set()

    unannounced(
        read(add_and_drop("pickup", team=4, added=ADDED, dropped=DROPPED)), seen
    )

    assert seen == set()


def test_a_pickup_names_the_team_and_each_player_as_the_tools_take_them() -> None:
    # Without the ids the agent has to look the move up before it can act on
    # it, which is the call this message exists to save.
    changes = unannounced(
        read(add_and_drop("pickup", team=4, added=ADDED, dropped=DROPPED)), set()
    )

    line = compose(changes, seen_at=SEEN_AT, names=NAMES).message.splitlines()[1]

    assert '"Sandbox" (team 4)' in line
    assert '"Garrett Wilson" (WR, NYJ, 4683243)' in line
    assert '"Bijan Robinson" (RB, ATL, 4685307)' in line
    assert line.index("Garrett Wilson") < line.index("Bijan Robinson")


def test_an_executed_trade_names_where_each_player_went() -> None:
    # A leg lost or reversed here is a roster the agent believes a rival has
    # and it does not.
    trade = topic(
        "trade",
        message("trade-1", TRADE_EXECUTED, target=ADDED, source=1, to=4),
        message("trade-2", TRADE_EXECUTED, target=DROPPED, source=4, to=1),
    )

    text = compose(
        unannounced(read(trade), set()), seen_at=SEEN_AT, names=NAMES
    ).message

    assert (
        '"Garrett Wilson" (WR, NYJ, 4683243) from "Gridiron Ghosts" (team 1)'
        ' to "Sandbox" (team 4)'
    ) in text
    assert (
        '"Bijan Robinson" (RB, ATL, 4685307) from "Sandbox" (team 4)'
        ' to "Gridiron Ghosts" (team 1)'
    ) in text


def test_a_player_the_read_did_not_return_is_still_named_by_id() -> None:
    stranger = 9999999
    changes = unannounced(
        read(add_and_drop("pickup", team=4, added=stranger, dropped=DROPPED)), set()
    )

    assert (
        f"player {stranger}" in compose(changes, seen_at=SEEN_AT, names=NAMES).message
    )


def test_every_player_named_is_read_once() -> None:
    changes = unannounced(
        read(
            add_and_drop("one", team=4, added=ADDED, dropped=DROPPED),
            add_and_drop("two", team=1, added=DROPPED, dropped=ADDED),
        ),
        set(),
    )

    assert named_players(changes) == (ADDED, DROPPED)


def test_the_key_names_the_same_messages_alike_whatever_their_order() -> None:
    # A retry that built a different key would run a second turn for the same
    # news while the first is still live.
    first = add_and_drop("first", team=4, added=ADDED, dropped=DROPPED)
    second = add_and_drop(
        "second", team=1, added=DROPPED, dropped=ADDED, at=HAPPENED_AT - 60_000
    )

    one = compose(unannounced(read(first, second), set()), seen_at=SEEN_AT, names=NAMES)
    other = compose(
        unannounced(read(second, first), set()), seen_at=SEEN_AT, names=NAMES
    )
    alone = compose(unannounced(read(first), set()), seen_at=SEEN_AT, names=NAMES)

    assert one.key == other.key
    assert one.key != alone.key
    assert set(one.subjects) == {"first-add", "first-drop", "second-add", "second-drop"}
