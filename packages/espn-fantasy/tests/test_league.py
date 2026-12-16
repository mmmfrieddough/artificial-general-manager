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
POSITION_LIMITS = {"0": 0, "1": 4, "2": 8, "3": 8, "4": 3, "5": 3, "6": -1, "16": 3}


def league_body(
    *,
    acquisition_type: str = "WAIVERS_TRADITIONAL",
    lineup_slot_counts: Mapping[str, int] = SLOT_COUNTS,
    acquisition_limit: int = -1,
    matchup_acquisition_limit: float = -1.0,
    max_trades: int = -1,
    revision_hours: int = 24,
    veto_votes_required: int = 1,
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
        },
        "settings": {
            "name": "Test League",
            "size": 4,
            "acquisitionSettings": {
                "acquisitionBudget": 100,
                "acquisitionLimit": acquisition_limit,
                "acquisitionType": acquisition_type,
                "isUsingAcquisitionBudget": False,
                "matchupAcquisitionLimit": matchup_acquisition_limit,
                "matchupLimitPerScoringPeriod": True,
                "transactionLockingEnabled": False,
                "finalPlaceTransactionEligible": 0,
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
                "positionLimits": POSITION_LIMITS,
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


def test_a_position_limit_keeps_a_cap_of_zero_and_drops_the_sentinel() -> None:
    limits = parse_league(league_body()).roster.position_limits

    assert limits == {0: 0, 1: 4, 2: 8, 3: 8, 4: 3, 5: 3, 6: None, 16: 3}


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
        "settings": {"name": "Test League"},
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


def test_free_agency_is_the_one_setting_that_says_a_claim_does_not_exist() -> None:
    # Every waiver field beside it stays populated and meaningless there, so
    # nothing else in the block distinguishes the two.
    outright = parse_league(league_body(acquisition_type="FREEAGENCY"))
    claiming = parse_league(league_body())

    assert not outright.acquisition.has_waivers()
    assert outright.acquisition.waiver_hours == 24
    assert claiming.acquisition.has_waivers()


def test_continuous_waivers_still_claim() -> None:
    league = parse_league(league_body(acquisition_type="WAIVERS_CONTINUOUS"))

    assert league.acquisition.has_waivers()


def test_an_acquisition_type_nothing_decodes_is_refused_rather_than_read() -> None:
    league = parse_league(league_body(acquisition_type="WAIVERS_VICKREY"))

    with pytest.raises(ValueError, match="cannot be established"):
        league.acquisition.has_waivers()


def test_a_tie_rule_names_the_slot_or_stat_it_compares() -> None:
    body = league_body()
    settings = body["settings"]
    assert isinstance(settings, dict)
    settings["scoringSettings"].update(
        matchupTieRule="SLOT_POINTS",
        matchupTieRuleBy=20,
        playoffMatchupTieRule="STAT_POINTS",
        playoffMatchupTieRuleBy=3,
    )
    settings["scheduleSettings"].update(playoffSeedingRule="H2H_RECORD")

    standings = parse_league(body).standings

    assert standings.seeding_tiebreaker == "H2H_RECORD"
    assert standings.matchup_tie.describe() == "SLOT_POINTS Bench"
    assert standings.playoff_matchup_tie.describe() == "STAT_POINTS Passing Yards"


def test_a_tie_rule_comparing_nothing_reads_as_its_token() -> None:
    standings = parse_league(league_body()).standings

    assert standings.matchup_tie.describe() == "NONE"


def test_the_consolation_ladder_reads_the_way_round_the_league_set_it() -> None:
    # ESPN stores whether the ladder is disabled, so the flag passed through
    # says the opposite of the league's setting.
    body = league_body()
    settings = body["settings"]
    assert isinstance(settings, dict)

    assert parse_league(body).standings.consolation_ladder
    settings["scheduleSettings"].update(consolationLadderDisabled=True)
    assert not parse_league(body).standings.consolation_ladder


def test_the_lock_s_place_counts_only_while_the_lock_is_on() -> None:
    body = league_body()
    settings = body["settings"]
    assert isinstance(settings, dict)
    acquisition = settings["acquisitionSettings"]

    acquisition.update(transactionLockingEnabled=False, finalPlaceTransactionEligible=5)
    assert parse_league(body).acquisition.locks_teams_not_eligible_for_place is None
    acquisition.update(transactionLockingEnabled=True, finalPlaceTransactionEligible=3)
    assert parse_league(body).acquisition.locks_teams_not_eligible_for_place == 3
