"""Detection and wording failures that either spam the owner, say nothing, or
send the agent to a tool to find out what happened."""

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fantasy_events.events import CLOSING, wake_for
from fantasy_state import open_history_store
from recorded_league import (
    FALCONS,
    INSTALLATION,
    JETS,
    NOON,
    OTHER,
    OWNER,
    RIVAL,
    RUNNING_BACK,
    WIDE_RECEIVER,
    RecordedLeague,
    entry,
    item,
    ms,
    record,
)

WILSON = 4683243
ROBINSON = 4685307
SEEN = NOON + timedelta(hours=1)
SEEN_AT = "Mon 2026-12-14 18:00 UTC"
WILSON_NAMED = '"Garrett Wilson" (WR, NYJ, 4683243)'
ROBINSON_NAMED = '"Bijan Robinson" (RB, ATL, 4685307)'
GHOSTS = '"Gridiron Ghosts" (team 1)'
SANDBOX = '"Sandbox" (team 4)'
THIRD = '"Third" (team 3)'


@pytest.fixture
def league(tmp_path: Path) -> RecordedLeague:
    recorded = RecordedLeague(open_history_store(tmp_path / "history.sqlite3"))
    recorded.players = {
        WILSON: ("Garrett Wilson", JETS, WIDE_RECEIVER, "ACTIVE"),
        ROBINSON: ("Bijan Robinson", FALCONS, RUNNING_BACK, None),
    }
    recorded.template()
    return recorded


def told(league: RecordedLeague, after: int, until: int | None = None) -> list[str]:
    """What the agent is told of what the history kept after `after`, line by
    line, and no line where it is not woken at all."""
    wake = wake_for(
        league.history,
        INSTALLATION,
        after=after,
        until=league.latest() if until is None else until,
        seen_at=SEEN,
    )
    if wake is None:
        return []
    *lines, closing = wake.message.splitlines()
    assert closing == CLOSING
    return lines


def trade(
    transaction_id: str,
    stage: str,
    *,
    team: int,
    between: tuple[int, int],
    **fields: Any,
) -> dict[str, Any]:
    """Wilson from the first team to the second, and Robinson the other way."""
    first, second = between
    return record(
        transaction_id,
        stage,
        team=team,
        items=[
            item(WILSON, "TRADE", source=first, to=second),
            item(ROBINSON, "TRADE", source=second, to=first),
        ],
        **fields,
    )


def test_a_pickup_by_any_team_names_the_team_and_both_halves(
    league: RecordedLeague,
) -> None:
    start = league.poll()
    league.transactions["t1"] = record(
        "t1",
        "FREEAGENT",
        team=RIVAL,
        items=[
            item(WILSON, "ADD", source=0, to=RIVAL),
            item(ROBINSON, "DROP", source=RIVAL, to=0),
        ],
    )
    league.poll()

    assert told(league, start) == [
        f"LEAGUE ACTIVITY, seen {SEEN_AT}.",
        (
            f"Mon 2026-12-14 17:00 UTC {GHOSTS}: added {WILSON_NAMED},"
            f" dropped {ROBINSON_NAMED}"
        ),
    ]


def test_a_drop_with_no_add_is_the_team_s_drop(league: RecordedLeague) -> None:
    start = league.poll()
    league.transactions["t1"] = record(
        "t1",
        "ROSTER",
        team=RIVAL,
        items=[item(ROBINSON, "DROP", source=RIVAL, to=0)],
    )
    league.poll()

    assert told(league, start)[1:] == [
        f"Mon 2026-12-14 17:00 UTC {GHOSTS}: dropped {ROBINSON_NAMED}"
    ]


def test_claims_lineup_changes_and_what_was_already_kept_wake_nothing(
    league: RecordedLeague,
) -> None:
    league.transactions["old"] = record(
        "old", "FREEAGENT", team=RIVAL, items=[item(WILSON, "ADD", source=0, to=RIVAL)]
    )
    start = league.poll()
    league.transactions["claim"] = record(
        "claim",
        "WAIVER",
        team=OWNER,
        items=[item(ROBINSON, "ADD", source=0, to=OWNER)],
        executionType="PROCESS",
    )
    league.transactions["lineup"] = record(
        "lineup", "ROSTER", team=OWNER, items=[item(WILSON, "LINEUP", source=4, to=4)]
    )
    league.poll()

    assert told(league, start) == []


def test_an_offer_to_the_owner_names_who_made_it_and_where_each_player_goes(
    league: RecordedLeague,
) -> None:
    start = league.poll()
    league.transactions["o1"] = trade(
        "o1", "TRADE_PROPOSAL", team=RIVAL, between=(RIVAL, OWNER), status="PENDING"
    )
    league.poll()

    assert told(league, start)[1:] == [
        (
            f"Mon 2026-12-14 17:00 UTC trade offered by {GHOSTS}:"
            f" {WILSON_NAMED} from {GHOSTS} to {SANDBOX},"
            f" {ROBINSON_NAMED} from {SANDBOX} to {GHOSTS}"
        )
    ]


def test_the_owner_s_offer_declined_is_announced_and_one_they_declined_is_not(
    league: RecordedLeague,
) -> None:
    league.transactions["mine"] = trade(
        "mine", "TRADE_PROPOSAL", team=OWNER, between=(OWNER, RIVAL), status="PENDING"
    )
    league.transactions["theirs"] = trade(
        "theirs", "TRADE_PROPOSAL", team=RIVAL, between=(RIVAL, OWNER), status="PENDING"
    )
    start = league.poll()
    later = NOON + timedelta(minutes=30)
    for offer, proposer, decliner in (("mine", OWNER, RIVAL), ("theirs", RIVAL, OWNER)):
        league.transactions[f"{offer}-declined"] = record(
            f"{offer}-declined",
            "TRADE_DECLINE",
            team=decliner,
            relatedTransactionId=offer,
            at=later,
        )
        league.transactions[f"{offer}-copy"] = trade(
            f"{offer}-copy",
            "TRADE_PROPOSAL",
            team=proposer,
            between=(proposer, decliner),
            status="CANCELED",
            relatedTransactionId=offer,
            at=later,
        )
    league.poll()

    assert told(league, start)[1:] == [
        (
            f"Mon 2026-12-14 17:30 UTC offer from {SANDBOX} to {GHOSTS} declined:"
            f" {WILSON_NAMED} from {SANDBOX} to {GHOSTS},"
            f" {ROBINSON_NAMED} from {GHOSTS} to {SANDBOX}"
        )
    ]


def test_a_drop_riding_in_an_offer_is_told_as_a_drop_and_not_a_counterparty(
    league: RecordedLeague,
) -> None:
    gift = [
        item(WILSON, "TRADE", source=OWNER, to=RIVAL),
        item(ROBINSON, "DROP", source=OWNER, to=-1),
    ]
    league.transactions["mine"] = record(
        "mine", "TRADE_PROPOSAL", team=OWNER, items=gift, status="PENDING"
    )
    start = league.poll()
    later = NOON + timedelta(minutes=30)
    league.transactions["declined"] = record(
        "declined", "TRADE_DECLINE", team=RIVAL, relatedTransactionId="mine", at=later
    )
    league.transactions["copy"] = record(
        "copy",
        "TRADE_PROPOSAL",
        team=OWNER,
        items=gift,
        status="CANCELED",
        relatedTransactionId="mine",
        at=later,
    )
    league.poll()

    assert told(league, start)[1:] == [
        (
            f"Mon 2026-12-14 17:30 UTC offer from {SANDBOX} to {GHOSTS} declined:"
            f" {WILSON_NAMED} from {SANDBOX} to {GHOSTS},"
            f" {ROBINSON_NAMED} dropped by {SANDBOX}"
        )
    ]


def test_a_withdrawal_and_a_lapse_are_told_apart_by_who_filed_them(
    league: RecordedLeague,
) -> None:
    expiring = ms(NOON + timedelta(minutes=10))
    for offer in ("withdrawn", "lapsed"):
        league.transactions[offer] = trade(
            offer,
            "TRADE_PROPOSAL",
            team=RIVAL,
            between=(RIVAL, OWNER),
            status="PENDING",
            expirationDate=expiring,
        )
    start = league.poll()
    league.transactions["pulled"] = trade(
        "pulled",
        "TRADE_PROPOSAL",
        team=RIVAL,
        between=(RIVAL, OWNER),
        status="CANCELED",
        executionType="CANCEL",
        relatedTransactionId="withdrawn",
        expirationDate=expiring,
        at=NOON + timedelta(minutes=5),
    )
    league.transactions["expired"] = trade(
        "expired",
        "TRADE_PROPOSAL",
        team=RIVAL,
        between=(RIVAL, OWNER),
        status="CANCELED",
        executionType="CANCEL",
        relatedTransactionId="lapsed",
        expirationDate=expiring,
        memberId="TradeTaskProcessor",
        at=NOON + timedelta(minutes=11),
    )
    league.poll()

    endings = [line.split(":", 2)[1].split(" ")[-1] for line in told(league, start)[1:]]
    assert endings == ["withdrawn", "lapsed"]


def test_a_trade_accepted_between_two_other_teams_names_its_players_and_review(
    league: RecordedLeague,
) -> None:
    # Only the pending view names the players of a trade the owner is not in.
    start = league.poll()
    under_review(league)
    league.poll()

    assert told(league, start)[1:] == [
        (
            f"Mon 2026-12-14 17:00 UTC trade accepted: {WILSON_NAMED} from {GHOSTS}"
            f" to {THIRD}, {ROBINSON_NAMED} from {THIRD} to {GHOSTS};"
            " review ends Tue 2026-12-15 17:00 UTC"
        )
    ]


def under_review(league: RecordedLeague, *, vetoed_by: tuple[int, ...] = ()) -> None:
    league.pending["t1"] = trade(
        "t1",
        "TRADE_ACCEPT",
        team=RIVAL,
        between=(RIVAL, OTHER),
        status="PENDING",
        acceptedDate=ms(NOON),
        processDate=ms(NOON + timedelta(days=1)),
        teamActions={
            "1": "ACCEPTED",
            "3": "ACCEPTED",
            **{str(team): "VETOED" for team in vetoed_by},
        },
    )


def veto(league: RecordedLeague, vote_id: str, team: int, minutes: int) -> None:
    league.transactions[vote_id] = record(
        vote_id,
        "TRADE_VETO",
        team=team,
        relatedTransactionId="t1",
        at=NOON + timedelta(minutes=minutes),
    )


def test_a_vote_short_of_the_threshold_says_who_cast_it_and_how_many_are_needed(
    league: RecordedLeague,
) -> None:
    under_review(league)
    start = league.poll()
    veto(league, "v1", OWNER, 20)
    under_review(league, vetoed_by=(OWNER,))
    league.poll()

    assert told(league, start)[1:] == [
        (
            f"Mon 2026-12-14 17:20 UTC veto vote by {SANDBOX} against a trade under"
            f" review: {WILSON_NAMED} from {GHOSTS} to {THIRD}, {ROBINSON_NAMED} from"
            f" {THIRD} to {GHOSTS}; 1 of 2 votes needed,"
            " review ends Tue 2026-12-15 17:00 UTC"
        )
    ]


def test_the_deciding_vote_is_the_veto(league: RecordedLeague) -> None:
    under_review(league, vetoed_by=(OWNER,))
    start = league.poll()
    veto(league, "v2", RIVAL, 25)
    del league.pending["t1"]
    league.poll()

    assert told(league, start)[1:] == [
        (
            f"Mon 2026-12-14 17:25 UTC trade vetoed, the deciding vote by {GHOSTS}:"
            f" {WILSON_NAMED} from {GHOSTS} to {THIRD}, {ROBINSON_NAMED} from {THIRD}"
            f" to {GHOSTS}"
        )
    ]


def test_no_vote_decides_where_the_league_set_no_number(
    league: RecordedLeague,
) -> None:
    league.settings["tradeSettings"] = {"vetoVotesRequired": 0}
    under_review(league)
    start = league.poll()
    veto(league, "v1", RIVAL, 25)
    del league.pending["t1"]
    league.poll()

    assert not any("trade vetoed" in line for line in told(league, start))


def test_each_vote_is_counted_as_it_was_cast(league: RecordedLeague) -> None:
    league.settings["tradeSettings"] = {"vetoVotesRequired": 3}
    under_review(league)
    start = league.poll()
    veto(league, "v1", OWNER, 20)
    veto(league, "v2", OTHER, 21)
    under_review(league, vetoed_by=(OWNER, OTHER))
    league.poll()

    assert [line.split("votes needed")[0][-7:] for line in told(league, start)[1:]] == [
        "1 of 3 ",
        "2 of 3 ",
    ]


def test_a_vote_short_of_the_threshold_on_a_trade_that_left_review_says_nothing(
    league: RecordedLeague,
) -> None:
    # The rosters were not read, so whether it executed is not known yet.
    under_review(league)
    start = league.poll()
    veto(league, "v1", OWNER, 20)
    del league.pending["t1"]
    league.poll(failed={"rosters": "transport"})

    assert told(league, start) == []


def test_the_league_manager_s_veto_decides_alone(league: RecordedLeague) -> None:
    under_review(league)
    start = league.poll()
    league.transactions["lm"] = record(
        "lm",
        "TRADE_VETO",
        team=OWNER,
        relatedTransactionId="t1",
        isLeagueManager=True,
        at=NOON + timedelta(minutes=30),
    )
    del league.pending["t1"]
    league.poll()

    assert told(league, start)[1:] == [
        (
            f"Mon 2026-12-14 17:30 UTC trade vetoed, the deciding vote by {SANDBOX}:"
            f" {WILSON_NAMED} from {GHOSTS} to {THIRD}, {ROBINSON_NAMED} from {THIRD}"
            f" to {GHOSTS}"
        )
    ]


def test_a_trade_that_left_review_with_its_players_moved_executed(
    league: RecordedLeague,
) -> None:
    league.rosters = {RIVAL: [entry(WILSON)], OTHER: [entry(ROBINSON)]}
    under_review(league)
    start = league.poll()
    del league.pending["t1"]
    moved = NOON + timedelta(days=1)
    league.rosters = {
        RIVAL: [entry(ROBINSON, "TRADE", moved)],
        OTHER: [entry(WILSON, "TRADE", moved)],
    }
    league.poll()

    assert told(league, start)[1:] == [
        (
            f"Tue 2026-12-15 17:00 UTC trade executed: {WILSON_NAMED} from {GHOSTS}"
            f" to {THIRD}, {ROBINSON_NAMED} from {THIRD} to {GHOSTS}"
        )
    ]


def test_a_trade_never_seen_in_review_is_seen_executing_in_the_rosters(
    league: RecordedLeague,
) -> None:
    league.rosters = {RIVAL: [entry(WILSON)], OTHER: [entry(ROBINSON)]}
    start = league.poll()
    league.rosters = {
        RIVAL: [entry(ROBINSON, "TRADE")],
        OTHER: [entry(WILSON, "TRADE")],
    }
    league.poll()

    assert told(league, start)[1:] == [
        (
            f"Mon 2026-12-14 17:00 UTC trade executed: {WILSON_NAMED} from {GHOSTS}"
            f" to {THIRD}, {ROBINSON_NAMED} from {THIRD} to {GHOSTS}"
        )
    ]


def test_a_trade_that_left_review_with_nothing_to_say_why_says_nothing(
    league: RecordedLeague,
) -> None:
    under_review(league)
    start = league.poll()
    del league.pending["t1"]
    league.poll()

    assert told(league, start) == []


def test_a_setting_names_where_it_is_and_both_values(league: RecordedLeague) -> None:
    league.settings["scoringSettings"] = {
        "scoringItems": [{"statId": 53, "points": 1.0}, {"statId": 42, "points": 0.1}]
    }
    start = league.poll()
    league.settings["name"] = 'A "new"\nname'
    league.settings["tradeSettings"] = {
        "vetoVotesRequired": 1,
        "deadlineDate": ms(NOON + timedelta(days=7)),
    }
    league.settings["scoringSettings"] = {
        "scoringItems": [{"statId": 42, "points": 0.1}, {"statId": 53, "points": 0.5}]
    }
    league.poll()

    assert told(league, start)[1:] == [
        (
            "league settings changed:"
            """ name: "AGM Test League" → "A 'new' name";"""
            " scoringSettings.scoringItems[statId=53].points: 1.0 → 0.5;"
            " tradeSettings.deadlineDate: Mon 2026-12-14 17:00 UTC"
            " → Mon 2026-12-21 17:00 UTC;"
            " tradeSettings.vetoVotesRequired: 2 → 1"
        )
    ]


def test_a_setting_added_or_taken_away_reads_as_nothing_on_its_other_side(
    league: RecordedLeague,
) -> None:
    start = league.poll()
    del league.settings["name"]
    league.settings["isPublic"] = False
    league.poll()

    assert told(league, start)[1:] == [
        (
            "league settings changed: isPublic: nothing → false;"
            ' name: "AGM Test League" → nothing'
        )
    ]


def test_a_watched_player_s_status_moving_is_announced_from_what_it_was(
    league: RecordedLeague,
) -> None:
    league.rosters[OWNER] = [entry(WILSON)]
    start = league.poll()
    league.players[WILSON] = ("Garrett Wilson", JETS, WIDE_RECEIVER, "QUESTIONABLE")
    # Robinson is nobody the owner watches.
    league.players[ROBINSON] = ("Bijan Robinson", FALCONS, RUNNING_BACK, "OUT")
    league.template()
    league.players[WILSON] = ("Garrett Wilson", JETS, WIDE_RECEIVER, None)
    league.template()

    assert told(league, start) == [
        f"PLAYER STATUS (ESPN), seen {SEEN_AT}.",
        f"Mon 2026-12-14 17:15 UTC {WILSON_NAMED}: active → questionable",
        f"Mon 2026-12-14 17:20 UTC {WILSON_NAMED}: questionable → no designation",
    ]


def test_both_sides_of_the_owner_s_trades_and_their_claim_s_target_are_watched(
    league: RecordedLeague,
) -> None:
    league.pending["o1"] = record(
        "o1",
        "TRADE_PROPOSAL",
        team=RIVAL,
        items=[item(WILSON, "TRADE", source=RIVAL, to=OWNER)],
        status="PENDING",
    )
    league.pending["c1"] = record(
        "c1",
        "WAIVER",
        team=OWNER,
        items=[item(ROBINSON, "ADD", source=0, to=OWNER)],
        status="PENDING",
    )
    start = league.poll()
    league.players[WILSON] = ("Garrett Wilson", JETS, WIDE_RECEIVER, "OUT")
    league.players[ROBINSON] = ("Bijan Robinson", FALCONS, RUNNING_BACK, "OUT")
    league.template()

    assert told(league, start)[1:] == [
        f"Mon 2026-12-14 17:15 UTC {WILSON_NAMED}: active → out",
        f"Mon 2026-12-14 17:15 UTC {ROBINSON_NAMED}: no designation → out",
    ]


def test_a_player_s_first_reading_of_the_season_says_nothing(
    league: RecordedLeague,
) -> None:
    league.rosters[OWNER] = [entry(99)]
    start = league.poll()
    league.players[99] = ("New Player", JETS, WIDE_RECEIVER, "OUT")
    league.template()

    assert told(league, start) == []


REPORTED = "Hamstring"


def filed(practice: str, status: str = "") -> dict[str, list[str]]:
    return {
        "garrett-wilson": ["Garrett Wilson", "WR", REPORTED, practice, status],
        "someone-else": [
            "Someone Else",
            "WR",
            "Knee",
            "Full Participation in Practice",
            "",
        ],
    }


LIMITED = "Limited Participation in Practice"
DID_NOT = "Did Not Participate In Practice"


def test_a_watched_player_s_first_row_of_a_week_and_each_change_are_announced(
    league: RecordedLeague,
) -> None:
    league.rosters[OWNER] = [entry(WILSON)]
    start = league.poll()
    first = league.report(15, "NYJ", filed(LIMITED))
    league.report(15, "NYJ", filed(DID_NOT, "Questionable"))

    assert told(league, start, first) == [
        f"INJURY REPORT (NFL.com), week 15, seen {SEEN_AT}.",
        (
            f"Mon 2026-12-14 17:15 UTC {WILSON_NAMED}: limited practice,"
            f' no designation ("{REPORTED}")'
        ),
    ]
    assert told(league, first)[1:] == [
        (
            f"Mon 2026-12-14 17:20 UTC {WILSON_NAMED}: limited practice,"
            f' no designation → did not practice, questionable ("{REPORTED}")'
        )
    ]


def test_a_filing_that_changed_only_for_others_or_left_the_player_out_says_nothing(
    league: RecordedLeague,
) -> None:
    league.rosters[OWNER] = [entry(WILSON)]
    league.poll()
    start = league.report(15, "NYJ", filed(LIMITED))
    changed = filed(LIMITED)
    changed["someone-else"][3] = LIMITED
    league.report(15, "NYJ", changed)
    league.report(15, "NYJ", {"someone-else": changed["someone-else"]})

    assert told(league, start) == []


def test_a_refusal_is_said_once_and_its_end_at_the_next_read_past_the_login(
    league: RecordedLeague,
) -> None:
    start = league.poll()
    refused = league.refused()
    league.refused()
    # The login worked, though a part of the read failed.
    league.poll(failed={"waivers": "transport"})
    league.poll()

    restored = (
        "Mon 2026-12-14 17:25 UTC ESPN opens the league with the stored"
        " credentials again."
    )
    assert told(league, start) == [
        f"ESPN CONNECTION, seen {SEEN_AT}.",
        (
            "Mon 2026-12-14 17:15 UTC ESPN stopped opening the league with the"
            " stored credentials."
        ),
        restored,
    ]
    assert told(league, refused) == [f"ESPN CONNECTION, seen {SEEN_AT}.", restored]
