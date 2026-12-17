"""The chance a player sits this week's game, from what is known of him now.

The figures after a game's final injury report are the share of regulars who
sat in the official reports of 2017 to 2024, by designation, last practice,
and position. Those before it for a Questionable tag or a missed game are the share
who sat in 2026 at the tag ESPN showed, among players ESPN still projected,
with a bye and a kicker's missed game read from the official reports. Those for
Out and Doubtful are rough estimates, which the few such cases in 2026 did not
contradict. A line ESPN has withdrawn is evidence of its own, read from 2026.
"""

from dataclasses import dataclass
from typing import Literal

from .position import Position

type Participation = Literal["full", "limited", "did_not_participate"]


@dataclass(frozen=True, slots=True)
class PracticeLine:
    """His last practice on the week's final injury report."""

    participation: Participation
    illness: bool
    """The report gives illness as the reason."""


CEILING = 0.98
"""Short of certain, which is a player ruled out rather than one in doubt."""

QUESTIONABLE_WITHDRAWN = 0.76
DOUBTFUL_WITHDRAWN = 0.89

ILLNESS = 0.18
"""A Questionable player kept out of practice by illness after playing his last
game sits far less often than one kept out by an injury. Too few who missed the
game were ill to tell apart from the rest."""

_AFTER_REPORT: dict[tuple[Position | None, bool], dict[Participation | None, float]] = {
    (None, False): {
        "did_not_participate": 0.5,
        "limited": 0.16,
        "full": 0.05,
        None: 0.21,
    },
    (None, True): {
        "did_not_participate": 0.75,
        "limited": 0.36,
        "full": 0.13,
        None: 0.34,
    },
    # A quarterback who practiced fully after playing sat in none of 22 weeks,
    # and one who missed both the game and practice is too rare to measure:
    # each takes everyone else's figure, which so few cannot tell apart.
    (Position.QB, False): {
        "did_not_participate": 0.6,
        "limited": 0.44,
        "full": 0.05,
        None: 0.37,
    },
    (Position.QB, True): {
        "did_not_participate": 0.75,
        "limited": 0.67,
        "full": 0.33,
        None: 0.61,
    },
    (Position.K, False): {
        "did_not_participate": 0.69,
        "limited": 0.17,
        "full": 0.17,
        None: 0.28,
    },
    # Too few kickers miss a game to split them by practice.
    (Position.K, True): {
        "did_not_participate": 0.59,
        "limited": 0.59,
        "full": 0.59,
        None: 0.59,
    },
}
"""A Questionable player's chance once the final report is out, by position (a
quarterback, a kicker, or anyone else), whether he missed his last game, and
his last practice, or nothing where no practice is known. A missed practice is
one for any reason but illness."""


def sit_chance(
    designation: str | None,
    *,
    position: Position | None,
    missed_last_game: bool,
    after_bye: bool,
    line_withdrawn: bool,
    practice: PracticeLine | None,
    reset_done: bool,
    first_report_out: bool,
    final_report_out: bool,
) -> float | None:
    """The chance he sits, or nothing where he is not in doubt: undesignated
    after playing his club's last game, or ruled out by the final report.

    `designation` is ESPN's and `position` his own. `missed_last_game` says his
    club played its last game without him, and `after_bye` that his club has
    had a bye since. `line_withdrawn` says ESPN projects nothing for him this
    week. `practice` is his last practice on the final report, where it is out
    and lists him. `reset_done` says ESPN has made its Tuesday pass, which
    turns last week's Out into Questionable; before it, and before the final
    report, an Out on a player who missed last week's game is that week's. `first_report_out` says the week's
    first practice report is published, which is when ESPN tags most of the
    week's Questionable players, and `final_report_out` that the final one is.
    """
    if (
        designation == "OUT"
        and missed_last_game
        and not reset_done
        and not final_report_out
    ):
        designation = "QUESTIONABLE"
    if designation == "OUT":
        if final_report_out:
            return None
        return CEILING if line_withdrawn else 0.9
    if designation == "DOUBTFUL":
        if final_report_out:
            return CEILING
        return DOUBTFUL_WITHDRAWN if line_withdrawn else 0.75
    if designation == "QUESTIONABLE":
        if line_withdrawn:
            return QUESTIONABLE_WITHDRAWN
        if final_report_out:
            if practice is None:
                participation = None
            elif (
                practice.participation == "did_not_participate"
                and practice.illness
                and not missed_last_game
            ):
                return ILLNESS
            else:
                participation = practice.participation
            group = position if position in (Position.QB, Position.K) else None
            return _AFTER_REPORT[group, missed_last_game][participation]
        if missed_last_game:
            if position is Position.K:
                return 0.44
            return 0.2 if after_bye else 0.33
        return 0.18 if first_report_out else 0.4
    if designation in (None, "ACTIVE", "NORMAL") and missed_last_game:
        if line_withdrawn:
            return CEILING
        return 0.22 if final_report_out and position is Position.QB else 0.04
    return None
