"""A chance read off the wrong row of the table holds a player out of the
week's lineup who should count, or counts one who should be held out, and the
lineup beside him looks measured."""

from typing import Any

import pytest
from fantasy_engine.position import Position
from fantasy_engine.sit_chance import (
    Injury,
    PracticeLine,
    Tagged,
    reserve_sit_chance,
    sit_chance,
)

LIMITED = PracticeLine("limited", illness=False)
FULL = PracticeLine("full", illness=False)
SAT_OUT = PracticeLine("did_not_participate", illness=False)
SAT_OUT_ILL = PracticeLine("did_not_participate", illness=True)


def chance(
    designation: str | None,
    *,
    position: Position = Position.RB,
    missed: bool = False,
    after_bye: bool = False,
    line_withdrawn: bool = False,
    tagged: Tagged = Tagged.BY_LAST_GAME,
    practice: PracticeLine | None = None,
    injury: Injury | None = None,
    final_report: bool = False,
    kickoff_near: bool = False,
    active: bool | None = None,
) -> float | None:
    return sit_chance(
        designation,
        position=position,
        missed_last_game=missed,
        after_bye=after_bye,
        line_withdrawn=line_withdrawn,
        tagged=tagged,
        practice=practice,
        injury=injury,
        final_report=final_report,
        kickoff_near=kickoff_near,
        active=active,
    )


@pytest.mark.parametrize(
    ("designation", "evidence", "expected"),
    [
        # The Out from the game he missed reads as a Questionable who missed it
        # until ESPN moves it; one ESPN keeps loses its line.
        ("OUT", {"missed": True}, 0.33),
        ("OUT", {"missed": True, "line_withdrawn": True}, 0.98),
        ("OUT", {"missed": True, "tagged": Tagged.AFTER_LAST_GAME}, 0.9),
        ("OUT", {"tagged": Tagged.AFTER_LAST_GAME}, 0.9),
        # Nothing says when ESPN set it: the rate over every age.
        ("OUT", {"missed": True, "tagged": Tagged.UNKNOWN}, 0.42),
        ("OUT", {"tagged": Tagged.UNKNOWN}, 0.9),
        ("OUT", {"missed": True, "final_report": True}, 1.0),
        ("DOUBTFUL", {}, 0.98),
        ("DOUBTFUL", {"line_withdrawn": True}, 0.98),
        ("DOUBTFUL", {"final_report": True, "position": Position.QB}, 0.98),
        ("QUESTIONABLE", {"missed": True}, 0.33),
        ("QUESTIONABLE", {"missed": True, "after_bye": True}, 0.2),
        ("QUESTIONABLE", {"missed": True, "position": Position.K}, 0.44),
        # A tag from the game sits far more often than one from the practice
        # report, which lists everyone held back in practice.
        ("QUESTIONABLE", {}, 0.38),
        ("QUESTIONABLE", {"tagged": Tagged.AFTER_LAST_GAME}, 0.38),
        ("QUESTIONABLE", {"tagged": Tagged.FROM_PRACTICE_REPORT}, 0.14),
        ("QUESTIONABLE", {"tagged": Tagged.UNKNOWN}, 0.2),
        ("QUESTIONABLE", {"tagged": Tagged.UNKNOWN, "missed": True}, 0.33),
        (
            "QUESTIONABLE",
            {"tagged": Tagged.FROM_PRACTICE_REPORT, "position": Position.QB},
            0.14,
        ),
        ("QUESTIONABLE", {"line_withdrawn": True}, 0.76),
        (
            "QUESTIONABLE",
            {"line_withdrawn": True, "practice": FULL, "final_report": True},
            0.76,
        ),
        (
            "QUESTIONABLE",
            {"practice": LIMITED, "final_report": True, "tagged": Tagged.UNKNOWN},
            0.16,
        ),
        (
            "QUESTIONABLE",
            {"practice": SAT_OUT, "final_report": True, "tagged": Tagged.UNKNOWN},
            0.5,
        ),
        # After playing his last game, the same line reads by whether ESPN
        # tagged him from that game or from the practice report.
        ("QUESTIONABLE", {"practice": SAT_OUT, "final_report": True}, 0.8),
        ("QUESTIONABLE", {"practice": LIMITED, "final_report": True}, 0.27),
        ("QUESTIONABLE", {"practice": FULL, "final_report": True}, 0.12),
        (
            "QUESTIONABLE",
            {
                "practice": SAT_OUT,
                "final_report": True,
                "tagged": Tagged.FROM_PRACTICE_REPORT,
            },
            0.25,
        ),
        (
            "QUESTIONABLE",
            {"final_report": True, "tagged": Tagged.FROM_PRACTICE_REPORT},
            0.1,
        ),
        # A quarterback's line, and anyone's after a missed game, reads alike
        # whenever ESPN set the tag.
        (
            "QUESTIONABLE",
            {"practice": LIMITED, "position": Position.QB, "final_report": True},
            0.44,
        ),
        (
            "QUESTIONABLE",
            {"practice": LIMITED, "missed": True, "final_report": True},
            0.36,
        ),
        ("QUESTIONABLE", {"practice": SAT_OUT_ILL, "final_report": True}, 0.18),
        (
            "QUESTIONABLE",
            {"practice": SAT_OUT_ILL, "missed": True, "final_report": True},
            0.75,
        ),
        (
            "QUESTIONABLE",
            {"practice": FULL, "missed": True, "final_report": True},
            0.13,
        ),
        # With the practice line in hand, a bye adds nothing measurable.
        (
            "QUESTIONABLE",
            {
                "practice": LIMITED,
                "missed": True,
                "after_bye": True,
                "final_report": True,
            },
            0.36,
        ),
        ("QUESTIONABLE", {"final_report": True, "tagged": Tagged.UNKNOWN}, 0.21),
        ("QUESTIONABLE", {"missed": True, "final_report": True}, 0.34),
        (
            "QUESTIONABLE",
            {"missed": True, "after_bye": True, "final_report": True},
            0.21,
        ),
        (
            "QUESTIONABLE",
            {
                "missed": True,
                "after_bye": True,
                "final_report": True,
                "position": Position.QB,
            },
            0.61,
        ),
        ("QUESTIONABLE", {"position": Position.QB, "final_report": True}, 0.37),
        (
            "QUESTIONABLE",
            {"position": Position.QB, "missed": True, "final_report": True},
            0.61,
        ),
        ("QUESTIONABLE", {"position": Position.K, "final_report": True}, 0.28),
        (
            "QUESTIONABLE",
            {"position": Position.K, "missed": True, "final_report": True},
            0.59,
        ),
        (
            "QUESTIONABLE",
            {"practice": FULL, "position": Position.QB, "final_report": True},
            0.05,
        ),
        (
            "QUESTIONABLE",
            {
                "practice": LIMITED,
                "position": Position.QB,
                "missed": True,
                "final_report": True,
            },
            0.67,
        ),
        (
            "QUESTIONABLE",
            {"practice": SAT_OUT, "position": Position.K, "final_report": True},
            0.69,
        ),
        (
            "QUESTIONABLE",
            {
                "practice": FULL,
                "position": Position.K,
                "missed": True,
                "final_report": True,
            },
            0.59,
        ),
        # Within four hours of kickoff, the odds he sits fall.
        (
            "QUESTIONABLE",
            {
                "practice": LIMITED,
                "final_report": True,
                "kickoff_near": True,
                "tagged": Tagged.UNKNOWN,
            },
            0.16 * 0.55 / (0.84 + 0.16 * 0.55),
        ),
        (
            "QUESTIONABLE",
            {
                "missed": True,
                "practice": SAT_OUT,
                "final_report": True,
                "kickoff_near": True,
            },
            0.75 * 0.55 / (0.25 + 0.75 * 0.55),
        ),
        # The inactive list settles it.
        ("QUESTIONABLE", {"active": False, "final_report": True}, 1.0),
        ("DOUBTFUL", {"active": False}, 1.0),
        (
            "QUESTIONABLE",
            {"active": True, "practice": SAT_OUT, "final_report": True},
            0.01,
        ),
        (
            "QUESTIONABLE",
            {"active": True, "position": Position.QB, "final_report": True},
            0.1,
        ),
        (
            "QUESTIONABLE",
            {"active": True, "position": Position.K, "final_report": True},
            0.02,
        ),
        (
            "QUESTIONABLE",
            {
                "active": True,
                "position": Position.QB,
                "practice": FULL,
                "final_report": True,
            },
            0.05,
        ),
        ("DOUBTFUL", {"active": True, "final_report": True}, 0.01),
        ("OUT", {"active": True, "tagged": Tagged.AFTER_LAST_GAME}, 0.9),
        ("INJURY_RESERVE", {"active": True}, None),
        ("QUESTIONABLE", {"active": True, "line_withdrawn": True}, 0.01),
        (None, {"active": True, "missed": True}, 0.01),
        (None, {"active": True}, None),
        ("ACTIVE", {"missed": True}, 0.04),
        (None, {"missed": True, "final_report": True}, 0.04),
        (None, {"missed": True, "position": Position.QB, "final_report": True}, 0.22),
        ("ACTIVE", {"missed": True, "line_withdrawn": True}, 0.98),
        ("ACTIVE", {"line_withdrawn": True}, None),
        ("INJURY_RESERVE", {}, None),
        # Before the final report, after playing his last game, his latest
        # midweek line reads by whether ESPN tagged him from that game.
        ("QUESTIONABLE", {"practice": SAT_OUT}, 0.75),
        ("QUESTIONABLE", {"practice": LIMITED, "tagged": Tagged.AFTER_LAST_GAME}, 0.21),
        (
            "QUESTIONABLE",
            {"practice": SAT_OUT, "tagged": Tagged.FROM_PRACTICE_REPORT},
            0.3,
        ),
        (
            "QUESTIONABLE",
            {"practice": LIMITED, "tagged": Tagged.FROM_PRACTICE_REPORT},
            0.05,
        ),
        ("QUESTIONABLE", {"practice": SAT_OUT, "tagged": Tagged.UNKNOWN}, 0.5),
        ("QUESTIONABLE", {"practice": FULL}, 0.02),
        # After a missed game the line stands over the tag's timing and a bye.
        ("QUESTIONABLE", {"missed": True, "practice": SAT_OUT}, 0.94),
        (
            "QUESTIONABLE",
            {"missed": True, "after_bye": True, "practice": LIMITED},
            0.31,
        ),
        ("QUESTIONABLE", {"position": Position.QB, "practice": SAT_OUT}, 0.75),
        (
            "QUESTIONABLE",
            {
                "position": Position.QB,
                "practice": SAT_OUT,
                "tagged": Tagged.FROM_PRACTICE_REPORT,
            },
            0.3,
        ),
        ("QUESTIONABLE", {"position": Position.QB, "practice": LIMITED}, 0.22),
        # A quarterback who missed his last game and is limited sits about half
        # the time, far less than one who is not practicing.
        (
            "QUESTIONABLE",
            {"position": Position.QB, "missed": True, "practice": LIMITED},
            0.5,
        ),
        (
            "QUESTIONABLE",
            {"position": Position.QB, "missed": True, "practice": SAT_OUT},
            0.95,
        ),
        # A kicker keeps the figure his tag gives.
        (
            "QUESTIONABLE",
            {"position": Position.K, "missed": True, "practice": FULL},
            0.44,
        ),
        ("OUT", {"missed": True, "practice": SAT_OUT}, 0.94),
        ("OUT", {"missed": True, "tagged": Tagged.UNKNOWN, "practice": LIMITED}, 0.31),
        (
            "OUT",
            {"missed": True, "tagged": Tagged.AFTER_LAST_GAME, "practice": FULL},
            0.9,
        ),
        # An Out read as a Questionable is capped by the active list like one.
        ("OUT", {"missed": True, "practice": SAT_OUT, "active": True}, 0.01),
    ],
)
def test_each_designation_reads_its_own_rate(
    designation: str | None, evidence: dict[str, Any], expected: float | None
) -> None:
    found = chance(designation, **evidence)

    assert found == (None if expected is None else pytest.approx(expected))


@pytest.mark.parametrize(
    ("evidence", "expected"),
    [
        ({}, 0.38),
        ({"injury": Injury.CONCUSSION}, 0.65),
        ({"injury": Injury.HAMSTRING}, 0.68),
        ({"injury": Injury.ILLNESS}, 0.11),
        ({"practice": SAT_OUT}, 0.72),
        ({"practice": SAT_OUT, "injury": Injury.CONCUSSION}, 0.89),
        ({"practice": LIMITED, "injury": Injury.CONCUSSION}, 0.31),
        ({"practice": LIMITED, "injury": Injury.HAMSTRING}, 0.34),
        ({"practice": LIMITED, "position": Position.QB}, 0.30),
        ({"practice": SAT_OUT, "position": Position.QB}, 0.72),
        (
            {
                "practice": SAT_OUT,
                "injury": Injury.ILLNESS,
                "tagged": Tagged.FROM_PRACTICE_REPORT,
            },
            0.08,
        ),
    ],
)
def test_before_the_final_report_the_injury_moves_the_chance(
    evidence: dict[str, Any], expected: float
) -> None:
    known: dict[str, Any] = {"injury": Injury.OTHER} | evidence

    assert chance("QUESTIONABLE", **known) == pytest.approx(expected, abs=0.005)


@pytest.mark.parametrize(
    "evidence",
    [
        {"missed": True},
        {"final_report": True, "practice": LIMITED},
        {"line_withdrawn": True},
        {"position": Position.K},
    ],
)
def test_the_injury_moves_nothing_where_it_was_not_found_to(
    evidence: dict[str, Any],
) -> None:
    assert chance("QUESTIONABLE", injury=Injury.HAMSTRING, **evidence) == chance(
        "QUESTIONABLE", **evidence
    )


@pytest.mark.parametrize(
    ("designation", "practice", "deadline_passed", "expected"),
    [
        (None, None, False, 1.0),
        (None, SAT_OUT, False, 1.0),
        (None, LIMITED, False, 0.5),
        (None, FULL, False, 0.32),
        ("QUESTIONABLE", LIMITED, False, 0.23),
        ("QUESTIONABLE", SAT_OUT, False, 0.23),
        ("DOUBTFUL", LIMITED, False, 0.98),
        ("OUT", FULL, False, 1.0),
        ("QUESTIONABLE", FULL, True, 0.98),
        (None, FULL, True, 0.98),
        (None, None, True, 1.0),
    ],
)
def test_a_player_on_injured_reserve(
    designation: str | None,
    practice: PracticeLine | None,
    deadline_passed: bool,
    expected: float,
) -> None:
    assert (
        reserve_sit_chance(
            designation,
            practice=practice,
            deadline_passed=deadline_passed,
        )
        == expected
    )
