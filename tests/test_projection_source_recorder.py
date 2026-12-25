"""Exercise the projection source recorder without network access."""

import gzip
import itertools
import json
import runpy
import sqlite3
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, Mock
from urllib.error import HTTPError

import pytest

TOOL = Path(__file__).parents[1] / "tools/projection-source-recorder/recorder.py"
ROOT = "https://omnibusfantasy.com/games/2026/16/"


@pytest.fixture
def tool(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    monkeypatch.setattr("time.sleep", Mock())
    return SimpleNamespace(**runpy.run_path(str(TOOL)))


def reply(body: bytes) -> MagicMock:
    response = MagicMock(status=200, headers={"Content-Encoding": "gzip"})
    response.read.return_value = gzip.compress(body)
    response.__enter__.return_value = response
    return response


def error(code: int) -> HTTPError:
    return HTTPError("https://example.com", code, "error", Message(), None)


def rows(recorder: Any) -> list[tuple[Any, ...]]:
    db: sqlite3.Connection = recorder.db
    return db.execute(
        "SELECT name,status,body,failure FROM reads JOIN pages ON pages.id=page"
        " ORDER BY reads.rowid"
    ).fetchall()


@pytest.mark.parametrize(
    ("first", "second", "same"),
    [
        (b'{"a": 1, "b": 2}', b'{"b": 2, "a": 1}', True),
        (b'{"a": 1}', b'{"a": 2}', False),
        (
            b'<meta csrf-token" content="abc">8.1 carries',
            b'<meta csrf-token" content="xyz">8.1 carries',
            True,
        ),
        (
            b'<meta csrf-token" content="abc">8.1 carries',
            b'<meta csrf-token" content="abc">8.2 carries',
            False,
        ),
    ],
)
def test_a_body_is_kept_again_only_when_its_data_changes(
    tool: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    first: bytes,
    second: bytes,
    same: bool,
) -> None:
    monkeypatch.setattr(
        "urllib.request.urlopen", Mock(side_effect=[reply(first), reply(second)])
    )
    recorder = tool.Recorder(":memory:")
    for _ in range(2):
        assert recorder.read("site", [tool.Page("https://example.com")])
    (_, _, before, _), (_, _, after, _) = rows(recorder)
    assert (before == after) is same
    stored = recorder.db.execute("SELECT data FROM bodies ORDER BY id").fetchall()
    assert gzip.decompress(stored[0][0]) == first


def test_an_index_leads_to_its_games(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    index = json.dumps({"games": [{"game_id": "2026_16_HOU_PHI"}]}).encode()
    monkeypatch.setattr(
        "urllib.request.urlopen", Mock(side_effect=[reply(index), reply(b"{}")])
    )
    recorder = tool.Recorder(":memory:")
    assert recorder.read("omnibus", tool.sources([16])["omnibus"])
    assert [row[0] for row in rows(recorder)] == [
        ROOT + "index.json",
        ROOT + "2026_16_HOU_PHI.json",
    ]


def test_forecasters_are_read_only_once_their_week_is_posted(
    tool: SimpleNamespace,
) -> None:
    consensus = tool.sources([17])["footballguys"][0]
    assert consensus.children(b"<p>No estimates yet</p>") == []
    posted = consensus.children(b'<tr data-playerid="GibbJa00">')
    assert len(posted) == 4
    assert all("week=17&year=2026&pos=qb" in page.url for page in posted)


def test_props_are_read_only_for_games_still_to_start(tool: SimpleNamespace) -> None:
    board = {
        "events": [
            {"id": "1", "status": {"type": {"state": "pre"}}},
            {"id": "2", "status": {"type": {"state": "in"}}},
            {"id": "3", "status": {"type": {"state": "pre"}}},
        ]
    }
    pages = tool.espn_props(json.dumps(board).encode())
    assert ["/events/1/" in pages[0].url, "/events/3/" in pages[1].url] == [True, True]
    for page in pages:
        assert page.children(b'{"pageCount": 1}') == []
        (second,) = page.children(b'{"pageCount": 2}')
        assert second.url == page.url[:-1] + "2"


def test_a_refusal_rests_that_source_and_no_other(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    fetch = Mock(side_effect=[error(403), reply(b"ok")])
    monkeypatch.setattr("urllib.request.urlopen", fetch)
    recorder = tool.Recorder(":memory:")
    pages = [tool.Page("https://a.example/1"), tool.Page("https://a.example/2")]
    assert not recorder.read("a", pages)
    assert not recorder.read("a", pages)
    assert recorder.read("b", [tool.Page("https://b.example")])
    assert fetch.call_count == 2


def test_an_unpublished_page_is_logged_without_failing_the_source(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "urllib.request.urlopen", Mock(side_effect=[error(404), reply(b"ok")])
    )
    recorder = tool.Recorder(":memory:")
    pages = [tool.Page("https://a.example/1"), tool.Page("https://a.example/2")]
    assert recorder.read("a", pages)
    assert [row[3] for row in rows(recorder)] == ["HTTP 404", None]


def test_an_index_that_cannot_be_followed_is_still_kept(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    index = b'{"games": [{"game_id": null}]}'
    monkeypatch.setattr("urllib.request.urlopen", Mock(side_effect=[reply(index)]))
    recorder = tool.Recorder(":memory:")
    assert not recorder.read("omnibus", tool.sources([16])["omnibus"])
    ((_, status, body, failure),) = rows(recorder)
    assert (status, failure) == (200, "AttributeError")
    assert body is not None


def test_an_unchanged_answer_keeps_the_body_already_held(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = reply(b"8.1 carries")
    first.headers["ETag"] = "abc"
    fetch = Mock(side_effect=[first, error(304)])
    monkeypatch.setattr("urllib.request.urlopen", fetch)
    recorder = tool.Recorder(":memory:")
    for _ in range(2):
        assert recorder.read("site", [tool.Page("https://example.com")])
    assert fetch.call_args.args[0].get_header("If-none-match") == "abc"
    (_, _, before, _), (_, status, after, failure) = rows(recorder)
    assert (status, after, failure) == (304, before, None)


def test_a_signal_page_saves_its_pages_until_it_changes(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    signal = tool.Page(
        "https://a.example/run",
        children=tool.always(["https://a.example/data"]),
        signal=True,
    )
    answers = [b"run 1", b"data", b"run 1", b"run 2", b"data 2"]
    fetch = Mock(side_effect=[reply(body) for body in answers])
    monkeypatch.setattr("urllib.request.urlopen", fetch)
    recorder = tool.Recorder(":memory:")
    for _ in range(3):
        assert recorder.read("a", [signal])
    assert fetch.call_count == len(answers)


@pytest.mark.parametrize("code", [404, 500])
def test_a_signal_is_followed_again_after_a_page_is_missed(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    signal = tool.Page(
        "https://a.example/run",
        children=tool.always(["https://a.example/data"]),
        signal=True,
    )
    fetch = Mock(
        side_effect=[reply(b"run"), error(code), reply(b"run"), reply(b"data")]
    )
    monkeypatch.setattr("urllib.request.urlopen", fetch)
    recorder = tool.Recorder(":memory:")
    recorder.read("a", [signal])
    assert recorder.read("a", [signal])
    assert fetch.call_count == 4


def test_one_failing_source_leaves_the_others_recorded(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fetch(request: Any, timeout: int) -> MagicMock:
        if "bad" in request.full_url:
            raise error(429)
        return reply(b"ok")

    monkeypatch.setattr("urllib.request.urlopen", fetch)
    recorder = tool.Recorder(str(tmp_path / "history.sqlite3"))
    found = {n: [tool.Page(f"https://{n}.example")] for n in ("bad", "one", "two")}
    assert recorder.once(found) == ["bad"]
    assert sum(row[3] is None for row in rows(recorder)) == 2


def test_players_trading_points_is_a_change(tool: SimpleNamespace) -> None:
    pattern = tool.sources([16])["alexandria"][0].records
    player = '{{"key":"{}","ranks":{{"x":{}}},"points":{{"x":{}}}}}'
    board = (player.format("a", 1, 12) + player.format("b", 2, 10)).encode()
    swapped = (player.format("a", 1, 10) + player.format("b", 2, 12)).encode()
    reranked = (player.format("a", 2, 12) + player.format("b", 1, 10)).encode()
    assert tool.digest(board, pattern) != tool.digest(swapped, pattern)
    assert tool.digest(board, pattern) == tool.digest(reranked, pattern)


def test_records_are_compared_whatever_their_order(tool: SimpleNamespace) -> None:
    pattern = tool.sources([16])["cbs"][0].records
    one = b'<player id="1">\n<stat>8.1</stat>\n<stat>3.0</stat>\n</player>'
    swapped = b'<player id="1">\n<stat>3.0</stat>\n<stat>8.1</stat>\n</player>'
    two = b'<player id="2">\n<stat>5.0</stat>\n</player>'
    assert tool.digest(one + two, pattern) == tool.digest(two + swapped, pattern)
    assert tool.digest(one, pattern) != tool.digest(two, pattern)


@pytest.mark.parametrize(
    ("title", "rows", "posted"),
    [("Week 17", '{"id":1}', 5), ("Week 17", "", 0), ("2025 Week 18", '{"id":1}', 0)],
)
def test_fantasypros_positions_are_read_only_for_a_posted_week(
    tool: SimpleNamespace, title: str, rows: str, posted: int
) -> None:
    quarterbacks = next(
        page for page in tool.sources([17])["fantasypros"] if page.children
    )
    body = (
        f'{{"title":"Fantasy Football Projections - {title}","rows":[{rows}]}}'.encode()
    )
    assert len(quarterbacks.children(body)) == posted


def test_repeated_failures_stop_a_source_for_this_poll(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    fetch = Mock(side_effect=TimeoutError)
    monkeypatch.setattr("urllib.request.urlopen", fetch)
    recorder = tool.Recorder(":memory:")
    pages = [tool.Page(f"https://a.example/{n}") for n in range(9)]
    assert not recorder.read("a", pages)
    assert fetch.call_count == 3


def test_every_page_has_its_own_name(tool: SimpleNamespace) -> None:
    found = tool.sources([16, 17, 18], "1", "2")
    names = [page.url for pages in found.values() for page in pages]
    assert len(names) == len(set(names))
    assert {"fantasysharks", "fleaflicker"} <= found.keys()
    assert not {"fantasysharks", "fleaflicker"} & tool.sources([16]).keys()


def espn(rank: int, owned: float = 50.0) -> list[Any]:
    ranked = {"rankType": "PPR", "slotId": 2, "rankSourceId": 7, "rank": rank}
    return [
        {
            "id": 1,
            "status": "ONTEAM",
            "player": {
                "fullName": "A Player",
                "ownership": {"percentOwned": owned},
                "rankings": {"16": [ranked]},
                "outlooks": {"outlooksByWeek": {"16": "Start him."}},
                "seasonOutlook": "A long season.",
            },
        }
    ]


def sleeper(value: float, picks: int = 1) -> list[Any]:
    return [
        {
            "game_id": "g",
            "subject_id": "1",
            "wager_type": "receptions",
            "updated_at": 1,
            "pick_stats": {"counts": {"over": picks}},
            "recent_performance": {"values": [4]},
            "options": [
                {"outcome": "over", "outcome_value": value},
                {"outcome": "under", "outcome_value": 4.5},
            ],
        }
    ]


def bovada(price: str, popularity: int = 1) -> list[Any]:
    outcome = {"id": "o", "price": {"american": price}}
    groups = [
        {"id": group, "markets": [{"id": "m", "outcomes": [outcome]}]}
        for group in ("main", "props")
    ]
    event = {"id": "e", "popularity": popularity, "displayGroups": groups}
    return [{"path": [{"id": "241"}], "events": [event]}]


def polled(
    tool: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    source: str,
    bodies: list[Any],
    recorder: Any = None,
) -> Any:
    replies = [reply(json.dumps(body).encode()) for body in bodies]
    monkeypatch.setattr("urllib.request.urlopen", Mock(side_effect=replies))
    monkeypatch.setattr("time.time", Mock(side_effect=itertools.count(1000)))
    recorder = recorder or tool.Recorder(":memory:")
    for _ in bodies:
        assert recorder.read(source, tool.sources([16])[source])
    return recorder


def versions(recorder: Any) -> dict[str, list[Any]]:
    found: dict[str, list[Any]] = {}
    for item, value in recorder.db.execute(
        "SELECT item,value FROM items ORDER BY finished"
    ):
        found.setdefault(item, []).append(value and json.loads(value))
    return found


@pytest.mark.parametrize(
    ("source", "bodies", "moved", "still"),
    [
        (
            "espn-ranks",
            [{"players": espn(3)}, {"players": espn(3, 51)}, {"players": espn(5, 52)}],
            {"1|rank|16|PPR|2|7"},
            {"page", "1", "1|outlook|16", "1|outlook|season"},
        ),
        (
            "sleeper-lines",
            [sleeper(5.5), sleeper(5.5, picks=9), sleeper(6.5, picks=12)],
            {"g|1|receptions|over"},
            {"g|1|receptions", "g|1|receptions|under", "g|1|receptions|recent"},
        ),
        (
            "bovada",
            [bovada("-110"), bovada("-110", 2), bovada("-120", 3)],
            {"e|main|m|o", "e|props|m|o"},
            {"league|241", "e", "e|main", "e|props", "e|main|m", "e|props|m"},
        ),
    ],
)
def test_a_split_page_keeps_only_the_items_that_changed(
    tool: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    source: str,
    bodies: list[Any],
    moved: set[str],
    still: set[str],
) -> None:
    recorder = polled(tool, monkeypatch, source, bodies)
    kept = versions(recorder)
    assert {item for item, values in kept.items() if len(values) == 2} == moved
    assert {item for item, values in kept.items() if len(values) == 1} == still
    assert recorder.db.execute("SELECT count(*) FROM bodies").fetchone() == (0,)
    assert [row[1:] for row in rows(recorder)] == [(200, None, None)] * 3


def test_an_item_that_leaves_and_returns_is_kept_each_time(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    line = sleeper(5.5)
    recorder = polled(tool, monkeypatch, "sleeper-lines", [line, [], [], line])
    first, gone, back = versions(recorder)["g|1|receptions|over"]
    assert gone is None
    assert first == back == {"outcome": "over", "outcome_value": 5.5}


def test_a_restart_compares_with_the_items_already_held(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    history = str(tmp_path / "history.sqlite3")
    lines = [sleeper(5.5), []]
    polled(tool, monkeypatch, "sleeper-lines", lines, tool.Recorder(history))
    again = polled(tool, monkeypatch, "sleeper-lines", [[]], tool.Recorder(history))
    assert {len(values) for values in versions(again).values()} == {2}


@pytest.mark.parametrize(
    "body", [sleeper(5.5) * 2, [{"game_id": "g"}], {"error": "moved"}, {}]
)
def test_a_page_that_cannot_be_split_is_kept_whole(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, body: Any
) -> None:
    recorder = polled(tool, monkeypatch, "sleeper-lines", [body])
    (data,) = recorder.db.execute("SELECT data FROM bodies").fetchone()
    assert json.loads(gzip.decompress(data)) == body
    assert versions(recorder) == {}


def test_requests_are_spaced_evenly_however_many_there_are(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock, asked = [0.0], []

    def answer(request: Any, timeout: int) -> MagicMock:
        asked.append(clock[0])
        # A slow reply takes from the wait after it.
        clock[0] += 2
        return reply(b"{}")

    monkeypatch.setattr("time.time", lambda: clock[0])
    monkeypatch.setattr(
        "time.sleep", lambda wait: clock.__setitem__(0, clock[0] + wait)
    )
    monkeypatch.setattr("urllib.request.urlopen", answer)
    recorder = tool.Recorder(":memory:")
    more = [f"https://example.com/{number}" for number in range(9)]
    pages = [tool.Page("https://example.com", children=tool.always(more))]

    assert recorder.read("site", pages)
    assert {after - before for before, after in itertools.pairwise(asked)} == {24}

    asked.clear()
    assert recorder.read("alone", [tool.Page("https://example.com/alone")])
    assert clock[0] == asked[0] + 2


def test_an_index_that_grows_does_not_stretch_the_round(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = [0.0]
    monkeypatch.setattr("time.time", lambda: clock[0])
    monkeypatch.setattr(
        "time.sleep", lambda wait: clock.__setitem__(0, clock[0] + wait)
    )
    sizes = iter([1, 1, 47, 1])
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda request, timeout: reply(
            json.dumps(
                next(sizes) if request.full_url.endswith("index") else 0
            ).encode()
        ),
    )
    recorder = tool.Recorder(":memory:")
    page = tool.Page(
        "https://example.com/index",
        children=lambda body: [
            tool.Page(f"https://example.com/{number}")
            for number in range(json.loads(body))
        ],
    )
    for _ in range(4):
        before = clock[0]
        assert recorder.read("site", [page])
        assert clock[0] - before < 240
