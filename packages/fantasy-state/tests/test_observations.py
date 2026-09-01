"""Recording failures that lose a window nothing can go back and observe."""

from pathlib import Path

from fantasy_state import open_observations

KIND = "espn.projection"
SUBJECT = "2026/3/4362628"


def test_a_value_that_has_not_moved_is_not_recorded_again(tmp_path: Path) -> None:
    # Polling writes one row per transition rather than one per poll, or the
    # moment a figure changed is buried under every poll that saw it standing.
    observations = open_observations(tmp_path / "observations.sqlite3")

    assert observations.record(kind=KIND, subject=SUBJECT, value="14.7")
    assert not observations.record(kind=KIND, subject=SUBJECT, value="14.7")

    assert len(observations.history(kind=KIND, subject=SUBJECT)) == 1


def test_what_a_subject_held_before_survives_what_it_holds_now(
    tmp_path: Path,
) -> None:
    clock = iter([100.0, 200.0])
    observations = open_observations(
        tmp_path / "observations.sqlite3", now=lambda: next(clock)
    )

    observations.record(kind=KIND, subject=SUBJECT, value="14.7")
    observations.record(kind=KIND, subject=SUBJECT, value="9.2")

    assert [
        (entry.observed_at, entry.value)
        for entry in observations.history(kind=KIND, subject=SUBJECT)
    ] == [(100.0, "14.7"), (200.0, "9.2")]


def test_a_recorded_value_outlives_the_process_that_recorded_it(
    tmp_path: Path,
) -> None:
    path = tmp_path / "observations.sqlite3"
    first = open_observations(path)
    first.record(kind=KIND, subject=SUBJECT, value="14.7")
    first.close()

    assert (
        open_observations(path).history(kind=KIND, subject=SUBJECT)[0].value == "14.7"
    )
