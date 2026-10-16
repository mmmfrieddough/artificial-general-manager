"""A game's stage read from the wrong field, or a postponement read as one of
the three, would end a game that is still to be played."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from espn_fantasy import NflGame
from espn_fantasy.games_feed import (
    parse_game_stages,
    parse_games_played,
    read_games_played,
)


def test_each_game_is_keyed_by_its_event_id_and_odd_stages_are_left_out() -> None:
    payload = {
        "events": [
            {"id": "401872981", "status": "post"},
            {"id": "401872990", "status": "in"},
            {"id": "401872992", "status": "pre"},
            {"id": "401872993", "status": "postponed"},
        ]
    }

    assert parse_game_stages(payload) == {
        401872981: "post",
        401872990: "in",
        401872992: "pre",
    }


def test_a_game_in_progress_is_played_as_far_as_its_percent_complete() -> None:
    payload = {
        "events": [
            {"id": "401872981", "status": "post", "percentComplete": 100},
            {"id": "401872990", "status": "in", "percentComplete": 37.5},
            {"id": "401872992", "status": "pre", "percentComplete": 0},
            {"id": "401872993", "status": "postponed", "percentComplete": 0},
        ]
    }

    assert parse_games_played(payload) == {
        401872981: 1.0,
        401872990: 0.375,
        401872992: 0.0,
    }


KICKOFF = datetime(2026, 9, 27, 17, 0, tzinfo=UTC)


def game(game_id: int, kickoff: datetime | None) -> NflGame:
    return NflGame(
        game_id=game_id,
        scoring_period=3,
        home_team_id=1,
        away_team_id=2,
        kickoff=kickoff,
        valid_for_locking=True,
    )


@pytest.mark.anyio
async def test_a_week_nobody_has_kicked_off_in_asks_the_feed_nothing() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"read {request.url}")

    async with httpx.AsyncClient(transport=httpx.MockTransport(refuse)) as client:
        played = await read_games_played(
            client,
            [game(1, KICKOFF), game(2, None)],
            now=KICKOFF - timedelta(minutes=1),
        )

    assert played == {1: 0.0, 2: 0.0}


@pytest.mark.anyio
async def test_kicked_off_games_are_read_over_their_eastern_dates() -> None:
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params["dates"])
        return httpx.Response(
            200,
            json={
                "events": [
                    {"id": "1", "status": "post", "percentComplete": 100},
                    {"id": "2", "status": "in", "percentComplete": 50},
                ]
            },
        )

    # A Thursday night kickoff falls on Friday in UTC and Thursday in the feed.
    thursday = datetime(2026, 9, 25, 0, 15, tzinfo=UTC)
    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
        played = await read_games_played(
            client,
            [game(1, thursday), game(2, KICKOFF), game(3, KICKOFF), game(4, None)],
            now=KICKOFF + timedelta(hours=1),
        )

    assert asked == ["20260924-20260927"]
    # The feed listing no third game leaves it unknown rather than unplayed.
    assert played == {1: 1.0, 2: 0.5, 4: 0.0}
