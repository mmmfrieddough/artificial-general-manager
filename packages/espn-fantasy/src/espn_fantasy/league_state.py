"""The bound league's state, read with the installation's login: each part as
ESPN gives it, without login ids or members' names, and without the player
records a roster and the player pool carry, which the league template gives for
every league."""

import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any

from .reads import _league_url, _parsed
from .transactions import (
    EXECUTED,
    ROSTER_CHANGE,
    MoveStage,
    Transaction,
    _records,
    move_stage,
)
from .transport import EspnHttpClient

LEAGUE_STATE = "league_state"
MOVES = "moves"
ROSTER_ENTRIES = "roster_entries"
WAIVER_POOL = "waiver_pool"
MATCHUP_SCORES = "matchup_scores"

POOL_LIMIT = 2000
"""Players asked for from the pool at once, above every player ESPN lists. The
run that opens each week puts every unrostered one on waivers."""

_PRIVATE = frozenset(
    {"owners", "primaryOwner", "draftStrategy", "watchList", "logo", "logoType"}
)
"""Of a team's fields, its owners' login ids, the owner's own draft plans and
watch list, which ESPN shows only the reading team, and its logo."""

_UNMOVED = frozenset({"playerPoolEntry", "injuryStatus", "pendingTransactionIds"})
"""Of a roster entry's fields, the player's record and two that change without
a move: his injury status, which the league template carries, and the pending
items he is in, which are kept apart."""

_ROSTERS = frozenset(
    {
        "rosterForCurrentScoringPeriod",
        "rosterForMatchupPeriod",
        "rosterForMatchupPeriodDelayed",
    }
)
"""A matchup side's rosters, which the rosters read keeps."""

_WAITING = ("status", "waiverProcessDate", "droppedByEliminatedTeam")
"""What the pool says of a player on waivers, beside his record."""

_NO_SCHEDULE = json.dumps({"schedule": {"filterMatchupPeriodIds": {"value": [0]}}})
"""Matchup period 0, which no matchup has. An empty list brings every one."""


@dataclass(frozen=True, slots=True)
class Moves:
    records: Mapping[str, Mapping[str, Any]]
    """Each transaction as ESPN gives it, by id, without the login id of the
    member who filed it."""

    done: Mapping[str, Transaction]
    """Those that took effect, by id: a player or a lineup moved, as against
    an offer, a claim waiting, a cancellation, or a vote."""

    def __or__(self, other: "Moves") -> "Moves":
        return Moves({**self.records, **other.records}, {**self.done, **other.done})


NO_MOVES = Moves({}, {})


@dataclass(frozen=True, slots=True)
class LeagueState:
    scoring_period: int
    settings: Mapping[str, Any]
    status: Mapping[str, Any]
    teams: Mapping[int, Mapping[str, Any]]
    moves: Moves
    """The current scoring period's."""

    pending: Mapping[str, Mapping[str, Any]]
    """What is pending for the reading team, by id: offers to it, and its own
    claims and offers."""


def _without(record: Mapping[str, Any], keys: Collection[str]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key not in keys}


def _took_effect(record: Transaction) -> bool:
    return move_stage(record) is MoveStage.EXECUTED or (
        record.stage == ROSTER_CHANGE and record.status == EXECUTED
    )


def _moves(payloads: Any) -> Moves:
    """ESPN leaves the `transactions` key out where there are none."""
    payloads = list(payloads or ())
    return Moves(
        records={
            payload["id"]: _without(payload, {"memberId"}) for payload in payloads
        },
        done={
            record.transaction_id: record
            for record in _records(payloads)
            if _took_effect(record)
        },
    )


def teams_moved(record: Transaction) -> set[int]:
    """The teams whose rosters a move changed."""
    return {
        record.team_id,
        *(
            team
            for item in record.items
            for team in (item.from_team_id, item.to_team_id)
        ),
    } - {0}


def parse_league_state(payload: Any) -> LeagueState:
    settings = payload["settings"]
    teams = payload["teams"]
    # ESPN answers a view it does not honour by leaving its fields out.
    if "scoringSettings" not in settings or any(
        "waiverRank" not in team for team in teams
    ):
        raise ValueError("a view went unanswered")
    return LeagueState(
        scoring_period=payload["scoringPeriodId"],
        settings=settings,
        status=payload["status"],
        teams={team["id"]: _without(team, _PRIVATE) for team in teams},
        moves=_moves(payload.get("transactions")),
        pending={
            record["id"]: _without(record, {"memberId"})
            for record in payload.get("pendingTransactions") or ()
        },
    )


def parse_roster_entries(payload: Any) -> dict[int, list[dict[str, Any]]]:
    """Every team's roster in a league's answer, or the one team's in a team's."""
    return {
        team["id"]: sorted(
            (_without(entry, _UNMOVED) for entry in team["roster"]["entries"]),
            key=lambda entry: entry["playerId"],
        )
        for team in payload.get("teams", [payload])
    }


def parse_waiver_pool(payload: Any) -> dict[int, dict[str, Any]]:
    players = payload["players"]
    if len(players) >= POOL_LIMIT:
        raise ValueError("the pool runs past one page")
    return {
        entry["id"]: {key: entry[key] for key in _WAITING if key in entry}
        for entry in players
    }


def parse_matchup_scores(payload: Any) -> dict[int, dict[str, Any]]:
    return {
        matchup["id"]: matchup
        | {
            side: _without(matchup[side], _ROSTERS)
            for side in ("home", "away")
            if side in matchup
        }
        for matchup in payload["schedule"]
    }


async def read_league_state(
    http: EspnHttpClient, *, season: int, league_id: int
) -> LeagueState:
    """The league's settings, status, and teams, with the current scoring
    period's transactions and what is pending, in one read."""
    answer = await http.get_json(
        operation=LEAGUE_STATE,
        url=_league_url(season, league_id),
        params={
            "view": ["mSettings", "mTeam", "mTransactions2", "mPendingTransactions"]
        },
    )
    return _parsed(LEAGUE_STATE, answer.payload, parse_league_state)


async def read_moves(
    http: EspnHttpClient, *, season: int, league_id: int, scoring_period: int
) -> Moves:
    """One scoring period's transactions."""
    answer = await http.get_json(
        operation=MOVES,
        url=_league_url(season, league_id),
        params={"view": "mTransactions2", "scoringPeriodId": str(scoring_period)},
    )
    return _parsed(
        MOVES, answer.payload, lambda payload: _moves(payload.get("transactions"))
    )


async def read_roster_entries(
    http: EspnHttpClient, *, season: int, league_id: int, team_id: int | None = None
) -> dict[int, list[dict[str, Any]]]:
    """Each team's roster, by team, or only `team_id`'s: every player on it
    with his lineup slot and how and when he came, in player order.

    The matchup view carries the same entries as the roster view at a tenth of
    its weight on the wire, its player records holding no stats or outlooks.
    """
    url = _league_url(season, league_id)
    answer = await http.get_json(
        operation=ROSTER_ENTRIES,
        url=url if team_id is None else f"{url}/teams/{team_id}",
        params={"view": "mMatchup"},
        fantasy_filter=_NO_SCHEDULE,
    )
    return _parsed(ROSTER_ENTRIES, answer.payload, parse_roster_entries)


async def read_waiver_pool(
    http: EspnHttpClient, *, season: int, league_id: int, scoring_period: int
) -> dict[int, dict[str, Any]]:
    """Every player on waivers in the league, by player, with when he clears."""
    answer = await http.get_json(
        operation=WAIVER_POOL,
        url=_league_url(season, league_id),
        params={"view": "kona_player_info", "scoringPeriodId": str(scoring_period)},
        fantasy_filter=json.dumps(
            {
                "players": {
                    "filterStatus": {"value": ["WAIVERS"]},
                    "limit": POOL_LIMIT,
                    # ESPN refuses a limit with no order.
                    "sortPercOwned": {"sortPriority": 1, "sortAsc": False},
                    # As few of each player's stats as ESPN will send.
                    "filterStatsForTopScoringPeriodIds": {
                        "value": 1,
                        "additionalValue": [],
                    },
                    # A scoring period no season reaches, so that no rankings
                    # come, which are most of each player's record.
                    "filterRanksForScoringPeriodIds": {"value": [99]},
                }
            }
        ),
    )
    return _parsed(WAIVER_POOL, answer.payload, parse_waiver_pool)


async def read_matchup_scores(
    http: EspnHttpClient, *, season: int, league_id: int
) -> dict[int, dict[str, Any]]:
    """Every matchup of the season, by id: who plays whom in which matchup
    period, and the score and result of each one played."""
    answer = await http.get_json(
        operation=MATCHUP_SCORES,
        url=_league_url(season, league_id),
        params={"view": "mMatchupScore"},
    )
    return _parsed(MATCHUP_SCORES, answer.payload, parse_matchup_scores)
