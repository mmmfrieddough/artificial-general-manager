"""Exercise the standalone Sleeper recorder without network access."""

import gzip
import json
import runpy
import sqlite3
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from urllib.error import HTTPError

import pytest

TOOL = Path(__file__).parents[1] / "tools/sleeper-recorder/recorder.py"
PATH = "projections/nfl/2026/16?season_type=regular"
LINE = {
    "season": "2026",
    "season_type": "regular",
    "category": "proj",
    "week": 16,
    "company": "rotowire",
    "player_id": "1",
    "stats": {"pts_ppr": 0},
}


@pytest.fixture
def recorder() -> SimpleNamespace:
    return SimpleNamespace(**runpy.run_path(str(TOOL)))


@pytest.fixture
def db(recorder: SimpleNamespace) -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.executescript(recorder.SCHEMA)
    return db


def reply(value: object) -> MagicMock:
    response = MagicMock(
        status=200, headers={"ETag": "abc", "Age": "71", "Content-Encoding": "gzip"}
    )
    response.read.return_value = gzip.compress(json.dumps(value).encode())
    return response


def error(code: int, retry: str | None = None) -> HTTPError:
    headers = Message()
    if retry:
        headers["Retry-After"] = retry
    return HTTPError(PATH, code, "error", headers, None)


def test_cache_history_and_scope(
    recorder: SimpleNamespace, db: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = [LINE, {**LINE, "player_id": "2", "stats": {"adp_dd_ppr": 1000}}]
    fetch = Mock(
        side_effect=[
            reply(lines),
            error(304),
            error(304),
            reply([LINE]),
            reply(lines),
            error(304),
        ]
    )
    monkeypatch.setattr("urllib.request.urlopen", fetch)
    for _ in range(5):
        assert recorder.record(db, PATH, 300) == (True, False)
    assert recorder.record(db, PATH.replace("/16?", "/17?"), 300) == (False, False)
    assert fetch.call_args_list[1].args[0].get_header("If-none-match") == "abc"
    assert fetch.call_args.args[0].get_header("If-none-match") is None
    assert db.execute("SELECT count(*) FROM bodies").fetchone() == (0,)
    # The second player left the file at the fourth read and returned at the fifth.
    assert [
        (subject, read, value and json.loads(value))
        for subject, read, value in db.execute(
            "SELECT subject,read,value FROM records ORDER BY read,subject"
        )
    ] == [("1", 1, lines[0]), ("2", 1, lines[1]), ("2", 4, None), ("2", 5, lines[1])]
    assert db.execute("SELECT age FROM reads WHERE id=1").fetchone() == ("71",)


def test_only_a_changed_line_or_player_is_kept_again(
    recorder: SimpleNamespace, db: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    def row(stamp: int, points: float, status: str | None) -> dict[str, object]:
        player = {"injury_status": status}
        times = {"updated_at": stamp, "last_modified": stamp}
        return {**LINE, **times, "stats": {"pts_ppr": points}, "player": player}

    answers = [
        row(1, 9.5, None),
        row(2, 9.5, None),
        row(3, 9.5, "Out"),
        row(4, 0, "Out"),
    ]
    monkeypatch.setattr(
        "urllib.request.urlopen", Mock(side_effect=[reply([line]) for line in answers])
    )
    for _ in answers:
        assert recorder.record(db, PATH, 300) == (True, False)
    kept = db.execute("SELECT path,read,updated FROM records ORDER BY read,path")
    assert kept.fetchall() == [
        ("player", 1, None),
        (PATH, 1, 1),
        ("player", 3, None),
        (PATH, 4, 4),
    ]


def test_bad_read_does_not_poison_cache_or_other_weeks(
    recorder: SimpleNamespace, db: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    fetch = Mock(
        side_effect=[reply([{**LINE, "week": 17}]), reply([LINE]), reply([LINE])]
    )
    monkeypatch.setattr("urllib.request.urlopen", fetch)
    monkeypatch.setitem(
        recorder.poll.__globals__,
        "sources",
        lambda *_: [(PATH, 300), (PATH + "a", 300)],
    )
    assert not recorder.poll(db, 2026, [16])
    assert db.execute("SELECT hash IS NULL FROM reads ORDER BY id").fetchall() == [
        (1,),
        (0,),
    ]
    assert recorder.record(db, PATH, 300) == (True, False)
    assert fetch.call_args.args[0].get_header("If-none-match") is None


def test_limits_and_restart(
    recorder: SimpleNamespace, db: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    fetch = Mock(side_effect=[reply({"1": {}}), error(429, "7200")])
    monkeypatch.setattr("urllib.request.urlopen", fetch)
    for _ in range(2):
        assert recorder.record(db, recorder.PLAYERS, 86400) == (True, False)
    assert not recorder.poll(db, 2026, [16, 17])
    assert fetch.call_count == 2
    assert db.execute(
        "SELECT resume-finished FROM reads WHERE status=429"
    ).fetchone() == (7200,)
    assert recorder.cooldown(403, None, 10) == 3610
    assert recorder.cooldown(503, "Thu, 01 Jan 1970 00:10:00 GMT", 10) == 600


def test_regular_season_sources_and_placeholders(recorder: SimpleNamespace) -> None:
    paths = dict(recorder.sources(2026, [16, 18]))
    assert paths[PATH] == 300
    assert paths[recorder.PLAYERS] == 86400
    assert sum(p.endswith("/depth_chart") for p in paths) == 32
    recorder.validate("stats/nfl/2026/18?season_type=regular", [])
    recorder.validate("players/nfl/research/regular/2026/18", None)
    recorder.validate(
        "projections/nfl/2026?season_type=regular", [{**LINE, "week": None}]
    )
    for value in (
        [],
        [{**LINE, "stats": {"adp_dd_ppr": 1}}],
        [{**LINE, "category": "stat"}],
    ):
        with pytest.raises(ValueError):
            recorder.validate(PATH, value)


def test_slow_source_failure_stays_unhealthy_until_recovery(
    recorder: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = Mock(return_value=100000)
    monkeypatch.setattr("time.time", now)
    monkeypatch.setattr("os.umask", Mock())
    monkeypatch.setattr(
        "sys.argv",
        [
            "recorder.py",
            str(tmp_path / "db"),
            "--season",
            "2026",
            "--weeks",
            "16",
            "--once",
        ],
    )
    monkeypatch.setenv("PING_URL", "https://example.org/ping")
    monkeypatch.setitem(
        recorder.main.__globals__,
        "sources",
        lambda *_: iter([(PATH, 300), (recorder.PLAYERS, 86400)]),
    )
    fetch = Mock(
        side_effect=[
            reply([LINE]),
            error(503),
            error(304),
            error(429, "1800"),
            reply([LINE]),
            reply({"1": {}}),
            Mock(),
        ]
    )
    monkeypatch.setattr("urllib.request.urlopen", fetch)
    assert recorder.main() == 1
    assert recorder.main() == 1
    assert fetch.call_count == 2
    now.return_value += 300
    assert recorder.main() == 1
    assert fetch.call_count == 3
    now.return_value += 300
    assert recorder.main() == 1
    now.return_value += 900
    assert recorder.main() == 1
    assert fetch.call_count == 4
    now.return_value += 86400
    assert recorder.main() == 0
    fetch.assert_called_with("https://example.org/ping", timeout=10)
