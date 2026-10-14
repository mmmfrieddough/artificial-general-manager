"""A game's first snapshot is the one taken nearest its end, so a later one
must not replace it."""

from pathlib import Path

from fantasy_state import ProjectionSnapshot, SnapshotPlayer, open_projection_snapshots


def snapshot(taken_at: float, targets: float) -> ProjectionSnapshot:
    return ProjectionSnapshot(
        game_id=401872990,
        ended_at=100.0,
        taken_at=taken_at,
        players={
            7: SnapshotPlayer(team=8, position=3, weeks={6: (targets, 2.0, 11.5)})
        },
    )


def test_the_first_snapshot_of_a_game_is_kept_whole(tmp_path: Path) -> None:
    store = open_projection_snapshots(tmp_path / "durable.sqlite3")

    store.record(season=2026, snapshot=snapshot(101.0, 6.0))
    store.record(season=2026, snapshot=snapshot(900.0, 9.0))

    assert store.read(season=2026, game_ids=[401872990, 1]) == {
        401872990: snapshot(101.0, 6.0)
    }
    assert store.read(season=2025, game_ids=[401872990]) == {}
