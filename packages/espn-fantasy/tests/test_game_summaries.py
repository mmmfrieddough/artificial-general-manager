"""A game counted unlike ESPN's model counts it: a drive, a touchdown or a
quarterback's dropback too many or too few."""

from copy import deepcopy
from datetime import datetime
from typing import Any

import httpx
import pytest
from conftest import FakeClock, build_client
from espn_fantasy.game_summaries import (
    ClubGame,
    FieldGoalTry,
    PasserGame,
    ScoreboardGame,
    Touches,
    parse_game_summary,
    parse_scoreboard,
    read_game_summary,
)

HOME, AWAY = 1, 2
PASSER, BACK, RECEIVER, OTHER_PASSER = 11, 12, 13, 21
HOME_KICKER, AWAY_KICKER = 14, 22


def athlete(player: int, first: str, last: str, stats: list[str]) -> dict[str, Any]:
    return {
        "athlete": {"id": str(player), "firstName": first, "lastName": last},
        "stats": stats,
    }


def play(
    text: str, kind: str, clock: str, *, after: str | None = None, team: int = HOME
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": f"{clock}-{kind}",
        "text": text,
        "type": {"text": kind},
        "period": {"number": 1},
        "clock": {"displayValue": clock},
        "start": {"team": {"id": str(team)}},
    }
    if after is not None:
        out["pointAfterAttempt"] = {"text": after}
    return out


SUMMARY: dict[str, Any] = {
    "header": {
        "id": "401",
        "competitions": [
            {
                "competitors": [
                    {"team": {"id": str(HOME)}, "homeAway": "home"},
                    {"team": {"id": str(AWAY)}, "homeAway": "away"},
                ],
                "status": {"type": {"completed": True}},
            }
        ],
    },
    "boxscore": {
        "players": [
            {
                "team": {"id": str(HOME)},
                "statistics": [
                    {
                        "name": "passing",
                        "labels": [
                            "C/ATT",
                            "YDS",
                            "AVG",
                            "TD",
                            "INT",
                            "SACKS",
                            "QBR",
                            "RTG",
                        ],
                        "athletes": [
                            athlete(
                                PASSER,
                                "Joe",
                                "Alpha",
                                ["20/30", "250", "8.3", "2", "1", "2-10", "60", "95"],
                            ),
                            athlete(
                                RECEIVER,
                                "Mark",
                                "Wide",
                                ["1/1", "20", "20.0", "0", "0", "0-0", "0", "118"],
                            ),
                        ],
                    },
                    {
                        "name": "rushing",
                        "labels": ["CAR", "YDS", "AVG", "TD", "LONG"],
                        "athletes": [
                            athlete(BACK, "Ray", "Back", ["20", "80", "4.0", "1", "15"])
                        ],
                    },
                    {
                        "name": "receiving",
                        "labels": ["REC", "YDS", "AVG", "TD", "LONG", "TGTS"],
                        "athletes": [
                            athlete(
                                RECEIVER,
                                "Mark",
                                "Wide",
                                ["6", "70", "11.7", "1", "20", "8"],
                            )
                        ],
                    },
                    {
                        "name": "fumbles",
                        "labels": ["FUM", "LOST", "REC"],
                        "athletes": [athlete(BACK, "Ray", "Back", ["1", "1", "0"])],
                    },
                    {
                        "name": "kicking",
                        "labels": ["FG", "PCT", "LONG", "XP", "PTS"],
                        "athletes": [
                            athlete(
                                HOME_KICKER,
                                "Hal",
                                "Boot",
                                ["1/1", "100.0", "22", "3/3", "6"],
                            )
                        ],
                    },
                ],
            },
            {
                "team": {"id": str(AWAY)},
                "statistics": [
                    {
                        "name": "passing",
                        "labels": [
                            "C/ATT",
                            "YDS",
                            "AVG",
                            "TD",
                            "INT",
                            "SACKS",
                            "QBR",
                            "RTG",
                        ],
                        "athletes": [
                            athlete(
                                OTHER_PASSER,
                                "Ed",
                                "Other",
                                ["15/25", "180", "7.2", "0", "1", "1-6", "40", "70"],
                            )
                        ],
                    },
                    {
                        "name": "kicking",
                        "labels": ["FG", "PCT", "LONG", "XP", "PTS"],
                        "athletes": [
                            athlete(
                                AWAY_KICKER,
                                "Al",
                                "Kicker",
                                ["0/1", "0.0", "0", "0/0", "0"],
                            )
                        ],
                    },
                ],
            },
        ],
        "teams": [
            {
                "team": {"id": str(HOME)},
                "statistics": [{"name": "totalOffensivePlays", "displayValue": "64"}],
            },
            {
                "team": {"id": str(AWAY)},
                "statistics": [{"name": "totalOffensivePlays", "displayValue": "55"}],
            },
        ],
    },
    "scoringPlays": [
        {"id": "s1", "team": {"id": str(HOME)}, "homeScore": 7, "awayScore": 0},
        {"id": "s2", "team": {"id": str(AWAY)}, "homeScore": 7, "awayScore": 3},
        {"id": "s3", "team": {"id": str(HOME)}, "homeScore": 14, "awayScore": 3},
        {"id": "s4", "team": {"id": str(HOME)}, "homeScore": 22, "awayScore": 3},
        # A pick six for the home defence.
        {"id": "s5", "team": {"id": str(HOME)}, "homeScore": 29, "awayScore": 3},
    ],
    "drives": {
        "previous": [
            {
                "team": {"id": str(HOME)},
                "offensivePlays": 9,
                "plays": [
                    play(
                        "(Shotgun) J.Alpha pass short left to M.Wide for 8 yards.",
                        "Pass Reception",
                        "14:00",
                    ),
                    play(
                        "(Shotgun) J.Alpha scrambles right end for 6 yards.",
                        "Rush",
                        "13:30",
                    ),
                    play(
                        "(Shotgun) J.Alpha scrambles right tackle for 6 yards.",
                        "Rush",
                        "13:30",
                    ),
                    play(
                        "J.Alpha pass incomplete short right.",
                        "Pass Incompletion",
                        "13:00",
                    ),
                    play(
                        "J.Alpha spiked the ball to stop the clock.",
                        "Pass Incompletion",
                        "12:40",
                    ),
                    play(
                        "Direct snap to R.Back.  J.Alpha pass short middle to M.Wide for 5 yards.",
                        "Pass Reception",
                        "12:00",
                    ),
                    play(
                        "M.Wide pass deep left to J.Alpha for 20 yards.",
                        "Pass Reception",
                        "11:20",
                    ),
                    play("J.Alpha sacked at HOM 30 for -7 yards.", "Sack", "10:50"),
                    play(
                        "B.Big reported in as eligible.  H.Boot 22 yard field goal is GOOD,"
                        " Center-C.Snap, Holder-H.Hold.",
                        "Field Goal Good",
                        "10:45",
                    ),
                    play(
                        "Z.Nobody 48 yard field goal is BLOCKED (A.Rush), RECOVERED by"
                        " AWY-A.Rush at AWY 40. A.Rush for 60 yards, TOUCHDOWN.",
                        "Blocked Field Goal Touchdown",
                        "10:40",
                    ),
                    {
                        "id": "untyped",
                        "text": "A.Rush Defensive PAT Conversion",
                        "period": {"number": 1},
                        "clock": {"displayValue": "10:39"},
                    },
                    play(
                        "J.Alpha pass short left to M.Wide for 9 yards. PENALTY on HOM, Holding, 10 yards - No Play.",
                        "Penalty",
                        "10:20",
                    ),
                    play(
                        "J.Alpha pass short left to M.Wide for 4 yards, TOUCHDOWN. TWO-POINT CONVERSION ATTEMPT."
                        " J.Alpha pass to M.Wide is complete. ATTEMPT SUCCEEDS.",
                        "Passing Touchdown",
                        "9:40",
                    ),
                ],
            },
            {
                "team": {"id": str(AWAY)},
                "offensivePlays": 0,
                "plays": [play("Kickoff.", "Kickoff", "9:30")],
            },
            {
                "team": {"id": str(AWAY)},
                "offensivePlays": 0,
                "plays": [
                    play(
                        "A.Kicker 61 yard fair catch free kick field goal is No Good.",
                        "Field Goal Missed",
                        "0:02",
                        team=AWAY,
                    )
                ],
            },
        ]
    },
}


def test_only_a_final_summary_dates_the_game_by_its_last_play() -> None:
    payload = deepcopy(SUMMARY)
    last = payload["drives"]["previous"][-1]["plays"][-1]
    stamp = "2026-12-21T00:26:13Z"
    last["wallclock"] = stamp
    assert parse_game_summary(payload, ()).ended_at is None
    last["type"] = {"id": "66", "text": "End of Game"}
    assert (
        parse_game_summary(payload, ()).ended_at
        == datetime.fromisoformat(stamp).timestamp()
    )
    assert parse_game_summary(SUMMARY, ()).ended_at is None

    payload["header"]["competitions"][0]["status"]["type"] = {
        "state": "in",
        "completed": False,
    }
    live = parse_game_summary(payload, ())
    assert live.in_play and live.ended_at is None and not live.clubs


def test_counts_a_passer_as_espn_does() -> None:
    summary = parse_game_summary(SUMMARY, quarterbacks={PASSER, OTHER_PASSER})
    # Box score 30 attempts, 20 completions, 2 sacks. The text adds a scramble
    # (its revision listed again is the same play), a spike that is an attempt
    # but no dropback, an attempt with no receiver named, a direct snap to the
    # back that is not his, and the receiver's trick pass on his snap that is.
    # The nullified pass and the two-point try count for nothing.
    assert summary.passers[PASSER] == PasserGame(
        attempts=30, completions=20, dropbacks=32, scrambles=1, targets=28
    )
    assert RECEIVER not in summary.passers


def test_counts_a_club_as_espn_does() -> None:
    summary = parse_game_summary(SUMMARY, quarterbacks={PASSER, OTHER_PASSER})
    assert summary.final
    assert summary.clubs[HOME] == ClubGame(
        opponent=AWAY,
        drives=1,
        passing_tds=2,
        rushing_tds=1,
        other_tds=1,
        two_point_tries=1,
        attempts=31,
        completions=21,
        carries=20,
        passing_yards=270.0,
        rushing_yards=80.0,
        interceptions=1,
        scrimmage_plays=64,
        # The blocked try counts though no box-score kicker fits its name.
        field_goal_attempts=2,
        field_goals=(FieldGoalTry(HOME_KICKER, 22, made=True),),
    )
    # A drive with no offensive play counts only if it holds a field-goal try.
    assert summary.clubs[AWAY].drives == 1
    assert summary.clubs[AWAY].field_goals == (
        FieldGoalTry(AWAY_KICKER, 61, made=False),
    )
    assert summary.touches[BACK] == Touches(carries=20, receptions=0, fumbles=1)


def test_a_scoreboard_marks_the_games_played_at_a_neutral_site() -> None:
    payload = {
        "events": [
            {
                "id": "401",
                "status": {"type": {"completed": True}},
                "competitions": [
                    {
                        "neutralSite": True,
                        "venue": {"id": "5534", "indoor": False},
                    }
                ],
            },
            {
                "id": "402",
                "status": {"type": {"completed": False}},
                "competitions": [{}],
            },
        ]
    }
    assert parse_scoreboard(payload) == (
        ScoreboardGame(
            game_id=401, final=True, neutral_site=True, venue_id=5534, indoor=False
        ),
        ScoreboardGame(
            game_id=402, final=False, neutral_site=False, venue_id=None, indoor=None
        ),
    )


@pytest.mark.anyio
async def test_a_summary_is_read_without_a_login() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=SUMMARY)

    http = build_client(handler, clock=FakeClock(), credentials=None)
    try:
        summary = await read_game_summary(
            http, 401, {PASSER, OTHER_PASSER}, max_age=0.0
        )
    finally:
        await http.aclose()
    (request,) = seen
    assert request.url.params["event"] == "401"
    assert "cookie" not in request.headers
    assert summary.game_id == 401
