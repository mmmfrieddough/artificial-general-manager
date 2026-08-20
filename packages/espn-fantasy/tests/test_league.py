"""League-configuration failures that would pass for a rule the league set."""

from datetime import UTC, datetime

import httpx
import pytest
from conftest import FakeClock, build_client
from espn_fantasy import read_league
from espn_fantasy.league import parse_league
from espn_fantasy.transport import EspnUnavailableError

pytestmark = pytest.mark.anyio


def league_body(
    *,
    scoring_items: list[dict[str, object]] | None = None,
    acquisition_limit: int = -1,
    max_trades: int = -1,
    revision_hours: int = 24,
    veto_votes_required: int = 1,
) -> dict[str, object]:
    return {
        "id": 9998887,
        "seasonId": 2026,
        "status": {
            "currentMatchupPeriod": 1,
            "finalScoringPeriod": 17,
            "firstScoringPeriod": 1,
            "isActive": True,
            "latestScoringPeriod": 1,
        },
        "settings": {
            "name": "AGM Draft Test 02",
            "size": 4,
            "acquisitionSettings": {
                "acquisitionBudget": 100,
                "acquisitionLimit": acquisition_limit,
                "acquisitionType": "WAIVERS_TRADITIONAL",
                "isUsingAcquisitionBudget": False,
                "minimumBid": 1,
                "waiverHours": 24,
                "waiverOrderReset": True,
                "waiverProcessDays": ["MONDAY", "WEDNESDAY"],
                "waiverProcessHour": 11,
            },
            "rosterSettings": {
                "isUsingUndroppableList": True,
                "lineupLocktimeType": "INDIVIDUAL_GAME",
                "lineupSlotCounts": {"0": 1, "2": 2, "16": 1, "20": 7},
            },
            "scheduleSettings": {"playoffTeamCount": 4},
            "scoringSettings": {
                "scoringType": "H2H_POINTS",
                "scoringItems": scoring_items
                if scoring_items is not None
                else [
                    {
                        "statId": 89,
                        "points": 0.0,
                        "pointsOverrides": {"16": 5.0},
                        "isReverseItem": False,
                    }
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
    # Most of this league's rules score `points: 0.0` with the real figure in
    # an override, so dropping overrides gives every defence nothing.
    (rule,) = parse_league(league_body()).scoring_rules

    assert rule.points == 0.0
    assert rule.position_overrides == {16: 5.0}


def test_an_unset_limit_is_absent_rather_than_a_cap_of_minus_one() -> None:
    league = parse_league(league_body(acquisition_limit=-1, max_trades=-1))

    assert league.acquisition.season_acquisition_limit is None
    assert league.trade.max_trades is None


def test_a_real_limit_survives_the_sentinel_check() -> None:
    league = parse_league(league_body(acquisition_limit=6, max_trades=3))

    assert league.acquisition.season_acquisition_limit == 6
    assert league.trade.max_trades == 3


def test_the_trade_deadline_reads_as_a_moment_rather_than_a_count() -> None:
    league = parse_league(league_body())

    assert league.trade.deadline == datetime(2026, 12, 2, 17, 0, tzinfo=UTC)


def test_no_review_window_is_carried_beside_the_votes_it_does_not_govern() -> None:
    # ESPN accepts this pair and reads it back unchanged, and no mode describes
    # it, so neither integer may be collapsed into a review mode.
    league = parse_league(league_body(revision_hours=0, veto_votes_required=2))

    assert league.trade.review_window_hours == 0
    assert league.trade.veto_votes_required == 2


async def test_an_unhonoured_view_is_not_a_league_without_rules() -> None:
    # A body carrying no view answers with the league name and nothing else the
    # settings view adds.
    baseline = {
        "id": 9998887,
        "seasonId": 2026,
        "settings": {"name": "AGM Draft Test 02"},
        "status": {"currentMatchupPeriod": 1, "isActive": True},
    }
    http = build_client(
        lambda request: httpx.Response(200, json=baseline), clock=FakeClock()
    )
    try:
        with pytest.raises(EspnUnavailableError):
            await read_league(http, season=2026, league_id=9998887)
    finally:
        await http.aclose()
