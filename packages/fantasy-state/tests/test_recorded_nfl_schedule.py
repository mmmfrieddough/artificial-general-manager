"""A past state's kickoffs and byes come from what the recorder kept, so a
schedule rebuilt wrongly, or from the wrong read, puts a lock at the wrong time
in a run of the model as of then."""

import json
from pathlib import Path
from typing import Any

from espn_fantasy.nfl_games import (
    parse_nfl_schedule_records,
    parse_nfl_season_schedule,
)
from fantasy_state import (
    NFL_CLUB,
    NFL_GAME,
    TEMPLATE,
    Fact,
    Listing,
    SqliteHistory,
    nfl_schedule_at,
    open_history_store,
)

KICKOFF_MS = 1797622800000
DAY_MS = 86_400_000


def game(game_id: int, week: int, kickoff_ms: int) -> dict[str, Any]:
    return {
        "id": game_id,
        "scoringPeriodId": week,
        "homeProTeamId": 1,
        "awayProTeamId": 2,
        "date": kickoff_ms,
        "startTimeTBD": False,
        "validForLocking": True,
    }


def document(*games: dict[str, Any]) -> dict[str, Any]:
    """Two clubs, the first listing every game."""
    return {
        "settings": {
            "proTeams": [
                {
                    "id": 1,
                    "abbrev": "AAA",
                    "byeWeek": 9,
                    "proGamesByScoringPeriod": {"15": list(games)},
                },
                {"id": 2, "abbrev": "BBB", "byeWeek": 10},
            ]
        }
    }


def keep(log: SqliteHistory, at: float, payload: dict[str, Any]) -> int:
    """A template read keeping `payload`'s records, as the recorder keeps them,
    and the attempt that kept them."""
    records = parse_nfl_schedule_records(payload)
    kept = {NFL_CLUB: records.teams, NFL_GAME: records.games}
    log.record_attempt(
        source=TEMPLATE,
        started_at=at - 0.5,
        finished_at=at,
        outcome="read",
        season=2026,
        scope={},
        facts=[
            Fact("nfl_schedule", (2026, kind, key), (json.dumps(record),))
            for kind, records in kept.items()
            for key, record in records.items()
        ],
        listed=[
            Listing(
                "nfl_schedule",
                (2026, kind),
                frozenset((2026, kind, key) for key in records),
            )
            for kind, records in kept.items()
        ],
    )
    latest = log.latest_attempt()
    assert latest is not None
    return latest.attempt_id


def test_the_schedule_rebuilds_as_it_stood_at_each_read(tmp_path: Path) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")
    before = document(game(1, 15, KICKOFF_MS), game(2, 15, KICKOFF_MS + DAY_MS))
    # The first game moved a day, and the second is no longer listed.
    after = document(game(1, 15, KICKOFF_MS + DAY_MS))

    first = keep(log, 1.0, before)
    second = keep(log, 2.0, after)

    assert nfl_schedule_at(log, season=2026, at=first) == parse_nfl_season_schedule(
        before
    )
    assert nfl_schedule_at(log, season=2026, at=second) == parse_nfl_season_schedule(
        after
    )


def test_a_season_with_no_club_kept_by_then_has_no_schedule(tmp_path: Path) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")
    kept = keep(log, 1.0, document(game(1, 15, KICKOFF_MS)))

    assert nfl_schedule_at(log, season=2026, at=kept - 1) is None
    assert nfl_schedule_at(log, season=2027, at=kept) is None
