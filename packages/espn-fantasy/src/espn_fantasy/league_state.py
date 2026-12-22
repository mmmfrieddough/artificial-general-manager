"""The bound league's state, read with the installation's login: each part as
ESPN gives it, without the player records a roster and the player pool carry,
which the league template gives for every league."""

import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .players import _NO_RANKINGS
from .reads import _activity_page, _league_url, _parsed
from .teams import owner_names
from .transport import EspnHttpClient

LEAGUE_STATE = "league_state"
MOVES = "moves"
ROSTER_ENTRIES = "roster_entries"
WAIVER_POOL = "waiver_pool"
MATCHUP_SCORES = "matchup_scores"
LEAGUE_FEED = "league_feed"

POOL_LIMIT = 2000
"""Players asked for from the pool at once, above every player ESPN lists. The
run that opens each week puts every unrostered one on waivers."""

FEED_LIMIT = 5000
"""Topics asked for from the activity feed at once, newest first, above what a
league files in a season."""

_PRIVATE = frozenset({"draftStrategy", "watchList", "logo", "logoType"})
"""Of a team's fields, the owner's own draft plans and watch list, which ESPN
shows only the reading team, and its logo."""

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
class LeagueState:
    scoring_period: int
    settings: Mapping[str, Any]
    status: Mapping[str, Any]
    teams: Mapping[int, Mapping[str, Any]]
    managers: Mapping[int, tuple[str, ...]]
    """Each team's owners' names, by team."""

    moves: Mapping[str, Mapping[str, Any]]
    """The current scoring period's transactions, by id."""

    pending: Mapping[str, Mapping[str, Any]]
    """What is pending for the reading team, by id: offers to it, and its own
    claims and offers."""


LOCKS = ("lineupLocked", "rosterLocked", "tradeLocked")
"""ESPN's flags for a player held from a lineup change, a roster move, and a
trade."""


@dataclass(frozen=True, slots=True)
class RosterEntries:
    entries: Mapping[int, Sequence[Mapping[str, Any]]]
    """Each team's roster, by team: every player on it with his lineup slot and
    how and when he came, in player order."""

    locks: Mapping[int, Mapping[str, Sequence[int]]]
    """The players on each team that each of `LOCKS` holds, by team. Kept apart
    from the entries, which change only with a move."""


@dataclass(frozen=True, slots=True)
class MatchupScores:
    matchup_period: int
    """The matchup period in progress as of the read."""

    matchups: Mapping[int, Mapping[str, Any]]
    """Every matchup of the season, by id."""


def _without(record: Mapping[str, Any], keys: Collection[str]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key not in keys}


def _moves(payloads: Any) -> dict[str, dict[str, Any]]:
    """ESPN leaves the `transactions` key out where there are none."""
    return {payload["id"]: payload for payload in payloads or ()}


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
        managers=owner_names(payload),
        moves=_moves(payload.get("transactions")),
        pending={
            record["id"]: record for record in payload.get("pendingTransactions") or ()
        },
    )


def parse_roster_entries(payload: Any) -> RosterEntries:
    return RosterEntries(
        entries={
            team["id"]: sorted(
                (_without(entry, _UNMOVED) for entry in team["roster"]["entries"]),
                key=lambda entry: entry["playerId"],
            )
            for team in payload["teams"]
        },
        locks={
            team["id"]: {
                lock: sorted(
                    entry["playerId"]
                    for entry in team["roster"]["entries"]
                    if entry["playerPoolEntry"][lock]
                )
                for lock in LOCKS
            }
            for team in payload["teams"]
        },
    )


def parse_waiver_pool(payload: Any) -> dict[int, dict[str, Any]]:
    players = payload["players"]
    if len(players) >= POOL_LIMIT:
        raise ValueError("the pool runs past one page")
    return {
        entry["id"]: {key: entry[key] for key in _WAITING if key in entry}
        for entry in players
    }


def parse_matchup_scores(payload: Any) -> MatchupScores:
    return MatchupScores(
        matchup_period=payload["status"]["currentMatchupPeriod"],
        matchups={
            matchup["id"]: matchup
            | {
                side: _without(matchup[side], _ROSTERS)
                for side in ("home", "away")
                if side in matchup
            }
            for matchup in payload["schedule"]
        },
    )


def parse_feed(payload: Any) -> dict[str, dict[str, Any]]:
    return {topic["id"]: topic for topic in payload["topics"]}


async def read_league_state(
    http: EspnHttpClient, *, season: int, league_id: int
) -> LeagueState:
    """The league's settings, status, and teams with ESPN's playoff outlook for
    each, with the current scoring period's transactions and what is pending,
    in one read."""
    answer = await http.get_json(
        operation=LEAGUE_STATE,
        url=_league_url(season, league_id),
        params={
            "view": [
                "mSettings",
                "mTeam",
                "mStandings",
                "mTransactions2",
                "mPendingTransactions",
            ]
        },
    )
    return _parsed(LEAGUE_STATE, answer.payload, parse_league_state)


async def read_moves(
    http: EspnHttpClient, *, season: int, league_id: int, scoring_period: int
) -> dict[str, dict[str, Any]]:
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
    http: EspnHttpClient, *, season: int, league_id: int
) -> RosterEntries:
    """Each team's roster, and which of its players are locked.

    The matchup view carries the same entries as the roster view at a tenth of
    its weight on the wire, its player records holding no stats or outlooks.
    """
    answer = await http.get_json(
        operation=ROSTER_ENTRIES,
        url=_league_url(season, league_id),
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
                    # A season ESPN holds no stats for, so that a player comes
                    # without his stats, which change while his game is played.
                    "filterStatsForExternalIds": {"value": [1999]},
                    **_NO_RANKINGS,
                }
            }
        ),
    )
    return _parsed(WAIVER_POOL, answer.payload, parse_waiver_pool)


async def read_matchup_scores(
    http: EspnHttpClient, *, season: int, league_id: int
) -> MatchupScores:
    """The matchup period in progress and every matchup of the season: who plays
    whom in which period, and the score and result of each one played."""
    answer = await http.get_json(
        operation=MATCHUP_SCORES,
        url=_league_url(season, league_id),
        params={"view": "mMatchupScore"},
    )
    return _parsed(MATCHUP_SCORES, answer.payload, parse_matchup_scores)


async def read_feed(
    http: EspnHttpClient, *, season: int, league_id: int
) -> dict[str, dict[str, Any]]:
    """The season's whole activity feed, by topic id: every add, drop, and
    trade event, and every change to the league's settings."""
    # Not cached under `ACTIVITY`, which some writes invalidate: without the last
    # answer's ETag the whole season would be downloaded again.
    answer = await _activity_page(
        http,
        season=season,
        league_id=league_id,
        limit=FEED_LIMIT,
        max_age=0.0,
        operation=LEAGUE_FEED,
    )
    return _parsed(LEAGUE_FEED, answer.payload, parse_feed)
