"""Detection and wording failures that either spam the owner, say nothing, or
send the agent to a tool to find out what happened."""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from espn_fantasy import ProTeam, trades_under_review
from espn_fantasy.activity import parse_activity
from espn_fantasy.players import parse_players
from espn_fantasy.teams import parse_teams
from espn_fantasy.transactions import parse_transactions
from fantasy_data import InjuryReport, ReportState
from fantasy_events.events import (
    FEED,
    INJURY_REPORT,
    OFFERS,
    STATUS,
    VOTES,
    Ending,
    Names,
    compose,
    named_players,
    offers_ended,
    passed_over,
    report_changes,
    status_changes,
    unannounced,
    veto_votes,
    watched_in,
)
from fantasy_state import (
    AvailabilityAuthority,
    GameDesignation,
    PracticeParticipation,
    SourceAttribution,
    WeeklyInjuryReport,
)
from league_feed import (
    DRAFT_DATE_CHANGED,
    DROP_ALONE,
    FALCONS,
    HAPPENED_AT,
    JETS,
    LEAGUE_MANAGER_VETO,
    LINEUP,
    MEMBER,
    REVISION_HOURS_CHANGED,
    RIVAL,
    RUNNING_BACK,
    TEAM_DIVISION_CHANGED,
    TRADE_ACCEPTED,
    TRADE_EXECUTED,
    TRADE_OFFERED,
    TRADE_PROCESSOR,
    TRADE_VETO_VOTE,
    WAIVER_ADD,
    WAIVER_DROP,
    WIDE_RECEIVER,
    add_and_drop,
    feed,
    message,
    player,
    players,
    record,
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
        for one in parse_teams(
            teams(team(1, "Gridiron Ghosts", RIVAL), team(4, "Sandbox", MEMBER))
        )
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
    under_review=(),
    veto_votes_required=1,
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


def test_a_drop_with_no_add_is_announced_as_the_team_s_drop() -> None:
    """ESPN files it under an id of its own, with the team where no other drop
    puts it, so a reader of add-and-drop pairs alone never hears of it."""
    alone = topic(
        "drop",
        message("drop", DROP_ALONE, target=DROPPED, source=20, to=-1) | {"for": 4},
    )

    line = compose(
        unannounced(read(alone), set()), seen_at=SEEN_AT, names=NAMES
    ).message.splitlines()[1]

    assert '"Sandbox" (team 4): dropped "Bijan Robinson" (RB, ATL, 4685307)' in line


def test_claims_and_lineup_changes_wake_nothing() -> None:
    # A lineup change is the owner's own business.
    quiet = [
        topic("claim", message("claim-add", WAIVER_ADD, target=ADDED, to=4)),
        topic("claim-drop", message("claim-drop", WAIVER_DROP, target=DROPPED, to=4)),
        topic("lineup", message("lineup", LINEUP, target=ADDED, source=20, to=4)),
    ]

    assert unannounced(read(*quiet), set()) == ()


def test_every_stage_of_a_trade_and_every_setting_wakes_the_agent() -> None:
    loud = [
        topic("offer", message("offer", TRADE_OFFERED, target=ADDED, source=4, to=1)),
        topic(
            "accept", message("accept", TRADE_ACCEPTED, target=ADDED, source=4, to=1)
        ),
        topic("veto", message("veto", TRADE_VETO_VOTE, target=ADDED, source=4, to=1)),
        topic(
            "review",
            message("review", REVISION_HOURS_CHANGED, target=0, to=24),
            kind="ACTIVITY_SETTINGS",
        ),
    ]

    assert len(unannounced(read(*loud), set())) == len(loud)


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
    assert set(one.subjects[FEED]) == {
        "first-add",
        "first-drop",
        "second-add",
        "second-drop",
    }


REVIEW_ENDS = HAPPENED_AT + 24 * 3_600_000
TRADED = ((ADDED, 1, 4), (DROPPED, 4, 1))


def trade_topic(topic_id: str, message_type_id: int, *, author: str = RIVAL) -> Any:
    return topic(
        topic_id,
        *(
            message(
                f"{topic_id}-{player_id}",
                message_type_id,
                target=player_id,
                source=source,
                to=destination,
                author=author,
            )
            for player_id, source, destination in TRADED
        ),
    )


def history(*records: dict[str, Any]) -> Any:
    return parse_transactions({"transactions": list(records)})


def reviewing(**actions: str) -> Names:
    pending = history(
        record(
            "offer",
            "TRADE_ACCEPT",
            team=4,
            status="PENDING",
            moves=TRADED,
            processed=REVIEW_ENDS,
            actions=actions,
        )
    )
    return replace(
        NAMES, under_review=trades_under_review(pending), veto_votes_required=2
    )


def line_for(*topics: Any, names: Names = NAMES) -> str:
    changes = unannounced(read(*topics), set())
    return compose(changes, seen_at=SEEN_AT, names=names).message


def test_an_offer_names_who_made_it_and_where_each_player_would_go() -> None:
    text = line_for(trade_topic("offer", TRADE_OFFERED))

    assert 'trade offered by "Gridiron Ghosts" (team 1)' in text
    assert '"Garrett Wilson" (WR, NYJ, 4683243) from "Gridiron Ghosts" (team 1)' in text


def test_an_acceptance_says_when_the_review_ends() -> None:
    text = line_for(trade_topic("accept", TRADE_ACCEPTED), names=reviewing())

    assert "trade accepted" in text
    assert "review ends Mon 2026-10-05 17:08 UTC" in text


def test_a_vote_short_of_the_threshold_is_read_from_the_tally() -> None:
    names = reviewing(**{"3": "VETOED", "1": "ACCEPTED"})

    votes = veto_votes(names.under_review or (), set())
    wake = compose((), (), votes, seen_at=SEEN_AT, names=names)

    assert [vote.team_id for vote in votes] == [3]
    assert "veto vote by team 3 against a trade under review" in wake.message
    assert "1 of 2 votes needed, review ends Mon 2026-10-05 17:08 UTC" in wake.message
    assert wake.subjects == {VOTES: ("offer:3",)}


def test_a_vote_already_announced_is_not_announced_again() -> None:
    names = reviewing(**{"3": "VETOED"})

    assert veto_votes(names.under_review or (), {"offer:3"}) == ()


def test_the_deciding_vote_is_the_veto() -> None:
    text = line_for(trade_topic("veto", TRADE_VETO_VOTE))

    assert 'trade vetoed, the deciding vote by "Gridiron Ghosts" (team 1)' in text


def test_a_league_manager_s_veto_is_not_told_as_a_vote() -> None:
    vetoed = topic(
        "veto",
        message(
            "veto", LEAGUE_MANAGER_VETO, target=ADDED, source=4, to=1, author=RIVAL
        ),
    )

    text = line_for(vetoed)

    assert 'trade vetoed by the league manager, "Gridiron Ghosts" (team 1)' in text
    assert "vote" not in text


def test_a_setting_names_what_changed_and_both_values() -> None:
    change = topic(
        "review",
        message(
            "review", REVISION_HOURS_CHANGED, target=0, source=24, to=0, author=RIVAL
        ),
        kind="ACTIVITY_SETTINGS",
    )

    text = line_for(change)

    assert 'league settings changed by "Gridiron Ghosts" (team 1)' in text
    assert "TRADE_SETTINGS_REVISION_HOURS_CHANGE from 24 to 0" in text


OWNERS_OFFER = ((ADDED, 4, 1), (DROPPED, 1, 4))


def test_the_owners_offer_declined_is_announced() -> None:
    ended = offers_ended(
        history(
            record(
                "copy", "TRADE_PROPOSAL", team=4, related="offer", moves=OWNERS_OFFER
            ),
            record("no", "TRADE_DECLINE", team=1, status="EXECUTED", related="offer"),
        ),
        set(),
        team_id=4,
    )

    assert [(one.ending, one.record.transaction_id) for one in ended] == [
        (Ending.DECLINED, "copy")
    ]


def test_the_owner_turning_an_offer_down_is_not_announced_to_them() -> None:
    ended = offers_ended(
        history(
            record("copy", "TRADE_PROPOSAL", team=1, related="offer", moves=TRADED),
            record("no", "TRADE_DECLINE", team=4, status="EXECUTED", related="offer"),
        ),
        set(),
        team_id=4,
    )

    assert ended == ()


def test_a_withdrawal_and_a_lapse_are_told_apart_by_who_wrote_them() -> None:
    ended = offers_ended(
        history(
            record("pulled", "TRADE_PROPOSAL", team=1, related="one", moves=TRADED),
            record(
                "expired",
                "TRADE_PROPOSAL",
                team=4,
                member=TRADE_PROCESSOR,
                related="two",
                moves=OWNERS_OFFER,
                at=HAPPENED_AT + 1,
                expires=HAPPENED_AT,
            ),
        ),
        set(),
        team_id=4,
    )

    assert [one.ending for one in ended] == [Ending.WITHDRAWN, Ending.LAPSED]


def test_an_offer_between_two_other_teams_is_not_the_owners_business() -> None:
    # The history shows another team's offers through their withdrawals.
    elsewhere = ((ADDED, 1, 3), (DROPPED, 3, 1))

    ended = offers_ended(
        history(
            record("pulled", "TRADE_PROPOSAL", team=1, related="x", moves=elsewhere)
        ),
        set(),
        team_id=4,
    )

    assert ended == ()


def test_an_ending_already_announced_is_not_announced_again() -> None:
    ended = offers_ended(
        history(record("pulled", "TRADE_PROPOSAL", team=1, related="x", moves=TRADED)),
        {"pulled"},
        team_id=4,
    )

    assert ended == ()


def test_an_ending_names_both_teams_and_how_it_ended() -> None:
    ended = offers_ended(
        history(
            record(
                "expired",
                "TRADE_PROPOSAL",
                team=4,
                member=TRADE_PROCESSOR,
                related="two",
                moves=OWNERS_OFFER,
                expires=HAPPENED_AT,
            )
        ),
        set(),
        team_id=4,
    )

    wake = compose((), ended, seen_at=SEEN_AT, names=NAMES)

    assert (
        'offer from "Sandbox" (team 4) to "Gridiron Ghosts" (team 1) lapsed'
        in wake.message
    )
    assert wake.subjects == {OFFERS: ("expired",)}


def test_espn_cancelling_an_offer_before_it_expires_is_not_a_lapse() -> None:
    ended = offers_ended(
        history(
            record(
                "cancelled",
                "TRADE_PROPOSAL",
                team=4,
                member=TRADE_PROCESSOR,
                related="two",
                moves=OWNERS_OFFER,
                expires=HAPPENED_AT + 3_600_000,
            )
        ),
        set(),
        team_id=4,
    )

    assert [one.ending for one in ended] == [Ending.CANCELLED]


def test_an_acceptance_with_no_trade_to_match_claims_no_review_state() -> None:
    # Saying the trade is no longer under review when the match merely failed
    # would tell the agent something false.
    text = line_for(trade_topic("accept", TRADE_ACCEPTED))

    assert "review" not in text.replace("trade accepted", "")


def test_a_draft_date_change_gives_both_instants_as_times() -> None:
    change = topic(
        "draft",
        message(
            "draft", DRAFT_DATE_CHANGED, target=0, source=HAPPENED_AT, to=REVIEW_ENDS
        ),
        kind="ACTIVITY_SETTINGS",
    )

    text = line_for(change)

    assert "from Sun 2026-10-04 17:08 UTC to Mon 2026-10-05 17:08 UTC" in text


def test_a_team_moved_between_divisions_names_the_team() -> None:
    change = topic(
        "division",
        message("division", TEAM_DIVISION_CHANGED, target=4, source="SBX", to=1),
        kind="ACTIVITY_SETTINGS",
    )

    assert 'TEAM_DIVISION_CHANGE: "Sandbox" (team 4) to division 1' in line_for(change)


def wilson(injury: str | None) -> Any:
    (one,) = parse_players(
        players(
            player(
                ADDED,
                "Garrett Wilson",
                position=WIDE_RECEIVER,
                pro_team=JETS,
                injury=injury,
            )
        )
    )
    return one


def test_a_player_first_read_is_kept_without_being_announced() -> None:
    changes, quiet = status_changes([wilson("OUT")], (), watched={ADDED})

    assert changes == ()
    assert quiet == (f"{ADDED}:1:OUT",)


def test_a_status_that_moved_is_announced_and_one_that_held_is_not() -> None:
    held = status_changes([wilson("OUT")], [f"{ADDED}:1:OUT"], watched={ADDED})
    (change,), quiet = status_changes(
        [wilson("OUT")], [f"{ADDED}:1:QUESTIONABLE"], watched={ADDED}
    )

    assert held == ((), ())
    assert (change.before, change.after, change.subject) == (
        "QUESTIONABLE",
        "OUT",
        f"{ADDED}:2:OUT",
    )
    assert quiet == ()


def test_a_status_returning_to_an_earlier_one_is_still_a_change() -> None:
    # A player ruled out in his game reads questionable again once it ends,
    # and that second questionable is next week's.
    seen = [f"{ADDED}:1:QUESTIONABLE", f"{ADDED}:2:OUT"]

    (change,), _ = status_changes([wilson("QUESTIONABLE")], seen, watched={ADDED})

    assert (change.before, change.after) == ("OUT", "QUESTIONABLE")


def test_a_designation_disappearing_is_a_change_and_not_a_return_to_health() -> None:
    (change,), _ = status_changes(
        [wilson(None)], [f"{ADDED}:1:QUESTIONABLE"], watched={ADDED}
    )

    assert change.after == "absent"


def test_a_player_watched_again_starts_afresh() -> None:
    # Dropped while questionable and picked up weeks later healthy, he would
    # otherwise arrive with a change that happened while nobody watched.
    _, dropped = status_changes([], [f"{ADDED}:1:QUESTIONABLE"], watched=set())
    changes, quiet = status_changes(
        [wilson("ACTIVE")], [f"{ADDED}:1:QUESTIONABLE", *dropped], watched={ADDED}
    )

    assert dropped == (f"{ADDED}:2:unwatched",)
    assert changes == ()
    assert quiet == (f"{ADDED}:3:ACTIVE",)


def test_nobody_stops_being_watched_where_the_watched_set_is_unknown() -> None:
    # With the pending view unread, a claim's target only looks unwatched.
    assert status_changes([], [f"{ADDED}:1:OUT"], watched=None) == ((), ())


def test_both_sides_of_the_owners_trades_and_their_claims_are_watched() -> None:
    claim = record(
        "claim", "WAIVER", team=4, status="PENDING", moves=((3, 0, 4), (4, 4, 0))
    )
    claim["items"][1]["type"] = "DROP"
    pending = parse_transactions(
        {
            "transactions": [
                record(
                    "offer",
                    "TRADE_PROPOSAL",
                    team=1,
                    status="PENDING",
                    moves=((1, 1, 4), (2, 4, 1)),
                ),
                claim,
                record(
                    "theirs",
                    "TRADE_ACCEPT",
                    team=1,
                    status="PENDING",
                    moves=((5, 1, 2), (6, 2, 1)),
                ),
            ]
        }
    )

    assert watched_in(pending, team_id=4) == {1, 2, 3}


def test_a_status_change_names_the_player_and_both_designations() -> None:
    (change,), _ = status_changes(
        [wilson("OUT")], [f"{ADDED}:1:QUESTIONABLE"], watched={ADDED}
    )

    wake = compose((), statuses=(change,), seen_at=SEEN_AT, names=NAMES)

    assert wake.subjects == {STATUS: (f"{ADDED}:2:OUT",)}
    assert "LEAGUE ACTIVITY" not in wake.message
    assert '"Garrett Wilson" (WR, NYJ, 4683243): questionable → out' in wake.message


def test_a_token_this_project_does_not_read_is_shown_as_espn_wrote_it() -> None:
    (change,), _ = status_changes(
        [wilson("PROBABLE")], [f"{ADDED}:1:absent"], watched={ADDED}
    )

    text = compose((), statuses=(change,), seen_at=SEEN_AT, names=NAMES).message

    assert ': no designation → ESPN token "PROBABLE"' in text


def report_row(
    practice: PracticeParticipation,
    designation: GameDesignation,
    *,
    week: int = 7,
    name: str = "Garrett Wilson",
    club: str = "NYJ",
    position: str = "WR",
    injury: str | None = "Ankle",
) -> WeeklyInjuryReport:
    return WeeklyInjuryReport(
        season=2026,
        week=week,
        team=club,
        player_name=name,
        participation=practice,
        designation=designation,
        source=SourceAttribution(
            provider="nfl.com",
            authority=AvailabilityAuthority.OFFICIAL_WEEKLY,
            observed_at=SEEN_AT,
        ),
        position=position,
        injury=injury,
    )


def weekly(
    *rows: WeeklyInjuryReport,
    state: ReportState = ReportState.PUBLISHED,
    awaited: tuple[str, ...] = (),
) -> InjuryReport:
    return InjuryReport(
        season=2026,
        week=7,
        state=state,
        observed_at=SEEN_AT,
        age=0.0,
        rows=rows,
        teams_awaited=awaited,
        clubs=frozenset({"NYJ", "DAL"}),
    )


LIMITED = report_row(PracticeParticipation.LIMITED, GameDesignation.NONE)
SAT_OUT = report_row(
    PracticeParticipation.DID_NOT_PARTICIPATE, GameDesignation.QUESTIONABLE
)


def reported(
    report: InjuryReport, seen: list[str], *, settled: frozenset[int] = frozenset()
) -> tuple[tuple[Any, ...], tuple[str, ...]]:
    return report_changes(
        report,
        [wilson(None)],
        seen,
        watched={ADDED},
        settled=settled,
        clubs=NAMES.pro_teams,
    )


def test_a_players_first_report_row_is_kept_without_being_announced() -> None:
    changes, quiet = reported(weekly(LIMITED), [])

    assert changes == ()
    assert quiet == (f"{ADDED}:1:7:limited:none",)


def test_a_row_that_changed_within_the_week_is_announced_from_what_it_was() -> None:
    (change,), quiet = reported(weekly(SAT_OUT), [f"{ADDED}:1:7:limited:none"])

    wake = compose((), reports=(change,), seen_at=SEEN_AT, names=NAMES)

    assert quiet == ()
    assert wake.subjects == {
        INJURY_REPORT: (f"{ADDED}:2:7:did_not_participate:questionable",)
    }
    assert "INJURY REPORT (NFL.com), week 7, seen" in wake.message
    assert (
        '"Garrett Wilson" (WR, NYJ, 4683243): limited practice, no designation'
        ' → did not practice, questionable ("Ankle")'
    ) in wake.message


def test_a_players_first_row_of_a_week_is_news_rather_than_a_change() -> None:
    for before in (f"{ADDED}:1:6:full:none", f"{ADDED}:1:unlisted"):
        (change,), _ = reported(weekly(SAT_OUT), [before])

        text = compose((), reports=(change,), seen_at=SEEN_AT, names=NAMES).message

        assert ': did not practice, questionable ("Ankle")' in text
        assert "→" not in text


def test_a_player_the_report_leaves_out_is_recorded_without_a_word() -> None:
    changes, quiet = reported(weekly(), [f"{ADDED}:1:7:limited:none"])

    assert changes == ()
    assert quiet == (f"{ADDED}:2:unlisted",)


def test_a_season_opens_with_news_for_players_already_watched() -> None:
    # The first report of a season finds no reading of anyone, and a starter
    # the owner has held since the draft is not a player newly watched.
    (change,), quiet = reported(weekly(SAT_OUT), [], settled=frozenset({ADDED}))

    assert quiet == ()
    assert change.subject == f"{ADDED}:1:7:did_not_participate:questionable"


def test_a_player_whose_club_has_yet_to_file_is_left_as_it_was() -> None:
    awaited = weekly(awaited=("NYJ",))

    assert reported(awaited, [f"{ADDED}:1:7:limited:none"]) == ((), ())


def test_a_name_the_report_cannot_settle_on_one_row_is_left_as_it_was() -> None:
    namesakes = weekly(
        report_row(
            PracticeParticipation.FULL, GameDesignation.NONE, club="DAL", position="WR"
        ),
        report_row(
            PracticeParticipation.FULL, GameDesignation.NONE, club="NYJ", position="CB"
        ),
    )

    assert reported(namesakes, [f"{ADDED}:1:7:limited:none"]) == ((), ())


def test_a_report_not_yet_published_for_the_week_says_nothing() -> None:
    unpublished = weekly(state=ReportState.NOT_PUBLISHED)

    assert reported(unpublished, [f"{ADDED}:1:7:limited:none"]) == ((), ())
