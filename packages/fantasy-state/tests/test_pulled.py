"""A week ESPN pulled read as still standing, a week it only moved read as
pulled, or the token it left taken for what it projected before."""

from pathlib import Path

from fantasy_engine.scoring import ScoringRule
from fantasy_state import (
    TEMPLATE,
    WEEK,
    Fact,
    PulledWeek,
    open_history_store,
    pulled_weeks,
)

RECEIVER = 3
CATCHES = {53: ScoringRule(points=1.0)}


def test_a_pulled_week_keeps_what_espn_projected_before(tmp_path: Path) -> None:
    log = open_history_store(tmp_path / "history.sqlite3")

    def read(at: float, *weeks: tuple[int, float | None]) -> None:
        log.record_attempt(
            source=TEMPLATE,
            started_at=at - 0.5,
            finished_at=at,
            outcome="read",
            season=2026,
            facts=[
                Fact(
                    "projections",
                    (2026, player, WEEK, 4),
                    (None if catches is None else f'{{"53":{catches}}}',),
                )
                for player, catches in weeks
            ],
        )

    read(1.0, (10, 6), (11, 5), (12, 4), (13, 3), (15, 12), (14, None))
    read(2.0, (10, 7), (11, None), (12, 0.2), (13, 1), (15, 0.2))
    read(3.0, (10, None), (15, None))

    found = pulled_weeks(
        log,
        season=2026,
        positions={player: RECEIVER for player in range(10, 16)},
        weeks=[4],
        rules=CATCHES,
    )

    # Withdrawn, or cut to a token, but not merely cut, and never where the
    # history holds nothing from before the pull. A token withdrawn later keeps
    # the figure before the token.
    assert found == {
        (10, 4): PulledWeek(7.0, {53: 7.0}, 3.0),
        (11, 4): PulledWeek(5.0, {53: 5.0}, 2.0),
        (12, 4): PulledWeek(4.0, {53: 4.0}, 2.0),
        (15, 4): PulledWeek(12.0, {53: 12.0}, 2.0),
    }
