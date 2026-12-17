"""A chance read off the wrong row of the table holds a player out of the
week's lineup who should count, or counts one who should be held out, and the
lineup beside him looks measured."""

import pytest
from fantasy_engine.sit_chance import sit_chance


@pytest.mark.parametrize(
    ("designation", "missed", "quarterback", "first", "report", "reset", "chance"),
    [
        # ESPN's Out from last week, before its Tuesday pass, is that week's.
        ("OUT", True, False, False, False, False, 0.33),
        ("OUT", True, False, False, False, True, 0.9),
        ("OUT", False, False, True, True, True, None),
        ("DOUBTFUL", False, False, False, False, True, 0.75),
        ("DOUBTFUL", False, True, True, True, True, 0.98),
        ("QUESTIONABLE", True, False, False, False, True, 0.33),
        ("QUESTIONABLE", True, False, True, False, True, 0.33),
        ("QUESTIONABLE", True, False, True, True, True, 0.35),
        # Before the first practice report, a Questionable tag on a player who
        # played is one ESPN set for an injury in that game.
        ("QUESTIONABLE", False, False, False, False, True, 0.4),
        ("QUESTIONABLE", False, False, True, False, True, 0.18),
        ("QUESTIONABLE", False, False, True, True, True, 0.15),
        ("QUESTIONABLE", False, True, True, False, True, 0.18),
        ("QUESTIONABLE", False, True, True, True, True, 0.35),
        ("ACTIVE", True, False, False, False, True, 0.04),
        (None, True, False, True, True, True, 0.04),
        ("ACTIVE", False, False, False, False, True, None),
        ("INJURY_RESERVE", False, False, False, False, True, None),
    ],
)
def test_each_designation_reads_its_own_rate(
    designation: str | None,
    missed: bool,
    quarterback: bool,
    first: bool,
    report: bool,
    reset: bool,
    chance: float | None,
) -> None:
    found = sit_chance(
        designation,
        missed_last_game=missed,
        quarterback=quarterback,
        first_report_out=first,
        final_report_out=report,
        reset_done=reset,
    )

    assert found == (None if chance is None else pytest.approx(chance))
