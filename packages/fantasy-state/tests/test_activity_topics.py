"""What the activity feed's store gives back to the next turn that reads it."""

from datetime import UTC, datetime
from pathlib import Path

from espn_fantasy import HeldFeed
from fantasy_state.activity_topics import open_activity_topic_store

COVERED = datetime(2026, 10, 3, 12, 0, tzinfo=UTC)


def _topic(topic_id: str) -> dict[str, object]:
    return {"id": topic_id, "type": "ACTIVITY_TRANSACTIONS", "date": 1, "messages": []}


def test_a_league_nothing_has_read_holds_nothing(tmp_path: Path) -> None:
    held = open_activity_topic_store(tmp_path / "state.sqlite3", team_id=4).held(
        season=2026, league_id=1
    )

    assert held.topics == {}
    assert held.covered_from is None


def test_topics_and_their_coverage_reach_another_process(tmp_path: Path) -> None:
    path = tmp_path / "state.sqlite3"
    open_activity_topic_store(path, team_id=4).hold(
        season=2026,
        league_id=1,
        topics=[_topic("a"), _topic("b")],
        covered_from=COVERED,
    )
    later = datetime(2026, 10, 10, tzinfo=UTC)
    open_activity_topic_store(path, team_id=4).hold(
        season=2026, league_id=1, topics=[_topic("c")], covered_from=later
    )

    held = open_activity_topic_store(path, team_id=4).held(season=2026, league_id=1)

    assert held.topics == {name: _topic(name) for name in ("a", "b", "c")}
    assert held.covered_from == later


def test_another_season_league_or_team_shares_nothing(tmp_path: Path) -> None:
    """An offer reaches only its two teams, so what one team read is not
    another's to be shown."""
    path = tmp_path / "state.sqlite3"
    store = open_activity_topic_store(path, team_id=4)
    store.hold(season=2026, league_id=1, topics=[_topic("a")], covered_from=COVERED)

    assert store.held(season=2027, league_id=1).topics == {}
    assert store.held(season=2026, league_id=2).covered_from is None
    assert open_activity_topic_store(path, team_id=1).held(
        season=2026, league_id=1
    ) == (HeldFeed(topics={}, covered_from=None))
