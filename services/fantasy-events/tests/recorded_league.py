"""A history written the way the recorder writes one, from ESPN bodies in the
shapes the test leagues were read in."""

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from fantasy_state import (
    INJURY_REPORT,
    LEAGUE,
    REFUSED,
    TEMPLATE,
    Fact,
    Installation,
    Listing,
    SqliteHistory,
)

SEASON = 2026
LEAGUE_ID = 12345
OWNER = 4
"""The installation's own team."""

RIVAL = 1
OTHER = 3
INSTALLATION = Installation(season=SEASON, league_id=LEAGUE_ID, team_id=OWNER)

NOON = datetime(2026, 12, 14, 17, 0, tzinfo=UTC)
"""Monday December 14, 2026, which `_when` writes as Mon 2026-12-14 17:00 UTC."""

WIDE_RECEIVER = 3
RUNNING_BACK = 2
JETS = 20
FALCONS = 1


def ms(moment: datetime) -> int:
    return int(moment.timestamp() * 1000)


def item(player_id: int, action: str, *, source: int, to: int) -> dict[str, Any]:
    return {
        "playerId": player_id,
        "type": action,
        "fromTeamId": source,
        "toTeamId": to,
        "fromLineupSlotId": -1,
        "toLineupSlotId": -1,
    }


def record(
    transaction_id: str,
    stage: str,
    *,
    team: int,
    items: list[dict[str, Any]] | None = None,
    status: str | None = "EXECUTED",
    at: datetime = NOON,
    **fields: Any,
) -> dict[str, Any]:
    """A transaction as ESPN files it, without the member who filed it, which
    the recorder leaves out. `fields` are ESPN's own keys."""
    body: dict[str, Any] = {
        "id": transaction_id,
        "type": stage,
        "teamId": team,
        "executionType": "EXECUTE",
        "scoringPeriodId": 15,
        "bidAmount": 0,
        "isLeagueManager": False,
        "proposedDate": ms(at),
        "items": items or [],
        **fields,
    }
    if status is not None:
        body["status"] = status
    return body


def entry(player_id: int, how: str = "DRAFT", at: datetime = NOON) -> dict[str, Any]:
    return {
        "playerId": player_id,
        "lineupSlotId": 20,
        "acquisitionType": how,
        "acquisitionDate": ms(at),
    }


@dataclass
class RecordedLeague:
    """The league and the players as ESPN stands, which a test changes between
    the recorder's polls. Each poll keeps what changed, as the recorder does."""

    history: SqliteHistory
    settings: dict[str, Any] = field(
        default_factory=lambda: {
            "name": "AGM Test League",
            "tradeSettings": {"vetoVotesRequired": 2, "deadlineDate": ms(NOON)},
        }
    )
    teams: dict[int, str] = field(
        default_factory=lambda: {
            RIVAL: "Gridiron Ghosts",
            OTHER: "Third",
            OWNER: "Sandbox",
        }
    )
    transactions: dict[str, dict[str, Any]] = field(default_factory=dict)
    pending: dict[str, dict[str, Any]] = field(default_factory=dict)
    rosters: dict[int, list[dict[str, Any]]] = field(
        default_factory=lambda: {RIVAL: [], OTHER: [], OWNER: []}
    )
    players: dict[int, tuple[str, int, int, str | None]] = field(default_factory=dict)
    """Each player's name, club, position, and ESPN status."""

    clubs: dict[int, str] = field(
        default_factory=lambda: {JETS: "NYJ", FALCONS: "ATL", 0: "FA"}
    )
    clock: float = NOON.timestamp()

    def latest(self) -> int:
        latest = self.history.latest_attempt()
        assert latest is not None
        return latest

    def poll(self, *, failed: dict[str, str] | None = None) -> int:
        """One read of the league, `failed` naming any part that failed."""

        def kept(kind: str, records: dict[Any, Any]) -> list[Fact]:
            return [
                Fact(
                    "league_state",
                    (SEASON, LEAGUE_ID, kind, key),
                    (json.dumps(record, sort_keys=True),),
                )
                for key, record in records.items()
            ]

        pending = kept("pending", self.pending)
        self.clock += 300
        self.history.record_attempt(
            source=LEAGUE,
            started_at=self.clock - 1,
            finished_at=self.clock,
            outcome="failed" if failed else "read",
            failure=next(iter((failed or {}).values()), None),
            season=SEASON,
            scope={"league_id": LEAGUE_ID, "failed": failed}
            if failed
            else {"league_id": LEAGUE_ID},
            facts=[
                *kept("settings", {0: self.settings}),
                *kept(
                    "team",
                    {
                        team: {"id": team, "name": name}
                        for team, name in self.teams.items()
                    },
                ),
                *kept("transaction", self.transactions),
                *pending,
                *([] if "rosters" in (failed or {}) else kept("roster", self.rosters)),
            ],
            listed=[
                Listing(
                    "league_state",
                    (SEASON, LEAGUE_ID, "pending"),
                    frozenset(fact.key for fact in pending),
                )
            ],
        )
        return self.latest()

    def refused(self) -> int:
        """A read ESPN refused the login for, which keeps nothing."""
        self.clock += 300
        self.history.record_attempt(
            source=LEAGUE,
            started_at=self.clock - 1,
            finished_at=self.clock,
            outcome="failed",
            failure=REFUSED,
        )
        return self.latest()

    def template(self) -> int:
        """One read of every player and of the clubs."""
        self.clock += 300
        self.history.record_attempt(
            source=TEMPLATE,
            started_at=self.clock - 1,
            finished_at=self.clock,
            outcome="read",
            season=SEASON,
            facts=[
                *(
                    Fact(
                        "players",
                        (SEASON, player_id),
                        (name, club, position, "[]", status, None),
                    )
                    for player_id, (
                        name,
                        club,
                        position,
                        status,
                    ) in self.players.items()
                ),
                *(
                    Fact("pro_teams", (SEASON, club), (abbrev,))
                    for club, abbrev in self.clubs.items()
                ),
            ],
        )
        return self.latest()

    def report(self, week: int, club: str, filing: dict[str, list[str]] | None) -> int:
        """One read of NFL.com's report, finding a club's filing for a week."""
        self.clock += 300
        self.history.record_attempt(
            source=INJURY_REPORT,
            started_at=self.clock - 1,
            finished_at=self.clock,
            outcome="read",
            season=SEASON,
            facts=[
                Fact(
                    "injury_reports",
                    (SEASON, week, club),
                    (None if filing is None else json.dumps(filing),),
                )
            ],
        )
        return self.latest()
