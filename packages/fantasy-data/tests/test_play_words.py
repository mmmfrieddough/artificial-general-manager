"""The wording is all a reader gets of a play, so one put wrong tells of a play that
never happened."""

from typing import Any

import pytest
from fantasy_data.play_words import describe


def play(kind: str, text: str, yards: int = 0) -> dict[str, Any]:
    return {"type": {"id": kind}, "text": text, "statYardage": yards}


@pytest.mark.parametrize(
    ("kind", "text", "said"),
    [
        (
            "5",
            "(No Huddle, Shotgun) A.Back up the middle to BLT 9 for 1 yard (C.Foe).",
            "A.Back runs 1 yard",
        ),
        ("5", "A.Back left end to X 4 for no gain.", "A.Back stopped for no gain"),
        (
            "24",
            "B.Arm pass short left to C.Hand to X 30 for -3 yards (C.Foe).",
            "B.Arm to C.Hand, loses 3",
        ),
        (
            "3",
            "B.Arm pass incomplete deep right to C.Hand.",
            "B.Arm incomplete to C.Hand",
        ),
        (
            "7",
            "(Shotgun) B.Arm sacked at X 20 for -7 yards (C.Foe).",
            "B.Arm sacked, loses 7",
        ),
        (
            "26",
            "B.Arm pass deep left intended for C.Hand INTERCEPTED by D.Foe at X 5.",
            "B.Arm intercepted by D.Foe",
        ),
        (
            "67",
            (
                "B.Arm pass short right to C.Hand for 9 yards, TOUCHDOWN. TWO-POINT"
                " CONVERSION ATTEMPT. B.Arm pass is incomplete. ATTEMPT FAILS."
            ),
            "C.Hand 9-yard touchdown catch from B.Arm, two-point try fails",
        ),
        (
            "68",
            "A.Back right tackle for 18 yards, TOUCHDOWN. K.Foot extra point is GOOD.",
            "A.Back 18-yard touchdown run",
        ),
        # The side that lost the ball did not score.
        (
            "39",
            (
                "A.Back up the middle to CLV 45 for 5 yards (J.Foe). FUMBLES (J.Foe),"
                " RECOVERED by CLV-D.Foe at CLV 47. D.Foe for 53 yards, TOUCHDOWN."
            ),
            "A.Back runs 5 yards, fumble returned for a touchdown by D.Foe",
        ),
        (
            "29",
            (
                "A.Back right end to X 3 for 3 yards. FUMBLES (J.Foe), RECOVERED by"
                " BLT-K.Foe at X 3."
            ),
            "A.Back runs 3 yards, fumble recovered by BAL",
        ),
        # Nor did one whose score was taken back.
        (
            "8",
            (
                "B.Arm pass short middle to C.Hand for 6 yards, TOUCHDOWN NULLIFIED by"
                " Penalty. PENALTY on LV-C.Foe, Offensive Holding, 10 yards, enforced at"
                " X 6 - No Play."
            ),
            "C.Hand touchdown called back, LV penalty",
        ),
        (
            "3",
            (
                "B.Arm pass deep left to C.Hand for 18 yards, TOUCHDOWN. The Replay"
                " Official reviewed the ruling, and the play was REVERSED. B.Arm pass"
                " incomplete deep left to C.Hand."
            ),
            "B.Arm incomplete to C.Hand",
        ),
        (
            "8",
            (
                "E.Big reported in as eligible.  PENALTY on DAL-T.Foe, False Start, 5"
                " yards, enforced at X 1 - No Play."
            ),
            "DAL penalty: false start, 5 yards",
        ),
        (
            "59",
            "K.Foot 53 yard field goal is GOOD, Center-A.B.",
            "K.Foot makes a 53-yard field goal",
        ),
        (
            "60",
            "K.Foot 53 yard field goal is No Good, Wide Left.",
            "K.Foot misses a 53-yard field goal",
        ),
        (
            "52",
            "P.Foot punts 44 yards to X 9, fair catch by C.Hand.",
            "P.Foot punts 44 yards",
        ),
        (
            "53",
            "K.Foot kicks 65 yards from X 35 to Y 0. C.Hand to Y 23 for 23 yards.",
            "C.Hand returns the kickoff 23 yards",
        ),
        (
            "34",
            "P.Foot punts 58 yards to X 12, Center-A.B. C.Hand for 88 yards, TOUCHDOWN.",
            "C.Hand returns the punt for a touchdown",
        ),
        (
            "24",
            "B.Arm pass short left to A.St. Brown to X 30 for 9 yards (C.Foe).",
            "B.Arm to A.St. Brown, 9 yards",
        ),
        (
            "99",
            "Something else happened (oddly). Then more.",
            "Something else happened",
        ),
    ],
)
def test_a_play_in_plain_words(kind: str, text: str, said: str) -> None:
    assert describe(play(kind, text)) == said
