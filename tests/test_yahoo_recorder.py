"""Feed the standalone recorder Yahoo-shaped replies without credentials or a network."""

import gzip
import json
import runpy
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

TOOL = Path(__file__).parents[1] / "tools/yahoo-recorder/recorder.py"
KEY = "470.p.1"
LEAGUE = "470.l.1"
PUBLIC = "470.l.public"


@pytest.fixture
def recorder() -> SimpleNamespace:
    return SimpleNamespace(**runpy.run_path(str(TOOL)))


@pytest.fixture
def db(recorder: SimpleNamespace, tmp_path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(tmp_path / "history.sqlite3")
    db.executescript(recorder.SCHEMA)
    return db


def response(league: dict[str, Any], code: int = 200, **headers: str) -> Mock:
    headers["Content-Encoding"] = "gzip"
    return Mock(
        status=code,
        getheader=headers.get,
        read=Mock(
            return_value=gzip.compress(
                json.dumps({"fantasy_content": {"league": league}}).encode()
            )
        ),
    )


def line(week: int, points: str = "3.14") -> list[dict[str, Any]]:
    when = {"coverage_type": "week", "week": str(week)}
    return [
        {"player_projected_points": {**when, "total": points}},
        {
            "player_projected_stats": {
                **when,
                "stats": [{"stat": {"stat_id": 4, "value": "99.9"}}],
            }
        },
        {"player_points": {**when, "total": "18.2"}},
    ]


def replies(
    points: str = "3.14", status: str = "Q", key: str = KEY, *, end_week: str = "18"
) -> list[Mock]:
    base = {
        "league_key": LEAGUE,
        "current_week": "16",
        "season": "2026",
        "end_week": end_week,
    }
    profile = {
        "player_key": KEY,
        "name": {"full": "A Player"},
        "eligible_positions": [{"position": "QB"}],
        "status": status,
        "percent_owned": {"value": "90"},
        "ranks": [{"rank": 2}],
        "ownership": {"ownership_type": "team", "owner_team_name": "private"},
    }
    return [
        response({**base, "settings": {"stat_modifiers": {"stats": []}}}),
        response({**base, "players": [{"player": profile}]}, ETag="v1", Age="45"),
        batch(line(16, points) + line(17), key),
    ]


def batch(lines: list[dict[str, Any]], key: str = KEY) -> Mock:
    return response(
        {
            "league_key": LEAGUE,
            "current_week": "16",
            "players": [
                {"player": {"player_key": key, "player_stats_collection": lines}}
            ],
        }
    )


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Mock:
    conn = Mock()
    monkeypatch.setattr("http.client.HTTPSConnection", Mock(return_value=conn))
    return conn


def test_preserves_original_revisions_and_distinguishes_zero_from_missing(
    recorder: SimpleNamespace, db: sqlite3.Connection, server: Mock
) -> None:
    server.getresponse.side_effect = (
        replies() + replies() + replies("0", "O") + replies("-") + replies()
    )
    reader = recorder.Reader()
    for _ in range(5):
        assert recorder.poll(db, reader, PUBLIC, [16, 17])
    assert db.execute("SELECT changes FROM polls ORDER BY id").fetchall() == [
        (5,),
        (0,),
        (2,),
        (2,),
        (1,),
    ]
    versions = [
        json.loads(r[0])
        for r in db.execute("SELECT value FROM versions WHERE week=16 ORDER BY poll")
    ]
    assert [v["player_projected_points"] for v in versions] == [3.14, 0, None, 3.14]
    assert versions[0]["player_points"] == 18.2
    assert versions[0]["player_projected_stats"] == {"4": 99.9}
    profiles = [
        json.loads(r[0])
        for r in db.execute(
            "SELECT value FROM versions WHERE kind='player' ORDER BY poll"
        )
    ]
    assert [p["status"] for p in profiles] == ["Q", "O", "Q"]
    assert profiles[0]["percent_owned"]["value"] == "90"
    assert profiles[0]["ranks"] == [{"rank": 2}]
    assert profiles[0]["eligible_positions"] == [{"position": "QB"}]
    assert "private" not in str(profiles)


def test_validator_scoped_to_exact_read_and_only_after_complete_body(
    recorder: SimpleNamespace, db: sqlite3.Connection, server: Mock
) -> None:
    second = replies()
    second[1] = response({}, 304)
    server.getresponse.side_effect = replies() + second
    reader = recorder.Reader()
    for _ in range(2):
        assert recorder.poll(db, reader, PUBLIC, [16, 17])
    requests = server.request.call_args_list
    assert len(requests) == 6
    assert all(call.args[0] == "GET" for call in requests)
    assert "week=16,17;" in requests[2].args[1]
    assert [
        i
        for i, c in enumerate(requests)
        if c.kwargs["headers"].get("If-None-Match") == "v1"
    ] == [4]
    assert reader.reads[1]["wire"] == 0
    assert db.execute("SELECT changes FROM polls WHERE id=2").fetchone() == (0,)


def test_failure_cannot_publish_a_partial_snapshot(
    recorder: SimpleNamespace, db: sqlite3.Connection, server: Mock
) -> None:
    server.getresponse.side_effect = (
        replies() + replies("0", "O", "470.p.2") + replies()
    )
    reader = recorder.Reader()
    assert recorder.poll(db, reader, PUBLIC, [16, 17])
    assert not recorder.poll(db, reader, PUBLIC, [16, 17])
    assert not reader.cache
    assert recorder.poll(db, reader, PUBLIC, [16, 17])
    assert db.execute(
        "SELECT failure IS NULL, changes FROM polls ORDER BY id"
    ).fetchall() == [(1, 5), (0, None), (1, 0)]
    assert db.execute("SELECT DISTINCT poll FROM versions").fetchall() == [(1,)]


@pytest.mark.parametrize("code", [401, 403, 429, 999])
def test_stops_on_throttle_and_keeps_the_cooldown(
    recorder: SimpleNamespace, db: sqlite3.Connection, server: Mock, code: int
) -> None:
    server.getresponse.side_effect = [response({}, code, **{"Retry-After": "7200"})]
    assert not recorder.poll(db, recorder.Reader(), PUBLIC, None)
    assert server.request.call_count == 1
    assert db.execute("SELECT next_poll-finished FROM polls").fetchone() == (7200,)


def test_bad_or_incomplete_week_is_not_a_zero(
    recorder: SimpleNamespace, db: sqlite3.Connection, server: Mock
) -> None:
    server.getresponse.side_effect = replies()
    assert not recorder.poll(db, recorder.Reader(), PUBLIC, [16, 17, 18])
    assert not db.execute("SELECT * FROM versions").fetchall()
    with pytest.raises(ValueError):
        recorder.weekly({"player_stats_collection": line(18)}, [16])
    with pytest.raises(ValueError):
        recorder.weekly({"player_stats_collection": line(16) * 2}, [16])


@pytest.mark.parametrize("score_week", [15, 16])
def test_league_specific_records_do_not_include_manager_details(
    recorder: SimpleNamespace, db: sqlite3.Connection, server: Mock, score_week: int
) -> None:
    base = {
        "league_key": LEAGUE,
        "current_week": "16",
        "num_teams": 1,
        "start_week": "16",
        "end_week": "17",
        "season": "2026",
    }
    team = {
        "team_key": "470.l.1.t.1",
        "waiver_priority": 2,
        "name": "private",
        "managers": [{"guid": "private"}],
    }
    tx = {
        "transaction_key": "tx",
        "type": "add",
        "timestamp": "123",
        "players": [
            {
                "player": {
                    "player_key": KEY,
                    "transaction_data": {
                        "destination_team_name": "private",
                        "destination_team_key": team["team_key"],
                    },
                }
            }
        ],
    }
    meta = response(
        {
            **base,
            "settings": {},
            "standings": {"teams": [{"team": team}]},
            "transactions": [{"transaction": tx}],
            "scoreboard": {
                "matchups": [
                    {"matchup": {"week": score_week, "teams": [{"team": team}]}}
                ]
            },
        }
    )
    player = {
        "player_key": KEY,
        "selected_position": {"week": "16", "position": "QB"},
        "is_editable": 0,
    }
    roster = response(
        {
            **base,
            "teams": [{"team": {**team, "roster": {"players": [{"player": player}]}}}],
        }
    )
    server.getresponse.side_effect = [meta, *replies()[1:], roster] + replies()
    reader = recorder.Reader()
    if score_week != 16:
        assert not recorder.poll(db, reader, LEAGUE, [16, 17])
        assert db.execute("SELECT count(*) FROM versions").fetchone() == (0,)
        return
    assert recorder.poll(db, reader, LEAGUE, None)
    assert "week=16,17;" in server.request.call_args_list[2].args[1]
    facts = {k: json.loads(v) for k, v in db.execute("SELECT kind,value FROM versions")}
    assert facts["standing"]["waiver_priority"] == 2
    assert facts["roster"][KEY]["is_editable"] == 0
    assert (
        facts["transactions"][0]["players"][KEY][0]["destination_team_key"]
        == team["team_key"]
    )
    assert "private" not in str(facts)
    assert recorder.poll(db, reader, PUBLIC, [16, 17])
    assert db.execute(
        "SELECT count(DISTINCT league) FROM versions WHERE kind='week'"
    ).fetchone() == (2,)


def test_invalid_data_is_not_logged_or_kept(
    recorder: SimpleNamespace,
    db: sqlite3.Connection,
    server: Mock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    broken = replies()
    broken[0] = response(
        {
            "league_key": LEAGUE,
            "current_week": "16",
            "season": "2026",
            "settings": {"stat_modifiers": {"value": float("inf")}},
        }
    )
    server.getresponse.side_effect = replies("private value") + broken + replies()
    reader = recorder.Reader()
    for _ in range(2):
        assert not recorder.poll(db, reader, PUBLIC, [16, 17])
    assert "private value" not in capsys.readouterr().out
    assert db.execute("SELECT failure FROM polls ORDER BY id").fetchall() == [
        ("ValueError",),
        ("ValueError",),
    ]
    assert db.execute("SELECT count(*) FROM versions").fetchone() == (0,)
    assert recorder.poll(db, reader, PUBLIC, [16, 17])


@pytest.mark.parametrize("weeks", [None, [15]])
def test_can_recheck_final_week_after_rollover(
    recorder: SimpleNamespace,
    db: sqlite3.Connection,
    server: Mock,
    weeks: list[int] | None,
) -> None:
    server.getresponse.side_effect = [
        *replies(end_week="15")[:2],
        batch(line(15)),
    ]
    assert recorder.poll(db, recorder.Reader(), PUBLIC, weeks)
    assert "week=15;" in server.request.call_args_list[2].args[1]


def test_explicit_week_outside_league_season_stops_before_pool_read(
    recorder: SimpleNamespace, db: sqlite3.Connection, server: Mock
) -> None:
    server.getresponse.return_value = replies(end_week="17")[0]
    assert not recorder.poll(db, recorder.Reader(), LEAGUE, [17, 18])
    assert server.request.call_count == 1
    assert db.execute("SELECT failure FROM polls").fetchone() == (
        "requested week outside the fantasy season",
    )


def test_default_batches_keep_previous_week_for_corrections_and_stop_at_18(
    recorder: SimpleNamespace, db: sqlite3.Connection, server: Mock
) -> None:
    server.getresponse.side_effect = [
        *replies()[:2],
        batch(line(15) + line(16) + line(17)),
        batch(line(18)),
    ]
    assert recorder.poll(db, recorder.Reader(), PUBLIC, None)
    assert "week=15,16,17;" in server.request.call_args_list[2].args[1]
    assert "week=18;" in server.request.call_args_list[3].args[1]
    start, due, weeks = db.execute(
        "SELECT started,next_poll,weeks FROM polls"
    ).fetchone()
    assert due - start == 300
    assert json.loads(weeks) == [15, 16, 17, 18]
