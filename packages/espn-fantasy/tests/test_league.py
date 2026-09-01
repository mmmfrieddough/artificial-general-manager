"""League-configuration failures that would pass for a rule the league set."""

from collections.abc import Mapping
from datetime import UTC, datetime

import httpx
import pytest
from conftest import FakeClock, build_client
from espn_fantasy import read_league
from espn_fantasy.league import parse_league
from espn_fantasy.transport import EspnUnavailableError

pytestmark = pytest.mark.anyio


SLOT_COUNTS = {"0": 1, "2": 2, "16": 1, "20": 7}


def league_body(
    *,
    lineup_slot_counts: Mapping[str, int] = SLOT_COUNTS,
    acquisition_limit: int = -1,
    matchup_acquisition_limit: float = -1.0,
    max_trades: int = -1,
    revision_hours: int = 24,
    veto_votes_required: int = 1,
    waiver_last_execution: int | None = 1787209249760,
    waiver_process_status: Mapping[str, int] | None = None,
) -> dict[str, object]:
    return {
        "id": 9998887,
        "scoringPeriodId": 1,
        "seasonId": 2026,
        "status": {
            "currentMatchupPeriod": 1,
            "finalScoringPeriod": 17,
            "firstScoringPeriod": 1,
            "isActive": True,
            "isWaiverOrderEdited": False,
            "transactionScoringPeriod": 1,
            "waiverLastExecutionDate": waiver_last_execution,
            **(
                {}
                if waiver_process_status is None
                else {"waiverProcessStatus": waiver_process_status}
            ),
        },
        "settings": {
            "name": "AGM Draft Test 02",
            "size": 4,
            "acquisitionSettings": {
                "acquisitionBudget": 100,
                "acquisitionLimit": acquisition_limit,
                "acquisitionType": "WAIVERS_TRADITIONAL",
                "isUsingAcquisitionBudget": False,
                "matchupAcquisitionLimit": matchup_acquisition_limit,
                "matchupLimitPerScoringPeriod": True,
                "minimumBid": 1,
                "waiverHours": 24,
                "waiverOrderReset": True,
                "waiverProcessDays": ["MONDAY", "WEDNESDAY"],
                "waiverProcessHour": 11,
            },
            "rosterSettings": {
                "isUsingUndroppableList": True,
                "lineupLocktimeType": "INDIVIDUAL_GAME",
                "lineupSlotCounts": lineup_slot_counts,
                "rosterLocktimeType": "INDIVIDUAL_GAME",
            },
            "scheduleSettings": {"playoffTeamCount": 4},
            "scoringSettings": {
                "scoringType": "H2H_POINTS",
                "scoringItems": [
                    {
                        "statId": 89,
                        "points": 0.0,
                        "pointsOverrides": {"16": 5.0},
                        "isReverseItem": False,
                    },
                    {
                        "statId": 42,
                        "points": 4.0,
                        "pointsOverrides": {},
                        "isReverseItem": False,
                    },
                ],
            },
            "tradeSettings": {
                "deadlineDate": 1796230800000,
                "max": max_trades,
                "revisionHours": revision_hours,
                "vetoVotesRequired": veto_votes_required,
            },
        },
    }


def test_a_defence_only_rule_keeps_the_points_it_scores() -> None:
    # Most rules score `points: 0.0` with the real figure in an override, so
    # dropping overrides gives every defence nothing.
    overridden, plain = parse_league(league_body()).scoring_rules

    assert overridden.points == 0.0
    assert overridden.points_overrides == {16: 5.0}
    assert plain.points == 4.0
    assert plain.points_overrides == {}


def test_the_slots_that_start_leave_out_the_ones_that_only_hold() -> None:
    # A bench or reserve slot counted as a starting one gives every player on
    # the roster a place to score from, and the lineup it describes is legal
    # nowhere.
    league = parse_league(
        league_body(
            lineup_slot_counts={"0": 1, "2": 2, "6": 0, "16": 1, "20": 7, "21": 1}
        )
    )

    assert league.roster.starting_slot_counts == {0: 1, 2: 2, 16: 1}


def test_the_slot_a_quarterback_starts_in_is_named_apart_from_the_flex() -> None:
    # A board reading `OP` off the flex reports a supported league and ranks
    # every quarterback far too low, with nothing about the board looking
    # wrong. An undecoded slot like `1` stays unnamed rather than guessed at.
    league = parse_league(league_body(lineup_slot_counts={"1": 1, "7": 1, "23": 1}))

    assert league.roster.lineup_slot_names[7] == "OP"
    assert league.roster.lineup_slot_names[23] == "FLEX"
    assert 1 not in league.roster.lineup_slot_names


def test_an_unset_limit_is_absent_rather_than_a_cap_of_minus_one() -> None:
    league = parse_league(
        league_body(acquisition_limit=-1, matchup_acquisition_limit=-1.0, max_trades=-1)
    )

    assert league.acquisition.season_acquisition_limit is None
    assert league.acquisition.matchup_acquisition_limit is None
    assert league.trade.max_trades is None


def test_a_real_limit_survives_the_sentinel_check() -> None:
    # ESPN sends the per-matchup limit as a float, and a count is not one.
    league = parse_league(
        league_body(acquisition_limit=6, matchup_acquisition_limit=2.0, max_trades=3)
    )

    assert league.acquisition.season_acquisition_limit == 6
    assert league.acquisition.matchup_acquisition_limit == 2
    assert league.trade.max_trades == 3


def test_the_trade_deadline_reads_as_a_moment_rather_than_a_count() -> None:
    league = parse_league(league_body())

    assert league.trade.deadline == datetime(2026, 12, 2, 17, 0, tzinfo=UTC)


def test_no_review_window_is_carried_beside_the_votes_it_does_not_govern() -> None:
    # ESPN accepts this pair and reads it back unchanged, so zero hours is a
    # real setting rather than review being switched off.
    league = parse_league(league_body(revision_hours=0, veto_votes_required=2))

    assert league.trade.review_window_hours == 0
    assert league.trade.veto_votes_required == 2


async def test_an_unhonoured_view_is_not_a_league_without_rules() -> None:
    # A body carrying no view answers with the league name and nothing else the
    # settings view adds.
    baseline = {
        "id": 9998887,
        "scoringPeriodId": 1,
        "seasonId": 2026,
        "settings": {"name": "AGM Draft Test 02"},
        "status": {
            "currentMatchupPeriod": 1,
            "isActive": True,
            "latestScoringPeriod": 1,
        },
    }
    http = build_client(
        lambda request: httpx.Response(200, json=baseline), clock=FakeClock()
    )
    try:
        with pytest.raises(EspnUnavailableError):
            await read_league(http, season=2026, league_id=9998887)
    finally:
        await http.aclose()


def test_a_league_whose_runs_have_all_been_idle_still_parses() -> None:
    # ESPN adds `waiverProcessStatus` only once a run has something to do, so
    # a preseason league is read with it missing. Raising there would leave the
    # waiver instrumentation failing for every poll before the first claim.
    league = parse_league(league_body(waiver_last_execution=None))

    assert league.waiver_status.runs == {}
    assert league.waiver_status.last_execution is None


def test_a_processed_run_is_keyed_by_the_moment_espn_says_it_ran() -> None:
    league = parse_league(
        league_body(waiver_process_status={"2026-08-19T07:00:49.760+00:00": 1})
    )

    assert league.waiver_status.runs == {
        datetime(2026, 8, 19, 7, 0, 49, 760000, tzinfo=UTC): 1
    }
