"""The installation these tools read against, and the ESPN bodies behind it.

Kickoffs are placed either side of the moment a test runs, because the tools
read the clock themselves: what locks a player is the real comparison the
deployed adapter makes rather than an instant a caller supplied.
"""

import json
import re
from collections.abc import Callable, Mapping
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from espn_fantasy.league_state import parse_matchup_scores, parse_roster_entries
from espn_fantasy.nfl_games import parse_nfl_schedule_records
from espn_fantasy.transport import EspnHttpClient, TransportPolicy
from fantasy_state import (
    CREDENTIALS_PATH_VARIABLE,
    HISTORY_PATH_VARIABLE,
    LEAGUE,
    MATCHUPS,
    MODEL_RUNS_PATH_VARIABLE,
    NFL_CLUB,
    NFL_GAME,
    PROFILE_PATH_VARIABLE,
    TEMPLATE,
    WEEK,
    Fact,
    open_history,
    read_credentials,
)

SEASON = 2026
LEAGUE_ID = 5551234
TEAM_ID = 1
OTHER_TEAM_ID = 2
PERIOD = 4
SWID = "{SWID}"

QB_SLOT, RB_SLOT, WR_SLOT, FLEX, BENCH, IR = 0, 2, 4, 23, 20, 21
SUPERFLEX = 7

PLAYED = datetime.now(UTC) - timedelta(hours=1)
"""A kickoff already past, so the players in it are locked."""

AHEAD = datetime.now(UTC) + timedelta(days=2)

DRAFT_STARTED = datetime.now(UTC) - timedelta(minutes=30)
"""After the kickoff already past and before the next, so the season
projection still carries the figures the draft ran on."""

TRADES_CLOSE = datetime.now(UTC) + timedelta(days=30)
"""Ahead of the moment a test runs, for the same reason the kickoffs are placed
around it."""

EARLY_TEAM, LATE_TEAM = 12, 8


def _epoch_millis(moment: datetime) -> int:
    return int(moment.timestamp() * 1000)


def pro_game(
    game_id: int, team_id: int, kickoff: datetime, *, period: int = PERIOD
) -> dict[str, Any]:
    return {
        "id": game_id,
        "scoringPeriodId": period,
        "homeProTeamId": team_id,
        "awayProTeamId": 99,
        "date": _epoch_millis(kickoff),
        "startTimeTBD": False,
        "validForLocking": True,
    }


def nfl_body() -> dict[str, Any]:
    return {
        "settings": {
            "proTeams": [
                {
                    "id": EARLY_TEAM,
                    "abbrev": "KC",
                    "byeWeek": 6,
                    "proGamesByScoringPeriod": {
                        str(PERIOD): [pro_game(1, EARLY_TEAM, PLAYED)]
                    },
                },
                {
                    "id": LATE_TEAM,
                    "abbrev": "DET",
                    "byeWeek": 8,
                    "proGamesByScoringPeriod": {
                        str(PERIOD): [pro_game(2, LATE_TEAM, AHEAD)]
                    },
                },
                {"id": 99, "abbrev": "OPP", "byeWeek": 0},
            ]
        }
    }


ACQUISITION: dict[str, Any] = {
    "acquisitionType": "WAIVERS_TRADITIONAL",
    "waiverOrderReset": True,
    "waiverHours": 24,
    "waiverProcessDays": ["WEDNESDAY"],
    "waiverProcessHour": 9,
    "isUsingAcquisitionBudget": False,
    "acquisitionBudget": 100,
    "minimumBid": 0,
    "acquisitionLimit": -1,
    "matchupAcquisitionLimit": -1,
    "matchupLimitPerScoringPeriod": False,
    "transactionLockingEnabled": False,
    "finalPlaceTransactionEligible": 0,
}
"""Traditional waivers ordered on priority, which is one of the four ways a
league can be configured to acquire; `acquisition` overlays the rest."""


def league_body(
    *,
    lineup_slot_counts: dict[str, int] | None = None,
    size: int = 2,
    acquisition: dict[str, Any] | None = None,
    position_limits: dict[str, int] | None = None,
) -> dict[str, Any]:
    return {
        "id": LEAGUE_ID,
        "seasonId": SEASON,
        "scoringPeriodId": PERIOD,
        "status": {
            "currentMatchupPeriod": PERIOD,
            "firstScoringPeriod": 1,
            "finalScoringPeriod": 17,
            "isActive": True,
        },
        "settings": {
            "name": "Composed",
            "size": size,
            "scoringSettings": {
                "matchupTieRule": "NONE",
                "matchupTieRuleBy": 0,
                "playoffMatchupTieRule": "NONE",
                "playoffMatchupTieRuleBy": 0,
                "scoringType": "H2H_POINTS",
                "scoringItems": [
                    {
                        "statId": SCORED,
                        "points": 1.0,
                        "pointsOverrides": {},
                        "isReverseItem": False,
                    }
                ],
            },
            "scheduleSettings": {
                "playoffTeamCount": 2,
                "playoffSeedingRule": "TOTAL_POINTS_SCORED",
                "playoffReseed": False,
                "consolationLadderDisabled": False,
                "divisions": [{"id": 0, "name": "League Standings"}],
            },
            "draftSettings": {
                "type": "SNAKE",
                "orderType": "MANUAL",
                "timePerSelection": 90,
                "date": _epoch_millis(DRAFT_STARTED),
                "availableDate": _epoch_millis(DRAFT_STARTED - timedelta(hours=1)),
            },
            "rosterSettings": {
                "lineupSlotCounts": lineup_slot_counts
                or {"0": 1, "2": 1, "23": 1, "20": 2, "21": 1},
                "positionLimits": {"1": 4, "2": 8, "3": 8, "4": 3, "5": 3, "16": 3}
                | (position_limits or {}),
                "lineupLocktimeType": "INDIVIDUAL_GAME",
                "rosterLocktimeType": "INDIVIDUAL_GAME",
                "isUsingUndroppableList": True,
            },
            "acquisitionSettings": ACQUISITION | (acquisition or {}),
            "tradeSettings": {
                "deadlineDate": _epoch_millis(TRADES_CLOSE),
                "max": -1,
                "revisionHours": 24,
                "vetoVotesRequired": 1,
            },
        },
    }


SCORED = 24
"""The one stat the league scores, at a point apiece, so each line carries its
total as that stat's count."""


def stat(*, split: int, total: float, period: int = PERIOD) -> dict[str, Any]:
    external = f"{SEASON}{period}" if split else f"{SEASON}"
    return {
        "id": f"1{split}{external}",
        "statSourceId": 1,
        "statSplitTypeId": split,
        "seasonId": SEASON,
        "scoringPeriodId": period,
        "externalId": external,
        "appliedTotal": total,
        "stats": {str(SCORED): total},
    }


def pool_entry(
    player_id: int,
    *,
    team_id: int,
    position_id: int,
    eligible_slots: list[int],
    pro_team_id: int,
    season_points: float,
    draft_rank: int | None = None,
) -> dict[str, Any]:
    ranks = {} if draft_rank is None else {"STANDARD": {"rank": draft_rank}}
    return {
        "id": player_id,
        "status": "ONTEAM",
        "onTeamId": team_id,
        "lineupLocked": False,
        "rosterLocked": False,
        "tradeLocked": False,
        "player": {
            "id": player_id,
            "fullName": f"Player {player_id}",
            "defaultPositionId": position_id,
            "eligibleSlots": eligible_slots,
            "proTeamId": pro_team_id,
            "injured": False,
            "injuryStatus": None,
            "draftRanksByRankType": ranks,
            "stats": [
                stat(split=0, total=season_points),
                stat(split=1, total=season_points / 17),
            ],
        },
    }


POSITIONS: dict[str, tuple[int, list[int]]] = {
    "QB": (1, [QB_SLOT, BENCH]),
    "RB": (2, [RB_SLOT, FLEX, BENCH]),
    "WR": (3, [WR_SLOT, FLEX, BENCH]),
}


def player(
    player_id: int,
    position: str,
    *,
    team_id: int,
    pro_team_id: int,
    season_points: float,
    draft_rank: int | None = None,
) -> dict[str, Any]:
    position_id, eligible_slots = POSITIONS[position]
    return pool_entry(
        player_id,
        team_id=team_id,
        position_id=position_id,
        eligible_slots=eligible_slots,
        pro_team_id=pro_team_id,
        season_points=season_points,
        draft_rank=draft_rank,
    )


Held = list[tuple[int, dict[str, Any]]]

ROSTERS: dict[int, Held] = {
    TEAM_ID: [
        # A quarterback whose game has already started, so he cannot be moved.
        (
            QB_SLOT,
            player(
                101,
                "QB",
                team_id=TEAM_ID,
                pro_team_id=EARLY_TEAM,
                season_points=300.0,
                draft_rank=2,
            ),
        ),
        (
            RB_SLOT,
            player(
                102,
                "RB",
                team_id=TEAM_ID,
                pro_team_id=LATE_TEAM,
                season_points=200.0,
                draft_rank=1,
            ),
        ),
        (
            FLEX,
            player(
                103,
                "RB",
                team_id=TEAM_ID,
                pro_team_id=LATE_TEAM,
                season_points=150.0,
                draft_rank=4,
            ),
        ),
        (
            BENCH,
            player(
                104,
                "RB",
                team_id=TEAM_ID,
                pro_team_id=LATE_TEAM,
                season_points=100.0,
                draft_rank=6,
            ),
        ),
        (
            BENCH,
            player(
                105,
                "WR",
                team_id=TEAM_ID,
                pro_team_id=LATE_TEAM,
                season_points=90.0,
                draft_rank=8,
            ),
        ),
        (
            IR,
            player(
                106,
                "RB",
                team_id=TEAM_ID,
                pro_team_id=LATE_TEAM,
                season_points=80.0,
                draft_rank=10,
            ),
        ),
    ],
    OTHER_TEAM_ID: [
        (
            QB_SLOT,
            player(
                201,
                "QB",
                team_id=OTHER_TEAM_ID,
                pro_team_id=LATE_TEAM,
                season_points=290.0,
                draft_rank=3,
            ),
        ),
        (
            RB_SLOT,
            player(
                202,
                "RB",
                team_id=OTHER_TEAM_ID,
                pro_team_id=LATE_TEAM,
                season_points=195.0,
                draft_rank=5,
            ),
        ),
        (
            FLEX,
            player(
                203,
                "WR",
                team_id=OTHER_TEAM_ID,
                pro_team_id=LATE_TEAM,
                season_points=185.0,
                draft_rank=7,
            ),
        ),
        (
            BENCH,
            player(
                204,
                "WR",
                team_id=OTHER_TEAM_ID,
                pro_team_id=LATE_TEAM,
                season_points=20.0,
                draft_rank=9,
            ),
        ),
        (
            BENCH,
            player(
                205,
                "WR",
                team_id=OTHER_TEAM_ID,
                pro_team_id=LATE_TEAM,
                season_points=10.0,
            ),
        ),
    ],
}

DRAFTED: list[dict[str, Any]] = [
    entry for roster in ROSTERS.values() for _, entry in roster
]

FREE_AGENTS: list[dict[str, Any]] = [
    player(
        300 + offset, position, team_id=0, pro_team_id=LATE_TEAM, season_points=points
    )
    for offset, (position, points) in enumerate(
        [
            ("QB", 60.0),
            ("QB", 40.0),
            ("RB", 55.0),
            ("RB", 35.0),
            ("WR", 50.0),
            ("WR", 30.0),
        ]
    )
]
"""Players nobody holds, so every position has someone left to price
replacement against once the draft has taken its ten."""

EVERY_ENTRY: list[dict[str, Any]] = DRAFTED + FREE_AGENTS


def _roster_of(team_id: int) -> dict[str, Any]:
    return {
        "entries": [
            {
                "playerId": entry["id"],
                "lineupSlotId": slot,
                "status": "NORMAL",
                "injuryStatus": "NORMAL",
                "playerPoolEntry": entry,
            }
            for slot, entry in ROSTERS[team_id]
        ]
    }


def roster_body(team_id: int | None = None) -> dict[str, Any]:
    """ESPN answers the league url with every team and a team url with one."""
    if team_id is not None:
        return {"id": team_id, "roster": _roster_of(team_id)}
    return {"teams": [{"id": team, "roster": _roster_of(team)} for team in ROSTERS]}


WAIVER_RANKS: dict[int, int] = {TEAM_ID: 2, OTHER_TEAM_ID: 1}
BUDGET_SPENT: dict[int, int] = {TEAM_ID: 0, OTHER_TEAM_ID: 0}

FILED = datetime.now(UTC) - timedelta(hours=6)
"""When a claim in these bodies was entered, which orders the bids."""


def teams_body() -> dict[str, Any]:
    return {
        "teams": [
            {
                "id": team_id,
                "abbrev": f"T{team_id}",
                "name": f"Team {team_id}",
                "owners": [SWID],
                "playoffSeed": team_id,
                "divisionId": 0,
                "waiverRank": WAIVER_RANKS[team_id],
                "isTransactionLocked": False,
                "transactionCounter": {"acquisitionBudgetSpent": BUDGET_SPENT[team_id]},
                "record": {
                    "division": {"wins": 0, "losses": 0, "ties": 0},
                    "overall": {
                        "wins": 1,
                        "losses": 1,
                        "ties": 0,
                        "pointsFor": 100.0,
                        "pointsAgainst": 90.0,
                        "gamesBack": 0.0,
                        "streakType": "WIN",
                        "streakLength": 1,
                    },
                },
            }
            for team_id in ROSTERS
        ],
        "members": [{"id": SWID, "firstName": "Sam", "lastName": "Owner"}],
    }


def claim(
    transaction_id: str,
    *,
    team_id: int,
    bid: int,
    add: int,
    status: str,
    filed: datetime = FILED,
    resolves: str | None = None,
) -> dict[str, Any]:
    """One waiver claim, as ESPN carries it in either transaction view.

    `resolves` makes it the record a run or a cancellation writes instead: a
    fresh claim record naming the one it answers, since resolving a claim never
    touches the claim itself.
    """
    return {
        "id": transaction_id,
        **({} if resolves is None else {"relatedTransactionId": resolves}),
        "teamId": team_id,
        "memberId": SWID,
        "type": "WAIVER",
        "status": status,
        "executionType": "EXECUTE",
        "scoringPeriodId": PERIOD,
        "bidAmount": bid,
        "isLeagueManager": False,
        "proposedDate": _epoch_millis(filed),
        "items": [
            {
                "playerId": add,
                "type": "ADD",
                "fromTeamId": 0,
                "toTeamId": team_id,
                "fromLineupSlotId": -1,
                "toLineupSlotId": BENCH,
            }
        ],
    }


def on_waivers(entry: dict[str, Any], *, clears_at: datetime) -> dict[str, Any]:
    """A pool entry nobody holds, waiting on the run that clears him."""
    return entry | {"status": "WAIVERS", "waiverProcessDate": _epoch_millis(clears_at)}


PENDING: list[dict[str, Any]] = []
HISTORY: list[dict[str, Any]] = []
"""What the two transaction views carry. Empty is the ordinary state of both:
a league that has claimed nothing, which is not a view that failed."""


def draft_body() -> dict[str, Any]:
    """A finished draft whose picks are the rosters above, in board order."""

    def rank(entry: dict[str, Any]) -> int:
        listed = entry["player"]["draftRanksByRankType"].get("STANDARD")
        return 99 if listed is None else int(listed["rank"])

    ordered = sorted(DRAFTED, key=rank)
    return {
        "draftDetail": {
            "drafted": True,
            "inProgress": False,
            "picks": [
                {
                    "overallPickNumber": number,
                    "roundId": (number - 1) // len(ROSTERS) + 1,
                    "roundPickNumber": (number - 1) % len(ROSTERS) + 1,
                    "teamId": entry["onTeamId"],
                    "playerId": entry["id"],
                    "lineupSlotId": BENCH,
                    "autoDraftTypeId": 0,
                }
                for number, entry in enumerate(ordered, start=1)
            ],
        }
    }


def projected_in(entry: dict[str, Any], *periods: int) -> dict[str, Any]:
    """A pool entry as a read of `periods` carries it: each one's projection,
    the same in every week, beside any result of a game played."""
    stats = [
        weekly
        for line in entry["player"]["stats"]
        for weekly in (
            [line]
            if line["statSplitTypeId"] == 0 or line["statSourceId"] == 0
            else [
                stat(split=1, total=line["appliedTotal"], period=period)
                for period in periods
            ]
        )
    ]
    return entry | {"player": entry["player"] | {"stats": stats}}


def matchup_side(team_id: int, projected: float) -> dict[str, Any]:
    return {
        "teamId": team_id,
        "totalPoints": 0.0,
        "totalPointsLive": 0.0,
        "totalProjectedPoints": projected,
        "totalProjectedPointsLive": projected,
        "winProbability": 0.48 if team_id == TEAM_ID else 0.52,
    }


def schedule_body() -> dict[str, Any]:
    """The two teams meeting in the week being played."""
    return {
        "status": {"currentMatchupPeriod": PERIOD},
        "settings": {
            "scheduleSettings": {
                "matchupPeriodCount": 14,
                "matchupPeriods": {str(period): [period] for period in range(1, 15)},
                "divisions": [{"id": 0, "name": "League Standings"}],
            }
        },
        "schedule": [
            {
                "id": 7,
                "matchupPeriodId": PERIOD,
                "home": matchup_side(TEAM_ID, 38.2),
                "away": matchup_side(OTHER_TEAM_ID, 39.4),
                "winner": "UNDECIDED",
                "playoffTierType": "NONE",
            }
        ],
    }


GAME_PLAYED = 50.0
"""How far into the game already kicked off the games feed reports it, as a
percentage."""


def games_feed() -> Callable[[], httpx.AsyncClient]:
    """ESPN's games feed, reporting the game already kicked off half played."""

    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "events": [{"id": "1", "status": "in", "percentComplete": GAME_PLAYED}]
            },
        )

    return lambda: httpx.AsyncClient(transport=httpx.MockTransport(answer))


def handler(league: dict[str, Any] | None = None) -> Any:
    body = league or league_body()

    def answer(request: httpx.Request) -> httpx.Response:
        views = request.url.params.get_list("view")
        if "proTeamSchedules_wl" in views:
            return httpx.Response(200, json=nfl_body())
        if "kona_player_info" in views:
            period = int(request.url.params["scoringPeriodId"])
            players = json.loads(request.headers["x-fantasy-filter"])["players"]
            named = players.get("filterIds")
            # A league answers for the week asked for alone, and the template
            # for every week the filter names.
            periods = (
                sorted(
                    int(surface.removeprefix(f"11{SEASON}"))
                    for surface in players["filterStatsForTopScoringPeriodIds"][
                        "additionalValue"
                    ]
                    if surface.startswith(f"11{SEASON}")
                )
                if "leaguedefaults" in request.url.path
                else [period]
            )
            return httpx.Response(
                200,
                json={
                    "players": [
                        projected_in(e, *periods)
                        for e in EVERY_ENTRY
                        if named is None or e["id"] in named["value"]
                    ]
                },
            )
        if "mRoster" in views:
            own = re.search(r"/teams/(\d+)$", request.url.path)
            return httpx.Response(
                200,
                json=roster_body(None if own is None else int(own.group(1))),
            )
        if "mDraftDetail" in views:
            return httpx.Response(200, json=body | draft_body())
        # The draft board is read with this same view against a team address,
        # so matching on the view alone would answer it with the league's teams
        # instead of letting the guard below report an unserved read.
        if "mTeam" in views and not re.search(r"/teams/\d+$", request.url.path):
            return httpx.Response(200, json=teams_body())
        if "mTransactions2" in views:
            return httpx.Response(200, json={"transactions": HISTORY})
        if "mPendingTransactions" in views:
            return httpx.Response(200, json={"pendingTransactions": PENDING})
        if "mMatchupScore" in views:
            return httpx.Response(200, json=schedule_body())
        if "mSettings" in views:
            return httpx.Response(200, json=body)
        raise AssertionError(f"unexpected read: {request.url}")

    return answer


def connection(league: dict[str, Any] | None = None) -> Any:
    def connect() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            policy=TransportPolicy(max_attempts=1, burst_requests=100),
            transport=httpx.MockTransport(handler(league)),
            telemetry=lambda record: None,
        )

    return connect


def install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    profile = tmp_path / "espn-profile.json"
    profile.write_text(
        json.dumps({"season": SEASON, "league_id": LEAGUE_ID, "team_id": TEAM_ID})
    )
    credentials = tmp_path / "espn-credentials.json"
    credentials.write_text(json.dumps({"swid": SWID, "espn_s2": "SYNTHETIC"}))
    monkeypatch.setenv(PROFILE_PATH_VARIABLE, str(profile))
    monkeypatch.setenv(CREDENTIALS_PATH_VARIABLE, str(credentials))
    monkeypatch.setenv(HISTORY_PATH_VARIABLE, str(tmp_path / "history.sqlite3"))
    monkeypatch.setenv(MODEL_RUNS_PATH_VARIABLE, str(tmp_path / "model-runs.sqlite3"))


def record(at: datetime, *, nfl: bool = True, locks: bool = True) -> None:
    """The league and its players as these bodies give them, kept in the history
    as the recorder's reads at `at` keep them, without the NFL's games or
    ESPN's locks where the recorder did not keep those yet."""
    schedule = schedule_body()
    settings = league_body()["settings"]
    settings["scheduleSettings"] |= schedule["settings"]["scheduleSettings"]
    rosters = parse_roster_entries(roster_body())
    scores = parse_matchup_scores(schedule)
    games = parse_nfl_schedule_records(nfl_body())

    def league(kind: str, records: Mapping[Any, Any]) -> list[Fact]:
        return [
            Fact("league_state", (SEASON, LEAGUE_ID, kind, key), (json.dumps(one),))
            for key, one in records.items()
        ]

    players = [entry["player"] for entry in EVERY_ENTRY]
    reads: dict[str, tuple[dict[str, Any], list[Fact]]] = {
        TEMPLATE: (
            {"scoring_period": PERIOD},
            [
                *(
                    Fact(
                        "players",
                        (SEASON, one["id"]),
                        (
                            one["fullName"],
                            one["proTeamId"],
                            one["defaultPositionId"],
                            json.dumps(one["eligibleSlots"]),
                            one["injuryStatus"],
                            None,
                        ),
                    )
                    for one in players
                ),
                *(
                    Fact(
                        "projections",
                        (SEASON, one["id"], WEEK, week),
                        (json.dumps(line["stats"]),),
                    )
                    for one in players
                    for line in one["stats"]
                    if line["statSplitTypeId"] == 1
                    for week in range(PERIOD, 19)
                ),
                *(
                    Fact("nfl_schedule", (SEASON, kind, key), (json.dumps(one),))
                    for kind, records in (
                        (NFL_CLUB, games.teams),
                        (NFL_GAME, games.games),
                    )
                    for key, one in records.items()
                    if nfl
                ),
            ],
        ),
        LEAGUE: (
            {"league_id": LEAGUE_ID, "scoring_period": PERIOD},
            [
                *league("settings", {0: settings}),
                *league("status", {0: league_body()["status"]}),
                *league("team", {one["id"]: one for one in teams_body()["teams"]}),
                *league("roster", rosters.entries),
                *(league("locks", rosters.locks) if locks else ()),
            ],
        ),
        MATCHUPS: (
            {"league_id": LEAGUE_ID, "matchup_period": scores.matchup_period},
            league("matchup", scores.matchups),
        ),
    }
    with closing(open_history()) as history:
        for source, (scope, facts) in reads.items():
            history.record_attempt(
                source=source,
                started_at=at.timestamp(),
                finished_at=at.timestamp(),
                outcome="read",
                season=SEASON,
                scope=scope,
                facts=facts,
            )
