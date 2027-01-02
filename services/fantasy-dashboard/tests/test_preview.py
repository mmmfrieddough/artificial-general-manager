import json
import subprocess
import sys
import time
from collections.abc import Iterator, Mapping
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from http.client import HTTPConnection
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest
from fantasy_engine import SeasonOdds, TeamOdds
from fantasy_state import (
    CURRENT,
    DRAFT_DAY,
    LEAGUE,
    MATCHUPS,
    PLAYS,
    SIMULATION,
    STATE_DIR_VARIABLE,
    Fact,
    Installation,
    install_profile,
    league_facts,
    open_history,
    open_history_store,
    open_model_runs,
    runner,
    week_runner,
)


@contextmanager
def preview(checkout: Path) -> Iterator[int]:
    checkout.mkdir()
    executable = Path(sys.executable).with_name("fantasy-dashboard-preview")
    with subprocess.Popen(
        [executable], cwd=checkout, env={}, stdout=subprocess.PIPE, text=True
    ) as process:
        try:
            assert process.stdout is not None
            address = urlsplit(process.stdout.readline().split()[-1])
            assert address.hostname == "127.0.0.1"
            assert address.port is not None
            yield address.port
        finally:
            process.terminate()
            process.wait(timeout=5)


def request(
    port: int, path: str, *, method: str = "GET", host: str | None = None
) -> tuple[int, bytes]:
    with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as connection:
        connection.request(method, path, headers={"Host": host} if host else {})
        response = connection.getresponse()
        return response.status, response.read()


def test_previews_follow_only_their_own_checkout(tmp_path: Path) -> None:
    first = tmp_path / "one"
    with preview(first) as one, preview(tmp_path / "two") as two:
        assert one != two
        for route in (
            "/",
            "/matchup",
            "/season",
            "/sources",
            "/connection.js",
            "/dashboard.css",
            "/dashboard.js",
            "/graph.js",
            "/matchup.css",
            "/matchup.js",
            "/needle.js",
            "/theme.js",
        ):
            assert request(one, route)[0] == 200
        assert request(one, "/api/sources") == (200, b"[]")
        assert request(one, "/api/matchup") == (200, b"{}")
        assert request(one, "/api/season") == (200, b"{}")
        assert request(one, "/api/matchup/week") == (200, b"{}")
        assert not (first / ".run").exists()

        path = first / ".run/state/history.sqlite3"
        with closing(open_history_store(path)) as history:
            history.record_attempt(
                source=LEAGUE, started_at=1, finished_at=2, outcome="read"
            )
            status, body = request(one, "/api/sources")
            assert status == 200
            assert json.loads(body) == [{"source": LEAGUE, "last_read": 2}]
            assert request(two, "/api/sources") == (200, b"[]")

    with pytest.raises(ConnectionRefusedError):
        request(one, "/")


def test_preview_exposes_only_its_routes(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    with preview(checkout) as port:
        assert request(port, "/api/sources", host="outside.example")[0] == 403
        assert request(port, "/api/sources", method="POST")[0] == 405
        assert request(port, "/../server.py")[0] == 404
        state = checkout / ".run/state"
        state.mkdir(parents=True)
        history = state / "history.sqlite3"
        history.write_bytes(b"invalid database")
        assert request(port, "/.run/state/history.sqlite3")[0] == 404
        assert request(port, "/api/sources")[0] == 503
        assert history.read_bytes() == b"invalid database"


class Odds:
    def version(self) -> str:
        return "week-model"

    def advance(
        self, state: Mapping[str, Any], *, runs: int, **_: object
    ) -> tuple[int, Any, Any]:
        if state["play"] == 2:
            raise ValueError("a game has no projections")
        odds = {"home": 1, "win_chance": 0.7, "margins": [1, 2, 3, 4, 5]}
        if state["play"] != 1:
            odds["projected"] = [101.5, 98.25]
        points = {"1": 8.5, "2": 20.0}
        held = {"B at A": "it is in overtime"} if state["play"] == 3 else {}
        game = {"id": 101, "home": "PHI", "away": "HOU", "said": "A run", "play": 1}
        starter = {"id": 7, "slot": 2, "name": "A Back", "game": 101, "points": 8.5}
        answer = {
            "matchups": [odds],
            "points": points,
            "held": held,
            "games": [game | {"last_play": "A. up the middle", "effects": {1: 0.013}}],
            "rest": [{"id": 102, "home": "NYJ", "away": "NE", "over": True}],
            "swings": {1: {101: 0.2}},
            "lineups": {"1": [starter]},
        }
        answer["counted"] = [
            {"id": 101, "at": 50, "teams": [2]},
            {"id": 102, "at": 50, "teams": [4]},
        ]
        if state["play"] == 4:
            answer |= {"matchups": [], "points": {}, "unplayed": {"2": "no kicker"}}
        return runs, [], answer


ODDS = week_runner.week_kind(Odds())


def submit_week(play: int) -> None:
    week_runner.submit(
        ODDS,
        {"play": play},
        season=2026,
        league=12,
        period=16,
        state_at=datetime.fromtimestamp(100 + play, UTC),
        runs=10,
        refined=10,
    )


def test_bound_team_views(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    checkout = tmp_path / "checkout"
    state = checkout / ".run/state"
    monkeypatch.setenv(STATE_DIR_VARIABLE, str(state))
    with preview(checkout) as port:
        install_profile(Installation(season=2026, league_id=12, team_id=2))
        assert json.loads(request(port, "/api/matchup")[1]) == {"season": 2026}
        assert json.loads(request(port, "/api/season")[1]) == {
            "season": 2026,
            "model": None,
        }
        assert not list(state.glob("*.sqlite3"))
        with closing(open_model_runs()) as runs:
            for league in (12, 13):
                runs.record(
                    season=2026,
                    league_id=league,
                    as_of=datetime.fromtimestamp(10, UTC),
                    model=f"model-{league}",
                    odds=SeasonOdds(
                        runs=100,
                        seed=0,
                        teams=(
                            TeamOdds(1, 0.9, 0.3, 0.4),
                            TeamOdds(2, 0.8, 0.1, 0.25),
                        ),
                    ),
                )

        settings = {
            "name": "League",
            "scheduleSettings": {
                "matchupPeriodCount": 14,
                "matchupPeriods": {"16": [16, 17]},
                "divisions": [],
            },
        }
        game = {
            "id": 1,
            "matchupPeriodId": 16,
            "winner": "UNDECIDED",
            "playoffTierType": "WINNERS_BRACKET",
            "home": {"teamId": 1, "totalPoints": 0},
            "away": {
                "teamId": 2,
                "totalPoints": 0,
                "totalPointsLive": 12.3,
                "totalProjectedPointsLive": 86.5,
                "winProbability": 0.31,
            },
        }
        scope = {"league_id": 12}
        with closing(open_history()) as history:
            history.record_attempt(
                source=LEAGUE,
                started_at=11,
                finished_at=12,
                outcome="read",
                scope=scope,
                season=2026,
                facts=(
                    *league_facts(2026, 12, "settings", {0: settings}),
                    *league_facts(
                        2026, 12, "status", {0: {"currentMatchupPeriod": 17}}
                    ),
                    *league_facts(
                        2026,
                        12,
                        "team",
                        {
                            1: {"name": "Home", "abbrev": "HOM"},
                            2: {"name": "Away", "owners": ["private"]},
                        },
                    ),
                ),
            )
            history.record_attempt(
                source=MATCHUPS,
                started_at=13,
                finished_at=14,
                outcome="read",
                scope={**scope, "matchup_period": 16},
                season=2026,
                facts=league_facts(
                    2026,
                    12,
                    "matchup",
                    {
                        1: game,
                        2: dict(game, id=2, matchupPeriodId=15),
                        3: dict(
                            game, id=3, home={"teamId": 3, "totalPoints": 0}, away=None
                        ),
                    },
                ),
            )
            history.record_attempt(
                source=SIMULATION,
                started_at=15,
                finished_at=16,
                outcome="read",
                scope=scope,
                season=2026,
                facts=tuple(
                    Fact(
                        "simulations",
                        (2026, 12, 2, run),
                        (
                            9,
                            json.dumps(
                                {
                                    "championPct": title,
                                    "playoffByePct": 0,
                                    "playoffPct": 0.5,
                                }
                            ),
                        ),
                    )
                    for run, title in [(CURRENT, 0.2), (DRAFT_DAY, 0.1)]
                ),
            )
            history.record_attempt(
                source=MATCHUPS,
                started_at=17,
                finished_at=18,
                outcome="failed",
                failure="transport",
            )

        before = {path: path.read_bytes() for path in state.glob("*.sqlite3")}
        views = {
            path: request(port, f"{path}?league_id=13&team_id=1")
            for path in ("/api/matchup", "/api/season")
        }
        for status, body in views.values():
            assert status == 200
            assert b"private" not in body
        matchup, season = (json.loads(body) for _, body in views.values())
        assert matchup["period"] == 16
        assert matchup["weeks"] == [16, 17]
        # The owner's is the away team's, and another matchup is shown as is.
        owners, others = matchup["matchups"]
        assert owners == {
            "id": 1,
            "bracket": "winner's bracket",
            "decision": None,
            "home": {
                "team": 1,
                "name": "Home",
                "short": "HOM",
                "points": 0,
                "projected": None,
                "mine": False,
                "lineup": [],
            },
            "away": {
                "team": 2,
                "name": "Away",
                "short": "AWAY",
                "points": 12.3,
                "projected": None,
                "mine": True,
                "lineup": [],
            },
            "odds": None,
            "no_odds": None,
            "behind": None,
            "swings": {},
        }
        assert matchup["games"] == []
        assert (others["home"]["name"], others["away"]) == ("Team 3", None)
        assert not (state / "model-runs.work.sqlite3").exists()
        assert matchup["polls"][MATCHUPS] == {"read": 14, "failed": 18}
        assert matchup["late"] is True
        assert season["name"] == "Away"
        other = json.loads(request(port, "/api/season?team=1")[1])
        assert other["name"] == "Home" and other["model"]["title"] == 0.4
        assert other["espn"] is None
        assert request(port, "/api/season?team=999")[0] == 404
        assert season["model"] == {
            "at": 10,
            "version": "model-12",
            "runs": 100,
            "title": 0.25,
            "playoffs": 0.8,
            "bye": 0.1,
        }
        assert season["model"]["at"] < season["polls"][LEAGUE]["read"]
        assert season["espn"] == {"at": 9, "title": 0.2, "playoffs": 0.5, "bye": 0}
        assert season["polls"][SIMULATION]["read"] == 16
        for path, view in views.items():
            assert request(port, path) == view
        assert before == {path: path.read_bytes() for path in state.glob("*.sqlite3")}

        def after(play: int) -> Any:
            """The page's data once a state is worked on."""
            submit_week(play)
            assert runner.work([ODDS])
            return json.loads(request(port, "/api/matchup")[1])

        with closing(open_model_runs()) as runs:
            runs.record_players(
                season=2026, league_id=12, period=16, expected={7: 11.25}
            )
        found = after(1)
        assert found["forecast"] == {
            "held": {},
            "at": 101.0,
            "runs": 10,
            "version": "week-model",
        }
        (owners, others) = found["matchups"]
        assert owners["odds"] == {"win_chance": 0.7, "margins": [1, 2, 3, 4, 5]}
        assert (owners["home"]["points"], owners["away"]["points"]) == (8.5, 20.0)
        assert others["odds"] is None
        assert (owners["swings"], others["swings"]) == ({"101": 0.2}, {})
        (back,) = owners["home"]["lineup"]
        assert (back["name"], back["slot"]) == ("A Back", "RB")
        assert back["before"] == 11.25
        live = {"id": 101, "home": "PHI", "away": "HOU", "said": "A run", "play": 1}
        assert found["games"] == [
            live | {"effects": {"1": 0.013}, "live": True},
            {"id": 102, "home": "NYJ", "away": "NE", "over": True, "live": False},
        ]

        def arrive(at: float, *plays: tuple[int, int, str]) -> Any:
            """The owner's matchup once these plays are read."""
            with closing(open_history()) as history:
                history.record_attempt(
                    source=PLAYS,
                    started_at=at,
                    finished_at=at,
                    outcome="read",
                    season=2026,
                    facts=tuple(
                        Fact(
                            "plays",
                            (2026, game_id, play_id),
                            (json.dumps({"type": {"id": kind}}), None),
                        )
                        for game_id, play_id, kind in plays
                    ),
                )
            return json.loads(request(port, "/api/matchup")[1])["matchups"][0]

        now = time.time()
        assert owners["behind"] is None
        # One counted already, one in a game nobody here starts, and a timeout.
        found = arrive(50, (101, 1, "5"))
        assert found["behind"] is None
        assert arrive(now - 60, (102, 1, "5"), (101, 2, "21"))["behind"] is None
        assert arrive(now, (101, 3, "5"))["behind"] is None
        # A correction to one is no play of its own.
        found = arrive(now - 20, (101, 4, "5"), (101, 1, "24"))
        assert found["behind"] == {"plays": 2, "since": now - 20}

        found = after(2)
        assert found["no_forecast"] == "a game has no projections"
        assert "forecast" not in found
        assert found["matchups"][0]["odds"] is None
        assert found["matchups"][0]["away"]["points"] == 12.3
        # What was last known of the games stays, with when that was.
        assert [one["id"] for one in found["games"]] == [101, 102]
        assert found["games_at"] == 101
        assert found["matchups"][0]["home"]["lineup"]

        # A held game's points stopped where it did, and ESPN's went on.
        found = after(3)
        owners = found["matchups"][0]
        assert owners["odds"] == {"win_chance": 0.7, "margins": [1, 2, 3, 4, 5]}
        assert owners["away"]["points"] == 12.3
        assert (owners["home"]["projected"], owners["away"]["projected"]) == (
            101.5,
            98.25,
        )

        # Only the matchup of a team with somebody in the game says why.
        owners, others = after(4)["matchups"]
        assert (owners["odds"], owners["no_odds"]) == (None, "no kicker")
        assert (owners["away"]["points"], others["no_odds"]) == (12.3, None)

        now = time.time()
        with closing(open_history()) as history:
            history.record_attempt(
                source=MATCHUPS,
                started_at=now,
                finished_at=now,
                outcome="read",
                scope={**scope, "matchup_period": 16},
                season=2026,
                facts=league_facts(2026, 12, "matchup", {1: dict(game, winner="AWAY")}),
            )
        matchup = json.loads(request(port, "/api/matchup")[1])
        assert matchup["matchups"][0]["decision"] == "AWAY"
        assert matchup["matchups"][0]["odds"] is None
        assert matchup["matchups"][0]["away"]["points"] == 12.3
        assert matchup["matchups"][0]["away"]["projected"] is None
        assert matchup["late"] is False

        (state / "history.sqlite3").write_bytes(b"invalid database")
        assert request(port, "/api/matchup")[0] == 503
        partial = json.loads(request(port, "/api/season")[1])
        assert partial["history_error"]
        assert partial["model"] == season["model"]


def test_the_week_so_far_leaves_out_what_no_longer_stands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    checkout = tmp_path / "checkout"
    monkeypatch.setenv(STATE_DIR_VARIABLE, str(checkout / ".run/state"))

    def plays(at: float, **found: Any) -> None:
        with closing(open_history()) as history:
            history.record_attempt(
                source=PLAYS,
                started_at=at,
                finished_at=at,
                outcome="read",
                season=2026,
                facts=tuple(
                    Fact(
                        "plays",
                        (2026, 101, int(play_id[1:])),
                        (None if play is None else json.dumps(play), None),
                    )
                    for play_id, play in found.items()
                ),
            )

    with preview(checkout) as port:
        install_profile(Installation(season=2026, league_id=12, team_id=2))
        settings = {
            "name": "League",
            "scheduleSettings": {
                "matchupPeriodCount": 14,
                "matchupPeriods": {"16": [16]},
                "divisions": [],
            },
        }
        with closing(open_history()) as history:
            history.record_attempt(
                source=LEAGUE,
                started_at=1,
                finished_at=2,
                outcome="read",
                scope={"league_id": 12},
                season=2026,
                facts=(
                    *league_facts(2026, 12, "settings", {0: settings}),
                    *league_facts(
                        2026, 12, "status", {0: {"currentMatchupPeriod": 16}}
                    ),
                ),
            )
            game: dict[str, Any] = {
                "id": 1,
                "matchupPeriodId": 16,
                "winner": "UNDECIDED",
                "playoffTierType": "NONE",
                "home": {"teamId": 1, "totalPoints": 0},
                "away": {"teamId": 2, "totalPoints": 0},
            }
            history.record_attempt(
                source=MATCHUPS,
                started_at=2,
                finished_at=2.5,
                outcome="read",
                scope={"league_id": 12, "matchup_period": 16},
                season=2026,
                facts=league_facts(2026, 12, "matchup", {1: game}),
            )
            kickoff = {"scoringPeriodId": 16, "date": 2500}
            history.record_attempt(
                source=LEAGUE,
                started_at=2.5,
                finished_at=2.6,
                outcome="read",
                scope={"league_id": 12},
                season=2026,
                facts=(
                    Fact("nfl_schedule", (2026, "game", 101), (json.dumps(kickoff),)),
                ),
            )
        plays(3, p1={"text": "a run"}, p2={"text": "a pass"})
        week = {"season": 2026, "league_id": 12, "period": 16}
        with closing(open_model_runs()) as runs:
            for at, chance in enumerate((0.5, 0.5001, 0.5002, 0.7, 0.7)):
                moment = datetime.fromtimestamp(at, UTC)
                runs.record_week(
                    **week,
                    state_at=moment,
                    computed_at=moment,
                    model="a",
                    runs=1,
                    matchups=[
                        {"home": 1, "win_chance": chance, "projected": [100 + at, 90]}
                    ],
                )
            did: list[Any] = [(101, play, {"found": {}}) for play in (1, 2)]
            runs.record_plays(**week, at=datetime.fromtimestamp(3, UTC), plays=did)

        found = json.loads(request(port, "/api/matchup/week")[1])
        assert found["period"] == 16
        assert (found["kickoff"], found["projected"]) == (2.5, {"1": [102, 90]})
        # A moment on a level stretch is not needed to draw it.
        assert found["chances"] == [
            [0, {"1": 0.5}],
            [2, {"1": 0.5002}],
            [3, {"1": 0.7}],
            [4, {"1": 0.7}],
        ]
        assert [one["play"] for one in found["plays"]] == [1, 2]

        # ESPN took the second one back.
        plays(5, p2=None)
        found = json.loads(request(port, "/api/matchup/week")[1])
        assert [one["play"] for one in found["plays"]] == [1]

        # A failed read is not a week with nothing in it.
        (checkout / ".run/state/model-runs.sqlite3").write_bytes(b"invalid database")
        assert request(port, "/api/matchup/week")[0] == 503
        assert "/api/matchup/week could not be read" in capfd.readouterr().err


def test_stream_follows_saved_state_without_a_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout = tmp_path / "checkout"
    state = checkout / ".run/state"
    monkeypatch.setenv(STATE_DIR_VARIABLE, str(state))
    with (
        preview(checkout) as port,
        closing(HTTPConnection("127.0.0.1", port, timeout=5)) as connection,
    ):
        connection.request("GET", "/api/matchup/stream")
        response = connection.getresponse()
        assert response.readline() == b"data: {}\n"
        assert response.readline() == b"\n"
        install_profile(Installation(season=2026, league_id=12, team_id=2))
        with closing(open_history()) as history:
            history.record_attempt(
                source=MATCHUPS,
                started_at=1,
                finished_at=2,
                outcome="failed",
                failure="transport",
            )
        # No notification accompanies a recorder failure.
        data = json.loads(response.readline().removeprefix(b"data: "))
        assert data["polls"][MATCHUPS]["failed"] == 2
        assert not (state / "model-runs.work.sqlite3").exists()
        response.close()


def test_week_rollover_and_frozen_playoff_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout = tmp_path / "checkout"
    state = checkout / ".run/state"
    monkeypatch.setenv(STATE_DIR_VARIABLE, str(state))
    path = "/api/matchup/history"
    with (
        preview(checkout) as port,
        closing(open_history()) as history,
        closing(HTTPConnection("127.0.0.1", port, timeout=5)) as client,
    ):
        install_profile(Installation(season=2026, league_id=12, team_id=2))

        def save(source: str, at: int, facts: tuple[Fact, ...], **scope: int) -> None:
            history.record_attempt(
                source=source,
                started_at=at,
                finished_at=at,
                outcome="read",
                scope={"league_id": 12, **scope},
                season=2026,
                facts=facts,
            )

        def roster(first: int) -> tuple[Fact, ...]:
            return league_facts(
                2026,
                12,
                "roster",
                {
                    1: [
                        {"playerId": 2, "lineupSlotId": 2},
                        {"playerId": first, "lineupSlotId": 0},
                        {"playerId": 4, "lineupSlotId": 20},
                    ]
                },
            )

        settings = {
            "name": "League",
            "scheduleSettings": {
                "matchupPeriodCount": 14,
                "matchupPeriods": {"15": [15, 16], "16": [17], "17": [18]},
                "divisions": [],
            },
            "scoringSettings": {
                "scoringItems": [
                    {
                        "statId": 1,
                        "points": 2,
                        "pointsOverrides": {"1": 3},
                        "isReverseItem": False,
                    }
                ]
            },
        }
        save(
            LEAGUE,
            1,
            (
                *league_facts(2026, 12, "settings", {0: settings}),
                *roster(3),
                *(
                    Fact(
                        "players",
                        (2026, p),
                        (f"Player {p}", 11, 1, "[]", None, None, True),
                    )
                    for p in (2, 3, 4, 5)
                ),
                Fact(
                    "nfl_schedule",
                    (2026, "game", 101),
                    (
                        json.dumps(
                            {
                                "scoringPeriodId": 16,
                                "date": 5000,
                                "homeProTeamId": 11,
                                "awayProTeamId": 12,
                                "statsOfficial": True,
                            }
                        ),
                    ),
                ),
                Fact("projections", (2026, 3, "week", 16), ('{"1":4}',)),
            ),
            scoring_period=16,
        )

        def scores(at: int, period: int, points: int) -> None:
            def side(team: int, n: int) -> dict[str, Any]:
                return {
                    "teamId": team,
                    "totalPoints": n + 10,
                    **(
                        {"pointsByScoringPeriod": {"15": 10, "16": n}}
                        if period == 15
                        else {}
                    ),
                }

            game = {
                "id": 8,
                "matchupPeriodId": 15,
                "winner": "AWAY" if period > 15 else "UNDECIDED",
                "playoffTierType": "WINNERS_BRACKET",
                "home": side(1, points),
                "away": side(2, 30),
            }
            bye = dict(game, id=9, home=side(3, 0), away=None, winner="UNDECIDED")
            later = dict(
                game,
                id=10,
                matchupPeriodId=16,
                winner="UNDECIDED",
                home={"teamId": 1, "totalPoints": 0},
                away={"teamId": 3, "totalPoints": 0},
            )
            save(
                MATCHUPS,
                at,
                league_facts(
                    2026,
                    12,
                    "matchup",
                    {
                        8: game,
                        9: bye,
                        10: later,
                        11: dict(later, id=11, matchupPeriodId=17),
                    },
                ),
                matchup_period=period,
            )

        scores(2, 15, 0)
        key = {"season": 2026, "league_id": 12, "period": 15}
        with closing(open_model_runs()) as runs:
            runs.record_players(**key, expected={3: 11})
            for at, chance in ((3, 0.55), (6, 0.25)):
                instant = datetime.fromtimestamp(at, UTC)
                runs.record_week(
                    **key,
                    state_at=instant,
                    computed_at=instant,
                    model="a",
                    runs=10,
                    matchups=[{"home": 1, "win_chance": chance, "projected": [20, 25]}],
                )
            runs.record_plays(
                **key,
                at=instant,
                plays=[
                    (
                        101,
                        7,
                        {"found": {"1": [-0.3, True], "4": [0.5, True]}, "said": "Run"},
                    )
                ],
            )
        client.request("GET", "/api/matchup/stream")
        response = client.getresponse()

        def next_week() -> int:
            while True:
                line = response.readline()
                assert line
                if line.startswith(b"data: "):
                    return int(json.loads(line[6:])["week"])

        assert next_week() == 16
        save(
            PLAYS,
            6,
            (
                Fact("plays", (2026, 101, 7), ('{"text":"Run"}', None)),
                Fact("projections", (2026, 3, "week", 16), ('{"1":15}',)),
                Fact("results", (2026, 3, 16), ('{"1":2}',)),
            ),
        )
        save(LEAGUE, 7, roster(5), scoring_period=16)
        save(LEAGUE, 8, roster(4), scoring_period=17)
        scores(9, 16, 6)
        save(
            PLAYS,
            10,
            (
                Fact("plays", (2026, 101, 7), ('{"text":"Pass"}', None)),
                Fact("results", (2026, 3, 16), ('{"1":3}',)),
            ),
        )
        scores(11, 16, 9)
        while next_week() == 16:
            pass
        assert json.loads(request(port, path)[1])["current"] == 17
        old = json.loads(request(port, path + "?week=16&matchup=8")[1])
        (game,) = old["matchups"]
        assert game["decision"] == "AWAY"
        assert [r["home"] for r in game["final_scores"]] == [16, 19]
        assert (
            game["home"]["points"],
            game["home"]["carry"],
            game["home"]["total"],
        ) == (9, 10, 19)
        qb, rb = game["home"]["lineup"]
        assert (
            qb["id"],
            qb["points"],
            qb["points_at"],
            qb["before"],
            qb["projected"],
        ) == (3, 9, 10, 11, 12)
        assert rb["id"] == 2 and rb["points"] is None
        assert old["opening"]["1"]["win_chance"] == 0.55
        assert old["chances"] == [[3, {"1": 0.55}], [6, {"1": 0.25}]]
        (play,) = old["plays"]
        assert play["said"] == "Pass" and set(play["found"]) == {"1"}
        assert (play["play"], play["observed_at"], play["corrected_at"]) == (7, 6, 10)
        early = json.loads(request(port, path + "?week=15")[1])
        assert not early["chances"] and not early["plays"]
        assert early["matchups"][0]["home"]["lineup"] == []
        assert early["matchups"][0]["decision"] is None
        assert early["matchups"][1]["away"] is None
        assert early["matchups"][1]["home"]["total"] == 10
        future = json.loads(request(port, path + "?week=18")[1])
        assert future["matchups"][0]["home"]["points"] is None
        assert not future["opening"]
        assert request(port, path + "?week=16&matchup=10")[0] == 404
        assert request(port, path + "?week=19")[0] == 404
        assert request(port, path + "?week=16&league_id=13")[0] == 400
        assert not (state / "model-runs.work.sqlite3").exists()
