"""Recording failures that lose a window nothing can go back and observe."""

from pathlib import Path

from fantasy_state import open_observations

SOURCE = "espn-fantasy"
DATASET = "players"
REQUEST = "https://example.invalid/players?scoringPeriodId=3"


def test_a_document_that_has_not_moved_is_not_kept_again(tmp_path: Path) -> None:
    # Every read passes through here, so keeping one per fetch would fill the
    # budget with copies and bury the moment a source actually changed.
    observations = open_observations(tmp_path / "observations.sqlite3")

    assert observations.record(
        source=SOURCE, dataset=DATASET, request=REQUEST, document='{"points": 14.7}'
    )
    assert not observations.record(
        source=SOURCE, dataset=DATASET, request=REQUEST, document='{"points": 14.7}'
    )

    assert (
        len(observations.history(source=SOURCE, dataset=DATASET, request=REQUEST)) == 1
    )


def test_what_a_request_returned_before_survives_what_it_returns_now(
    tmp_path: Path,
) -> None:
    clock = iter([100.0, 200.0])
    observations = open_observations(
        tmp_path / "observations.sqlite3", now=lambda: next(clock)
    )

    for points in ('{"points": 14.7}', '{"points": 9.2}'):
        observations.record(
            source=SOURCE, dataset=DATASET, request=REQUEST, document=points
        )

    assert [
        (entry.observed_at, entry.document)
        for entry in observations.history(
            source=SOURCE, dataset=DATASET, request=REQUEST
        )
    ] == [(100.0, '{"points": 14.7}'), (200.0, '{"points": 9.2}')]


def test_a_kept_document_outlives_the_process_that_kept_it(tmp_path: Path) -> None:
    path = tmp_path / "observations.sqlite3"
    first = open_observations(path)
    first.record(
        source=SOURCE, dataset=DATASET, request=REQUEST, document='{"points": 14.7}'
    )
    first.close()

    kept = open_observations(path).history(
        source=SOURCE, dataset=DATASET, request=REQUEST
    )
    assert kept[0].document == '{"points": 14.7}'


def test_a_churning_dataset_cannot_evict_a_quiet_one(tmp_path: Path) -> None:
    # The point of a per-dataset eviction: a source that changes every poll
    # would otherwise push out the transaction history nothing can rebuild.
    observations = open_observations(tmp_path / "observations.sqlite3", budget=4096)
    observations.record(
        source=SOURCE,
        dataset="transactions",
        request="https://example.invalid/transactions",
        document='{"transactions": []}',
    )
    for poll in range(400):
        observations.record(
            source=SOURCE,
            dataset="players",
            request=REQUEST,
            document=f'{{"points": {poll}, "padding": "{"x" * 200}"}}',
        )

    assert observations.history(
        source=SOURCE,
        dataset="transactions",
        request="https://example.invalid/transactions",
    )
    assert observations.history(source=SOURCE, dataset=DATASET, request=REQUEST)
