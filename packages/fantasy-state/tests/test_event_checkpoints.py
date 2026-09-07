"""What a source's checkpoint keeps across the restart that is the point of it."""

from pathlib import Path

from fantasy_state import open_event_checkpoints

TRANSACTIONS = "espn.transactions"
INACTIVES = "nfl.inactives"


def test_a_source_nothing_has_read_is_not_established(tmp_path: Path) -> None:
    checkpoints = open_event_checkpoints(tmp_path / "durable.sqlite3")

    assert not checkpoints.established(TRANSACTIONS)
    assert checkpoints.delivered(TRANSACTIONS) == set()


def test_establishing_adopts_subjects_without_delivering_them(tmp_path: Path) -> None:
    checkpoints = open_event_checkpoints(tmp_path / "durable.sqlite3")

    checkpoints.establish(TRANSACTIONS, ["a", "b"])

    assert checkpoints.established(TRANSACTIONS)
    assert checkpoints.delivered(TRANSACTIONS) == {"a", "b"}


def test_a_source_with_no_history_is_still_established(tmp_path: Path) -> None:
    # A league whose season has not started yet establishes on an empty read.
    # Treating that as unestablished would announce its first transaction ever
    # as a burst of history on the poll after it.
    checkpoints = open_event_checkpoints(tmp_path / "durable.sqlite3")

    checkpoints.establish(TRANSACTIONS, [])

    assert checkpoints.established(TRANSACTIONS)


def test_what_was_recorded_survives_reopening_the_file(tmp_path: Path) -> None:
    path = tmp_path / "durable.sqlite3"
    first = open_event_checkpoints(path)
    first.establish(TRANSACTIONS, ["a"])
    first.record(TRANSACTIONS, "b")
    first.close()

    second = open_event_checkpoints(path)

    assert second.established(TRANSACTIONS)
    assert second.delivered(TRANSACTIONS) == {"a", "b"}


def test_sources_do_not_read_each_other(tmp_path: Path) -> None:
    # Adding a source is naming one, so nothing may leak between two names the
    # schema has never heard of.
    checkpoints = open_event_checkpoints(tmp_path / "durable.sqlite3")

    checkpoints.establish(TRANSACTIONS, ["a"])

    assert not checkpoints.established(INACTIVES)
    assert checkpoints.delivered(INACTIVES) == set()


def test_recording_the_same_subject_twice_is_not_an_error(tmp_path: Path) -> None:
    # A retry that spans a Gateway restart delivers a second time, and the
    # checkpoint it lands on has already been written.
    checkpoints = open_event_checkpoints(tmp_path / "durable.sqlite3")
    checkpoints.establish(TRANSACTIONS, [])

    checkpoints.record(TRANSACTIONS, "a")
    checkpoints.record(TRANSACTIONS, "a")

    assert checkpoints.delivered(TRANSACTIONS) == {"a"}
