"""Depth readings that would misreport who is listed behind whom."""

import pytest
import site_fixtures as fixtures
from fantasy_data import SourceUnavailableError, TaggedAthlete, parse_depth_chart


def test_fantasy_slots_come_from_offense_and_special_teams_in_lineup_order() -> None:
    body = fixtures.depth_chart(
        fixtures.EAGLES_DEFENSE, fixtures.EAGLES_SPECIAL_TEAMS, fixtures.EAGLES_OFFENSE
    )

    assert [slot.slot for slot in parse_depth_chart(body)] == [
        "QB",
        "RB",
        "WR1",
        "TE",
        "PK",
    ]


def test_each_slot_keeps_espn_s_order_with_the_league_s_player_ids() -> None:
    (_, rb, *_) = parse_depth_chart(fixtures.depth_chart(fixtures.EAGLES_OFFENSE))

    assert rb.players == (
        TaggedAthlete(athlete_id=3929630, name="Saquon Barkley"),
        TaggedAthlete(athlete_id=4431545, name="Will Shipley"),
        TaggedAthlete(athlete_id=4360238, name="Dameon Pierce"),
    )


def test_a_listed_athlete_without_an_id_is_dropped_rather_than_the_slot() -> None:
    body = fixtures.depth_chart(
        (
            "3WR 1TE",
            {
                "qb": fixtures.slot(
                    "QB",
                    {"displayName": "Unnamed"},
                    fixtures.athlete(4040715, "Jalen Hurts"),
                )
            },
        )
    )

    (qb,) = parse_depth_chart(body)
    assert qb.players == (TaggedAthlete(athlete_id=4040715, name="Jalen Hurts"),)


@pytest.mark.parametrize(
    "body",
    [
        '{"code":500,"message":"An unexpected error occurred"}',
        "<html/>",
        fixtures.depth_chart(fixtures.EAGLES_DEFENSE),
    ],
)
def test_a_body_that_is_not_a_chart_is_a_source_failure(body: str) -> None:
    """ESPN answers an abbreviation it does not know this way, and an empty
    chart would read as a club listing nobody."""
    with pytest.raises(SourceUnavailableError):
        parse_depth_chart(body)
