"""Feed readings that would lose ESPN's ranking or keep what cannot be read."""

import json
from datetime import UTC, datetime

import headline_fixtures as fixtures
import pytest
from fantasy_data import (
    TOP_HEADLINES,
    SourceUnavailableError,
    TaggedAthlete,
    headline_record,
    parse_headlines,
    recorded_headline,
)


def test_espn_s_order_is_kept_rather_than_sorted_by_time() -> None:
    """The feed runs out of time order, and that order is ESPN's ranking."""
    body = fixtures.feed(fixtures.MARIOTA, fixtures.SCHOTTENHEIMER, fixtures.HARMON)

    assert [one.headline for one in parse_headlines(body)] == [
        fixtures.MARIOTA["headline"],
        fixtures.SCHOTTENHEIMER["headline"],
        fixtures.HARMON["headline"],
    ]


def test_video_and_paywalled_items_are_dropped_before_the_top_is_taken() -> None:
    video = fixtures.item("A highlight", kind="Media")
    paywalled = fixtures.item("Insider: what scouts think", premium=True)
    ranked = [fixtures.item(f"Headline {rank}") for rank in range(TOP_HEADLINES)]

    kept = parse_headlines(fixtures.feed(video, paywalled, *ranked))

    assert [one.headline for one in kept] == [one["headline"] for one in ranked]


def test_a_club_level_item_is_kept_with_no_player_tagged() -> None:
    """A coaching change tags no athlete and is among the most useful items."""
    (coach,) = parse_headlines(fixtures.feed(fixtures.SCHOTTENHEIMER))

    assert coach.clubs == ("DAL",)
    assert coach.athletes == ()


def test_tags_carry_the_espn_ids_a_league_player_joins_on() -> None:
    (mariota,) = parse_headlines(fixtures.feed(fixtures.MARIOTA))

    assert mariota.clubs == ("IND", "WSH")
    assert mariota.athletes == (
        TaggedAthlete(athlete_id=2576980, name="Marcus Mariota"),
        TaggedAthlete(athlete_id=4432722, name="Athan Kaliakmanis"),
    )
    assert mariota.published_at == datetime(2026, 10, 4, 15, 29, 14, tzinfo=UTC)
    assert mariota.description is not None
    assert mariota.description.startswith("Marcus Mariota left")


def test_a_kept_headline_reads_back_as_it_was() -> None:
    undated = fixtures.item("Undated") | {"published": None}
    read = parse_headlines(fixtures.feed(fixtures.MARIOTA, undated))

    assert read == tuple(
        recorded_headline(one.headline_id, json.loads(json.dumps(headline_record(one))))
        for one in read
    )


def test_an_item_shaped_unexpectedly_loses_its_tags_rather_than_the_feed() -> None:
    flat = fixtures.item("Flat", {"type": "team", "team": "WSH"})
    uncategorized = fixtures.item("Uncategorized")
    uncategorized["categories"] = 5

    kept = parse_headlines(fixtures.feed(flat, uncategorized))

    assert [(one.headline, one.clubs) for one in kept] == [
        ("Flat", ()),
        ("Uncategorized", ()),
    ]


@pytest.mark.parametrize("body", ["<html>Not found</html>", '{"status": "error"}'])
def test_a_body_that_is_not_the_feed_is_a_source_failure(body: str) -> None:
    """Rather than an empty feed, which would read as ESPN having no news."""
    with pytest.raises(SourceUnavailableError):
        parse_headlines(body)
