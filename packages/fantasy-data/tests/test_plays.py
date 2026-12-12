"""A play kept with a field that changes when nothing happened, or without the
players whose own lines credit it, would bloat the history or credit a player
wrongly with nothing noticing."""

import json

import httpx
import play_fixtures as espn
import pytest
from fantasy_data import (
    PageClient,
    SourceUnreadableError,
    parse_line,
    parse_plays,
    read_line,
    read_plays,
)

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def test_a_play_keeps_its_fields_with_each_link_as_the_id_it_names() -> None:
    (play,) = parse_plays(json.dumps(espn.plays(espn.catch(401873109108)))).plays

    assert play.play_id == 401873109108
    assert play.fields == {
        "sequenceNumber": "9108",
        "type": {"id": "24", "text": "Pass Reception"},
        "text": (
            "(Shotgun) K.Cousins pass short right to D.Dallas pushed ob at MIN 37"
            " for 12 yards (C.Davis)."
        ),
        "awayScore": 0,
        "homeScore": 0,
        "period": {"number": 1},
        "clock": {"value": 849.0},
        "team": espn.MINNESOTA,
        "statYardage": 12,
        "start": {
            "down": 3,
            "distance": 10,
            "yardLine": 75,
            "yardsToEndzone": 75,
            "team": espn.MINNESOTA,
        },
        "end": {
            "down": 1,
            "distance": 10,
            "yardLine": 63,
            "yardsToEndzone": 63,
            "team": espn.MINNESOTA,
        },
        "scoringPlay": False,
        "priority": False,
        "scoreValue": 0,
        "isPenalty": False,
        "isTurnover": False,
        "wallclock": "2026-12-11T01:18:22Z",
        "drive": 4018731091,
        "participants": [
            {"athlete": espn.COUSINS, "order": 1, "type": "passer"},
            {"athlete": espn.DALLAS, "order": 2, "type": "receiver"},
            {"athlete": espn.DAVIS, "order": 3, "type": "tackler"},
        ],
        "yardsAfterCatch": 6,
    }
    # Its net yards are the catch's, so the roles credit it.
    assert play.lined == ()


def test_a_republished_play_reads_the_same() -> None:
    first = parse_plays(json.dumps(espn.plays(espn.catch(1)))).plays
    again = parse_plays(
        json.dumps(espn.plays(espn.catch(1, modified="2026-12-16T23:41Z")))
    ).plays

    assert again == first


@pytest.mark.parametrize(
    "text",
    [
        (
            "D.Dallas up the middle for 4 yards (C.Davis). FUMBLES (C.Davis),"
            " recovered by MIN-D.Dallas at MIN 40."
        ),
        (
            "K.Cousins pass short left to D.Dallas for 1 yard. Lateral to"
            " J.Jefferson for 10 yards."
        ),
        "B.Thorson punts 59 yards to NE 6. D.Dallas MUFFS catch, and recovers at MIN 6.",
    ],
)
def test_a_fumble_a_lateral_or_a_muff_reads_each_credited_player_s_line(
    text: str,
) -> None:
    (play,) = parse_plays(json.dumps(espn.plays(espn.catch(1, text=text)))).plays

    assert play.lined == (espn.COUSINS, espn.DALLAS)


def test_a_penalty_reads_lines_only_where_the_play_stands() -> None:
    standing, undone, unlinked = parse_plays(
        json.dumps(
            espn.plays(
                espn.roughed(1),
                espn.roughed(
                    2,
                    text="K.Cousins pass incomplete. PENALTY on MIN, Offside - No Play.",
                ),
                espn.roughed(3, linked=False),
            )
        )
    ).plays

    assert standing.lined == (espn.COUSINS, espn.DALLAS)
    assert undone.lined == ()
    # ESPN gives some players in a play no line of their own.
    assert unlinked.lined == ()


def test_the_list_closes_with_the_game() -> None:
    live = parse_plays(json.dumps(espn.plays(espn.catch(1))))
    final = parse_plays(json.dumps(espn.plays(espn.catch(1), espn.end_of_game(2))))

    assert (live.ended, final.ended) == (False, True)


def test_an_entry_is_kept_with_whatever_fields_it_has() -> None:
    """A list under way may hold an entry ESPN has not filled in yet."""
    game = parse_plays(
        json.dumps(
            espn.plays(
                espn.catch(1, modified="2026-12-13T18:05Z"),
                {"id": "2", "type": {"id": "21", "text": "Timeout"}},
            )
        )
    )

    assert game.plays[1].fields == {"type": {"id": "21", "text": "Timeout"}}
    assert game.stamped == "2026-12-13T18:05Z"


def test_a_line_keeps_each_figure_credited_by_its_category() -> None:
    answer = espn.line(
        receiving={"receivingYards": 12.0, "receptions": 1.0, "receivingTargets": 1.0},
        passing={"passingTouchdowns": 0.0},
    )

    assert parse_line(json.dumps(answer)) == {
        "receiving": {
            "receivingYards": 12.0,
            "receptions": 1.0,
            "receivingTargets": 1.0,
        }
    }


def _client(answer: httpx.Response) -> PageClient:
    return PageClient(
        httpx.AsyncClient(transport=httpx.MockTransport(lambda request: answer))
    )


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(200, text="<html>Service Unavailable</html>"),
        httpx.Response(200, json={"items": []}),
        # A list running past one page would read as plays taken out.
        httpx.Response(200, json=espn.plays(espn.catch(1), count=600)),
    ],
)
async def test_an_answer_that_is_not_a_whole_play_list_is_unreadable(
    answer: httpx.Response,
) -> None:
    with pytest.raises(SourceUnreadableError):
        await read_plays(_client(answer), 401873109)


async def test_an_answer_that_is_not_a_line_is_unreadable() -> None:
    with pytest.raises(SourceUnreadableError):
        await read_line(
            _client(httpx.Response(200, json={"count": 0})),
            game_id=401873109,
            play_id=1,
            player_id=espn.DALLAS,
        )
