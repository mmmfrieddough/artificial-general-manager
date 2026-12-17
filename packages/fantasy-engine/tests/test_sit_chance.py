"""A chance read off the wrong row of the table holds a player out of the
week's lineup who should count, or counts one who should be held out, and the
lineup beside him looks measured."""

from typing import Any

import pytest
from fantasy_engine.position import Position
from fantasy_engine.sit_chance import PracticeLine, sit_chance

BEFORE_PASS = {
    "reset_done": False,
    "first_report_out": False,
    "final_report_out": False,
}
BEFORE_FIRST_REPORT = {
    "reset_done": True,
    "first_report_out": False,
    "final_report_out": False,
}
MIDWEEK = {"reset_done": True, "first_report_out": True, "final_report_out": False}
AFTER_REPORT = {"reset_done": True, "first_report_out": True, "final_report_out": True}

LIMITED = PracticeLine("limited", illness=False)
FULL = PracticeLine("full", illness=False)
SAT_OUT = PracticeLine("did_not_participate", illness=False)
SAT_OUT_ILL = PracticeLine("did_not_participate", illness=True)


def chance(
    designation: str | None,
    moment: dict[str, bool],
    *,
    position: Position = Position.RB,
    missed: bool = False,
    after_bye: bool = False,
    line_withdrawn: bool = False,
    practice: PracticeLine | None = None,
) -> float | None:
    return sit_chance(
        designation,
        position=position,
        missed_last_game=missed,
        after_bye=after_bye,
        line_withdrawn=line_withdrawn,
        practice=practice,
        **moment,
    )


@pytest.mark.parametrize(
    ("designation", "moment", "evidence", "expected"),
    [
        # ESPN's Out from last week, before its Tuesday pass, is that week's.
        ("OUT", BEFORE_PASS, {"missed": True}, 0.33),
        ("OUT", BEFORE_FIRST_REPORT, {"missed": True}, 0.9),
        ("OUT", MIDWEEK, {"line_withdrawn": True}, 0.98),
        ("OUT", AFTER_REPORT, {}, None),
        # A game early in the week has its final report before ESPN's pass.
        ("OUT", {**AFTER_REPORT, "reset_done": False}, {"missed": True}, None),
        ("DOUBTFUL", MIDWEEK, {}, 0.75),
        ("DOUBTFUL", MIDWEEK, {"line_withdrawn": True}, 0.89),
        ("DOUBTFUL", AFTER_REPORT, {"position": Position.QB}, 0.98),
        ("QUESTIONABLE", BEFORE_FIRST_REPORT, {"missed": True}, 0.33),
        ("QUESTIONABLE", MIDWEEK, {"missed": True, "after_bye": True}, 0.2),
        ("QUESTIONABLE", MIDWEEK, {"missed": True, "position": Position.K}, 0.44),
        # Before the first practice report, a Questionable tag on a player who
        # played is one ESPN set for an injury in that game.
        ("QUESTIONABLE", BEFORE_FIRST_REPORT, {}, 0.4),
        ("QUESTIONABLE", MIDWEEK, {}, 0.18),
        ("QUESTIONABLE", MIDWEEK, {"position": Position.QB}, 0.18),
        ("QUESTIONABLE", MIDWEEK, {"line_withdrawn": True}, 0.76),
        (
            "QUESTIONABLE",
            AFTER_REPORT,
            {"line_withdrawn": True, "practice": FULL},
            0.76,
        ),
        ("QUESTIONABLE", AFTER_REPORT, {"practice": LIMITED}, 0.16),
        ("QUESTIONABLE", AFTER_REPORT, {"practice": SAT_OUT}, 0.5),
        ("QUESTIONABLE", AFTER_REPORT, {"practice": SAT_OUT_ILL}, 0.18),
        ("QUESTIONABLE", AFTER_REPORT, {"practice": SAT_OUT_ILL, "missed": True}, 0.75),
        ("QUESTIONABLE", AFTER_REPORT, {"practice": FULL, "missed": True}, 0.13),
        # With the practice line in hand, a bye adds nothing measurable.
        (
            "QUESTIONABLE",
            AFTER_REPORT,
            {"practice": LIMITED, "missed": True, "after_bye": True},
            0.36,
        ),
        ("QUESTIONABLE", AFTER_REPORT, {}, 0.21),
        ("QUESTIONABLE", AFTER_REPORT, {"missed": True}, 0.34),
        ("QUESTIONABLE", AFTER_REPORT, {"position": Position.QB}, 0.37),
        ("QUESTIONABLE", AFTER_REPORT, {"position": Position.QB, "missed": True}, 0.61),
        ("QUESTIONABLE", AFTER_REPORT, {"position": Position.K}, 0.28),
        ("QUESTIONABLE", AFTER_REPORT, {"position": Position.K, "missed": True}, 0.59),
        (
            "QUESTIONABLE",
            AFTER_REPORT,
            {"practice": FULL, "position": Position.QB},
            0.05,
        ),
        (
            "QUESTIONABLE",
            AFTER_REPORT,
            {"practice": LIMITED, "position": Position.QB, "missed": True},
            0.67,
        ),
        (
            "QUESTIONABLE",
            AFTER_REPORT,
            {"practice": SAT_OUT, "position": Position.K},
            0.69,
        ),
        (
            "QUESTIONABLE",
            AFTER_REPORT,
            {"practice": FULL, "position": Position.K, "missed": True},
            0.59,
        ),
        ("ACTIVE", MIDWEEK, {"missed": True}, 0.04),
        (None, AFTER_REPORT, {"missed": True}, 0.04),
        (None, AFTER_REPORT, {"missed": True, "position": Position.QB}, 0.22),
        ("ACTIVE", MIDWEEK, {"missed": True, "line_withdrawn": True}, 0.98),
        ("ACTIVE", MIDWEEK, {"line_withdrawn": True}, None),
        ("INJURY_RESERVE", MIDWEEK, {}, None),
    ],
)
def test_each_designation_reads_its_own_rate(
    designation: str | None,
    moment: dict[str, bool],
    evidence: dict[str, Any],
    expected: float | None,
) -> None:
    found = chance(designation, moment, **evidence)

    assert found == (None if expected is None else pytest.approx(expected))
