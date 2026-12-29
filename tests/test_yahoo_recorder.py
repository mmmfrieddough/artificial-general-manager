"""Feed the standalone recorder Yahoo-shaped replies without credentials or a network."""

import gzip
import json
import re
import runpy
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

TOOL = Path(__file__).parents[1] / "tools/yahoo-recorder/recorder.py"
KEY = "470.p.1"
DEFENDER = "470.p.9"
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


PAGE = (
    f'<div data-url="?leagueKey={LEAGUE}"></div>'
    "<table><tr><td>Lock Benched Players:</td><td><b>No</b></td></tr>"
    "<tr><td>League Name:</td><td>private</td></tr></table>"
)


def page() -> Mock:
    return Mock(status=200, getheader={}.get, read=Mock(return_value=PAGE.encode()))


def schedule() -> dict[str, Any]:
    game = {
        "week": 16,
        "game_id": "123",
        "team_game_start_time": "1798153200",
        "currently_playing": 1,
        "url": "private",
    }
    player = {"player_key": KEY, "player_schedule": {"opponents": [{"opponent": game}]}}
    return {"league_key": LEAGUE, "current_week": "16", "players": [{"player": player}]}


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
        "primary_position": "DEF",
        "eligible_positions": [{"position": "DEF"}],
        "status": status,
        "player_notes": [
            {
                "player_note": {
                    "id": "1",
                    "provider": "test",
                    "headline": "Ready",
                    "text": "private",
                }
            }
        ],
        "matchup_rating": {"rating": 3, "comment": "private"},
        "is_keeper": {"kept": True, "cost": 7},
        "allowed_actions": {
            "1": {"action": "disabled_add", "reason": "not_in_league", "url": "private"}
        },
        "percent_owned": {"value": "90"},
        "player_ranks": [{"rank": 2}],
        "ownership": {"ownership_type": "team", "owner_team_name": "private"},
    }
    return [
        response({**base, "settings": {"stat_modifiers": {"stats": []}}}),
        response({**base, "players": [{"player": profile}]}, ETag="v1", Age="45"),
        batch(line(16, points) + line(17), key),
        response(schedule()),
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


def defender(path: str) -> Mock:
    """Answer the reads of individual defenders, which name no league."""
    player: dict[str, Any] = {"player_key": DEFENDER, "name": {"full": "A Defender"}}
    if weeks := re.search(r"stats_collection;types=week;week=([0-9,]+)", path):
        player["player_stats_collection"] = [
            {
                "player_projected_stats": {
                    "coverage_type": "week",
                    "week": week,
                    "stats": [{"stat": {"stat_id": 38, "value": "1.3"}}],
                }
            }
            for week in weeks[1].split(",")
        ]
    body = {"fantasy_content": {"game": {"players": [{"player": player}]}}}
    reply = response({})
    reply.read.return_value = gzip.compress(json.dumps(body).encode())
    return reply


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Mock:
    conn = Mock()

    def connect(*_: Any, **__: Any) -> Mock:
        link = Mock()

        def request(method: str, path: str, **kwargs: Any) -> None:
            if "/game/" in path:
                link.getresponse = lambda: defender(path)
            else:
                conn.request(method, path, **kwargs)
                link.getresponse = conn.getresponse

        link.request = request
        return link

    monkeypatch.setattr("http.client.HTTPSConnection", connect)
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
        # The rules, the members, the schedule, the ranks, and two players with two
        # weeks each.
        (10,),
        (0,),
        (2,),
        (2,),
        (1,),
    ]
    versions = [
        json.loads(r[0])
        for r in db.execute(
            "SELECT value FROM versions WHERE kind='week' AND week=16 AND subject=? ORDER BY poll",
            (KEY,),
        )
    ]
    assert [v["player_projected_points"] for v in versions] == [3.14, 0, None, 3.14]
    assert versions[0]["player_points"] == 18.2
    assert versions[0]["player_projected_stats"] == {"4": 99.9}
    profiles = [
        json.loads(r[0])
        for r in db.execute(
            "SELECT value FROM versions WHERE kind='player' AND subject=? ORDER BY poll",
            (KEY,),
        )
    ]
    assert [p["status"] for p in profiles] == ["Q", "O", "Q"]
    assert profiles[0]["percent_owned"]["value"] == "90"
    assert "ownership" not in profiles[0]
    assert db.execute("SELECT value FROM versions WHERE kind='ranks'").fetchall() == [
        ('[{"rank":2}]',)
    ]
    assert profiles[0]["eligible_positions"] == [{"position": "DEF"}]
    assert profiles[0]["is_keeper"]["cost"] == 7
    assert profiles[0]["allowed_actions"] == [
        {"action": "disabled_add", "reason": "not_in_league"}
    ]
    assert profiles[0]["player_notes"][0]["headline"] == "Ready"
    game = json.loads(
        db.execute(
            "SELECT value FROM versions WHERE kind='schedule' AND week=16"
        ).fetchone()[0]
    )
    assert game["currently_playing"] == 1
    assert game["team_game_start_time"] == "1798153200"
    assert "private" not in str((profiles, game))


def test_a_moving_count_does_not_repeat_the_profile(
    recorder: SimpleNamespace, db: sqlite3.Connection, server: Mock
) -> None:
    def counted(adds: str) -> list[Mock]:
        polled = replies()
        body = json.loads(gzip.decompress(polled[1].read.return_value))
        player = body["fantasy_content"]["league"]["players"][0]["player"]
        player["transactions"] = {"adds": adds, "drops": "2", "trades": "0"}
        polled[1].read.return_value = gzip.compress(json.dumps(body).encode())
        return polled

    server.getresponse.side_effect = counted("10") + counted("11")
    reader = recorder.Reader()
    for _ in range(2):
        assert recorder.poll(db, reader, PUBLIC, [16, 17])
    kept = db.execute(
        "SELECT kind,value FROM versions WHERE kind IN ('player','moves') "
        "AND subject=? ORDER BY kind,poll",
        (KEY,),
    ).fetchall()
    assert [kind for kind, _ in kept] == ["moves", "moves", "player"]
    assert [json.loads(value) for _, value in kept[:2]] == [
        ["10", "2", "0"],
        ["11", "2", "0"],
    ]


def test_the_public_pool_includes_individual_defenders(
    recorder: SimpleNamespace, db: sqlite3.Connection, server: Mock
) -> None:
    server.getresponse.side_effect = replies()
    assert recorder.poll(db, recorder.Reader(), PUBLIC, [16, 17])
    held = {
        (kind, week): json.loads(value)
        for kind, week, value in db.execute(
            "SELECT kind,week,value FROM versions WHERE subject=?", (DEFENDER,)
        )
    }
    assert held["player", 0]["name"] == "A Defender"
    assert held["week", 17] == {"player_projected_stats": {"38": 1.3}}
    members = db.execute("SELECT value FROM versions WHERE kind='members'").fetchone()
    assert json.loads(members[0]) == [KEY, DEFENDER]


@pytest.mark.parametrize("blank", [False, True])
def test_defenders_without_projections_fail_the_poll(
    recorder: SimpleNamespace,
    db: sqlite3.Connection,
    server: Mock,
    monkeypatch: pytest.MonkeyPatch,
    blank: bool,
) -> None:
    whole = defender

    def partial(path: str) -> Mock:
        reply = whole(path)
        if blank and "stats_collection" in path:
            text = gzip.decompress(reply.read.return_value)
            reply.read.return_value = gzip.compress(
                text.replace(b"player_projected_stats", b"player_stats")
            )
        return reply

    monkeypatch.setitem(globals(), "defender", partial)
    server.getresponse.side_effect = replies()
    assert recorder.poll(db, recorder.Reader(), PUBLIC, [16, 17]) is not blank
    assert (db.execute("SELECT count(*) FROM versions").fetchone() == (0,)) is blank


def test_a_player_in_both_pools_is_kept_from_the_scored_one(
    recorder: SimpleNamespace,
    db: sqlite3.Connection,
    server: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(globals(), "DEFENDER", KEY)
    server.getresponse.side_effect = replies()
    assert recorder.poll(db, recorder.Reader(), PUBLIC, [16, 17])
    (name,) = db.execute(
        "SELECT json_extract(value,'$.name') FROM versions WHERE kind='player'"
    ).fetchone()
    assert name == "A Player"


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
    assert len(requests) == 8
    assert all(call.args[0] == "GET" for call in requests)
    assert "week=16,17;" in requests[2].args[1]
    assert "extra_stat_ids=" in requests[2].args[1]
    assert [
        i
        for i, c in enumerate(requests)
        if c.kwargs["headers"].get("If-None-Match") == "v1"
    ] == [5]
    assert reader.reads[1]["wire"] == 0
    assert db.execute("SELECT changes FROM polls WHERE id=2").fetchone() == (0,)


def test_failure_cannot_publish_a_partial_snapshot(
    recorder: SimpleNamespace, db: sqlite3.Connection, server: Mock
) -> None:
    server.getresponse.side_effect = (
        replies() + replies("0", "O", "470.p.2")[:-1] + replies()
    )
    reader = recorder.Reader()
    assert recorder.poll(db, reader, PUBLIC, [16, 17])
    assert not recorder.poll(db, reader, PUBLIC, [16, 17])
    assert not reader.cache
    assert recorder.poll(db, reader, PUBLIC, [16, 17])
    assert db.execute(
        "SELECT failure IS NULL, changes FROM polls ORDER BY id"
    ).fetchall() == [(1, 10), (0, None), (1, 0)]
    assert db.execute("SELECT DISTINCT poll FROM versions").fetchall() == [(1,)]


@pytest.mark.parametrize("code", [400, 500, 502, 503, 504])
def test_retries_only_the_failed_read_once_per_poll(
    recorder: SimpleNamespace,
    db: sqlite3.Connection,
    server: Mock,
    monkeypatch: pytest.MonkeyPatch,
    code: int,
) -> None:
    sleep = Mock()
    monkeypatch.setattr("time.sleep", sleep)
    first, *rest = replies()
    error = response({}, code)
    server.getresponse.side_effect = [first, error, *rest, error, first, error]
    reader = recorder.Reader()
    assert recorder.poll(db, reader, PUBLIC, [16, 17])
    sleep.assert_called_once_with(10)
    assert server.request.call_args_list[1] == server.request.call_args_list[2]
    assert [r["status"] for r in reader.reads] == [200, code, *[200] * 5]
    assert not recorder.poll(db, reader, PUBLIC, [16, 17])
    assert sleep.call_count == 2
    assert db.execute("SELECT failure FROM polls ORDER BY id").fetchall() == [
        (None,),
        (f"HTTP {code}",),
    ]
    assert db.execute("SELECT DISTINCT poll FROM versions").fetchall() == [(1,)]


@pytest.mark.parametrize("code", [400, 401, 403, 429, 500, 503, 999])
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
        "faab_balance": 37,
        "name": "private",
        "managers": [{"guid": "private"}],
    }
    tx = {
        "transaction_key": "tx",
        "faab_bid": 3,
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
            "draft_results": [
                {
                    "draft_result": {
                        "team_key": team["team_key"],
                        "player_key": KEY,
                        "round": 2,
                        "team_name": "private",
                    }
                }
            ],
        }
    )
    board = response(
        {
            **base,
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
        "player_live_projected_points": {"week": 16, "total": "18.9"},
        "allowed_actions": {
            "1": {"action": "cant_cut", "reason": "cant_cut", "url": "private"}
        },
    }
    roster = response(
        {
            **base,
            "teams": [{"team": {**team, "roster": {"players": [{"player": player}]}}}],
        }
    )
    server.getresponse.side_effect = [
        meta,
        *replies()[1:3],
        board,
        roster,
        page(),
    ] + replies()
    reader = recorder.Reader()
    if score_week != 16:
        assert not recorder.poll(db, reader, LEAGUE, [16, 17])
        assert db.execute("SELECT count(*) FROM versions").fetchone() == (0,)
        return
    assert recorder.poll(db, reader, LEAGUE, None)
    assert "week=16,17;" in server.request.call_args_list[2].args[1]
    facts = {k: json.loads(v) for k, v in db.execute("SELECT kind,value FROM versions")}
    assert facts["site_rules"] == {"Lock Benched Players": "No"}
    assert facts["standing"]["waiver_priority"] == 2
    assert facts["standing"]["faab_balance"] == 37
    assert facts["transactions"][0]["faab_bid"] == 3
    assert facts["draft"][0]["round"] == 2
    assert facts["roster"] == [KEY]
    assert facts["slot"]["player_live_projected_points"]["total"] == "18.9"
    assert facts["slot"]["allowed_actions"][0]["reason"] == "cant_cut"
    assert facts["slot"]["is_editable"] == 0
    assert db.execute("SELECT subject FROM versions WHERE kind='slot'").fetchone() == (
        f"{team['team_key']} {KEY}",
    )
    assert (
        facts["transactions"][0]["players"][KEY][0]["destination_team_key"]
        == team["team_key"]
    )
    assert "private" not in str(facts)
    # Stats and the rest of the player are the same in every league.
    assert facts["week"].keys() == {"player_projected_points", "player_points"}
    assert facts["player"].keys() == {
        "primary_position",
        "eligible_positions",
        "allowed_actions",
        "is_keeper",
        "ownership",
    }
    assert "ranks" not in facts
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
    server.getresponse.side_effect = replies("private value")[:-1] + broken + replies()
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
        response(schedule()),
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
        response(schedule()),
    ]
    assert recorder.poll(db, recorder.Reader(), PUBLIC, None)
    assert "week=15,16,17;" in server.request.call_args_list[2].args[1]
    assert "week=18;" in server.request.call_args_list[3].args[1]
    start, due, weeks = db.execute(
        "SELECT started,next_poll,weeks FROM polls"
    ).fetchone()
    assert due - start == 300
    assert json.loads(weeks) == [15, 16, 17, 18]


@pytest.mark.parametrize("created", [True, False])
def test_league_only_keeps_previous_result_and_omits_weekly_pool(
    recorder: SimpleNamespace, db: sqlite3.Connection, server: Mock, created: bool
) -> None:
    base = {"league_key": LEAGUE, "current_week": 16, "num_teams": 1, "season": "2026"}
    team = {"team_key": LEAGUE + ".t.1", "roster": {"week": 16, "players": []}}
    rows = [{"team": team}]
    games = [
        {"matchup": {"week": w, "teams": rows, "winner_team_key": team["team_key"]}}
        for w in ((15, 16) if created else (15,))
    ]
    server.getresponse.side_effect = [
        response(
            {
                **base,
                "settings": {"uses_lock_eliminated_teams": 1},
                "standings": {"teams": rows},
                "transactions": [],
                "draft_results": [],
            }
        ),
        replies()[1],
        response({**base, "scoreboard": {"matchups": games}}),
        response({**base, "teams": rows}),
        page(),
    ]
    assert recorder.poll(db, recorder.Reader(), LEAGUE, [])
    assert db.execute("SELECT weeks FROM polls").fetchone() == ("[]",)
    assert db.execute(
        "SELECT week,json_array_length(value) FROM versions"
        " WHERE kind='scoreboard' ORDER BY week"
    ).fetchall() == [(15, 1), (16, int(created))]
    paths = [r.args[1] for r in server.request.call_args_list]
    assert len(paths) == 5
    assert "ownership,roster_actions" in paths[1]
    assert "scoreboard;week=15,16" in paths[2]
    assert "show_live_projected_points=1" in paths[3]
    assert not any("stats_collection" in path for path in paths)


def test_embedded_error_is_not_a_complete_response(
    recorder: SimpleNamespace, db: sqlite3.Connection, server: Mock
) -> None:
    server.getresponse.return_value = response(
        {"exceptions": [{"exception": {"message": "private"}}]}
    )
    assert not recorder.poll(db, recorder.Reader(), PUBLIC, None)
    assert db.execute("SELECT failure FROM polls").fetchone() == (
        "incomplete response",
    )
    assert not db.execute("SELECT * FROM versions").fetchall()


def test_settings_are_bound_to_the_exact_league(recorder: SimpleNamespace) -> None:
    assert not recorder.site_settings(PAGE, "461.l.1")
    assert not recorder.site_settings(PAGE.replace(LEAGUE, LEAGUE + "2"), LEAGUE)


@pytest.mark.parametrize(("served", "current"), [("16", 16), ("15", 17)])
def test_omitted_finished_scoreboard_is_not_a_success(
    recorder: SimpleNamespace, served: str, current: int
) -> None:
    board = {"matchups": [{"matchup": {"week": served, "teams": []}}]}
    with pytest.raises(ValueError, match="missing weekly matchups"):
        recorder.scoreboards(board, [15, 16], current)


def test_schedule_must_cover_the_same_defenses(recorder: SimpleNamespace) -> None:
    payload = schedule()
    for keys in ({KEY, "470.p.2"}, {"461.p.1"}):
        with pytest.raises(ValueError, match="defenses differ"):
            recorder.schedule(payload, keys)


def test_live_and_pregame_projections_are_separate_from_results(
    recorder: SimpleNamespace,
) -> None:
    live = {"week": 16, "coverage_type": "week"}
    lines = [
        *line(16),
        {"player_live_projected_points": {**live, "total": "12.5"}},
        {"player_live_points": {**live, "total": "3.2"}},
        {
            "player_live_stats": {
                **live,
                "stats": [{"stat": {"stat_id": 4, "value": "80"}}],
            }
        },
    ]
    result = recorder.weekly({"player_stats_collection": lines}, [16])[16]
    assert result["player_live_projected_points"] == 12.5
    assert result["player_projected_points"] == 3.14
    assert result["player_live_points"] == 3.2
    assert result["player_live_stats"] == {"4": 80}
    assert result["player_points"] == 18.2


def missing(key: str = "470.p.99001") -> Mock:
    error = response({}, 400)
    error.read.return_value = gzip.compress(
        json.dumps(
            {
                "error": {
                    "description": f"Player key {key} does not exist.",
                    "uri": "private",
                }
            }
        ).encode()
    )
    return error


def test_missing_player_can_recover_on_multiple_resources(
    recorder: SimpleNamespace,
    db: sqlite3.Connection,
    server: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleep = Mock()
    monkeypatch.setattr("time.sleep", sleep)
    first, second, *rest = replies()
    server.getresponse.side_effect = [
        missing(),
        missing(),
        first,
        missing("470.p.99002"),
        second,
        *rest,
    ]
    assert recorder.poll(db, recorder.Reader(), PUBLIC, [16, 17])
    raw = db.execute("SELECT reads FROM polls").fetchone()[0]
    assert "private" not in raw
    reads = json.loads(raw)
    assert [r["missing_player"] for r in reads if "missing_player" in r] == [
        "470.p.99001",
        "470.p.99001",
        "470.p.99002",
    ]
    assert [c.args[0] for c in sleep.call_args_list] == [10, 20, 10]
    assert server.request.call_args_list[0] == server.request.call_args_list[2]
    assert server.request.call_args_list[3] == server.request.call_args_list[4]


@pytest.mark.parametrize("spanning", [False, True])
def test_missing_player_retries_stay_bounded(
    recorder: SimpleNamespace,
    db: sqlite3.Connection,
    server: Mock,
    monkeypatch: pytest.MonkeyPatch,
    spanning: bool,
) -> None:
    sleep = Mock()
    monkeypatch.setattr("time.sleep", sleep)
    first = replies()[0]
    server.getresponse.side_effect = (
        [missing(), missing(), first, missing(), missing(), missing()]
        if spanning
        else [missing()] * 4
    )
    assert not recorder.poll(db, recorder.Reader(), PUBLIC, [16, 17])
    assert sleep.call_count == (4 if spanning else 3)
    assert db.execute("SELECT failure FROM polls").fetchone() == ("HTTP 400",)
    assert not db.execute("SELECT * FROM versions").fetchall()


@pytest.mark.parametrize("code", [401, 403, 429, 999])
def test_auth_or_throttle_without_retry_after(
    recorder: SimpleNamespace, db: sqlite3.Connection, server: Mock, code: int
) -> None:
    server.getresponse.side_effect = [response({}, code)]
    assert not recorder.poll(db, recorder.Reader(), PUBLIC, None)
    assert server.request.call_count == 1
    assert db.execute("SELECT next_poll-finished FROM polls").fetchone() == (3600,)


@pytest.mark.parametrize("recovers", [True, False])
def test_health_ping_requires_a_completed_poll(
    recorder: SimpleNamespace,
    tmp_path: Path,
    server: Mock,
    monkeypatch: pytest.MonkeyPatch,
    recovers: bool,
) -> None:
    monkeypatch.setattr(
        "sys.argv",
        [
            "recorder",
            str(tmp_path / "history.db"),
            "--once",
            "--league",
            PUBLIC,
            "--weeks",
            "16",
            "17",
        ],
    )
    monkeypatch.setattr("time.sleep", Mock())
    ping = Mock()
    monkeypatch.setattr("urllib.request.urlopen", ping)
    monkeypatch.setenv("PING_URL", "https://example.invalid/health")
    server.getresponse.side_effect = (
        [missing(), missing(), *replies()] if recovers else [missing()] * 4
    )
    assert recorder.main() == (0 if recovers else 1)
    assert ping.call_count == (1 if recovers else 0)
