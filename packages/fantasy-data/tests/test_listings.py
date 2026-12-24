"""A listing read wrongly would name the wrong player, or call a field ESPN left
blank an injury of its own."""

import json
from datetime import UTC, date, datetime
from typing import Any

import listing_fixtures as fixtures
import pytest
from fantasy_data import SourceUnreadableError, parse_injury_listings


def test_each_entry_names_its_player_by_espn_s_id_with_the_injury_as_typed() -> None:
    read = parse_injury_listings(fixtures.body(fixtures.HAMSTRING, fixtures.NOTED))
    hurt, noted = read.items

    assert (read.season, read.passed_over) == (fixtures.SEASON, 0)
    assert hurt.entry_id == "4640715"
    assert (hurt.athlete_id, hurt.name, hurt.club, hurt.position) == (
        4040715,
        "Hurt Receiver",
        "CIN",
        "WR",
    )
    assert (hurt.status, hurt.fantasy_status) == ("Questionable", "QUESTIONABLE")
    assert (hurt.injury, hurt.location, hurt.detail) == (
        "Hamstring",
        "Leg",
        "Strain",
    )
    assert hurt.return_date == date(2026, 12, 20)
    assert hurt.updated_at == datetime(2026, 12, 17, 21, 13, tzinfo=UTC)
    assert hurt.note == "Receiver (hamstring) was limited in Thursday's practice."
    assert (noted.status, noted.fantasy_status) == ("Active", None)
    assert (noted.injury, noted.return_date) == (None, None)


def test_a_field_espn_does_not_know_is_nothing_rather_than_its_placeholder() -> None:
    (hurt,) = parse_injury_listings(fixtures.body(fixtures.HAMSTRING)).items

    assert hurt.side is None


def test_an_entry_that_does_not_say_who_it_is_about_is_counted_as_passed_over() -> None:
    nameless: dict[str, Any] = fixtures.entry(1, "Somebody", "Out") | {
        "athlete": {"links": []}
    }

    read = parse_injury_listings(fixtures.body(nameless, fixtures.NOTED))

    assert [one.name for one in read.items] == ["Fine Passer"]
    assert read.passed_over == 1


def test_a_club_whose_entries_are_missing_is_counted_as_passed_over() -> None:
    feed = fixtures.feed(fixtures.NOTED)
    feed["injuries"].append({"displayName": "Another Club"})

    read = parse_injury_listings(json.dumps(feed))

    assert (len(read.items), read.passed_over) == (1, 1)


def test_a_player_listed_twice_is_the_entry_espn_wrote_last() -> None:
    reserve = fixtures.entry(
        7, "Twice Listed", "Injured Reserve", date="2026-11-02T18:00Z", finer="IR"
    )
    out = fixtures.entry(7, "Twice Listed", "Out", date="2026-12-16T18:00Z")

    for order in ((reserve, out), (out, reserve)):
        (kept,) = parse_injury_listings(fixtures.body(*order)).items
        assert kept.status == "Out"


@pytest.mark.parametrize(
    "answer",
    [
        "<html>Access Denied</html>",
        '{"injuries": {}}',
        '{"season": {"year": 2026}, "injuries": []}',
        '{"season": {"year": 2026}, "injuries": [{"injuries": []}]}',
    ],
)
def test_an_answer_that_is_not_the_feed_is_unreadable(answer: str) -> None:
    with pytest.raises(SourceUnreadableError):
        parse_injury_listings(answer)
