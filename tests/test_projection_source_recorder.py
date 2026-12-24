"""Exercise the projection source recorder without network access."""

import gzip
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
        ]
    }
    pages = tool.espn_props(json.dumps(board).encode())
    assert len(pages) == 2
    assert all("/events/1/" in page.url for page in pages)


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


def test_a_graphql_error_is_a_failure(
    tool: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer = b'{"errors": [{"message": "no"}], "data": null}'
    monkeypatch.setattr("urllib.request.urlopen", Mock(side_effect=[reply(answer)]))
    recorder = tool.Recorder(":memory:")
    assert not recorder.read("fanduel", tool.sources([16])["fanduel"][:1])
    assert rows(recorder)[0][3] == "GraphQL errors"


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


def test_a_board_is_compared_by_its_players(tool: SimpleNamespace) -> None:
    pattern = tool.sources([16])["alexandria"][0].records

    def board(points: str, chunk: str) -> bytes:
        player = r"{\"key\":\"a:RB\",\"ranks\":{\"x\":1}," + chunk
        return f'<b {chunk}>{player}\\"points\\":{{\\"x\\":{points}}}}}'.encode()

    split = '"])</script><script nonce="1">self.__next_f.push([1,"'
    assert tool.digest(board("5.6", ""), pattern) == tool.digest(
        board("5.6", split), pattern
    )
    assert tool.digest(board("5.6", ""), pattern) != tool.digest(
        board("5.7", ""), pattern
    )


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
    names = [page.name for pages in found.values() for page in pages]
    assert len(names) == len(set(names))
    assert {"fantasysharks", "fleaflicker"} <= found.keys()
    assert not {"fantasysharks", "fleaflicker"} & tool.sources([16]).keys()
