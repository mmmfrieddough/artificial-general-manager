"""The chance a player sits this week's game, from what is known of him now.

The figures once his club's final injury report is in are the share of regulars
who sat in the official reports of 2017 to 2024, by designation, last practice,
and position. Those before it for a Questionable tag or a missed game are the
share who sat in 2026 at the tag ESPN showed, by when ESPN set it, among players
ESPN still projected, with a bye and a kicker's missed game read from the
official reports. Where his club's midweek practice report lists him, his latest
line there is read too, and for one who played his last game a practice line
reads by whether ESPN tagged him from that game, before the final report and
after it. Those come from the web archive's captures of NFL.com's reports, 2019
to 2025, and of ESPN's injury listings, 2016 to 2024, which also give Doubtful
and what the injury itself adds before the final report.
The figure for an Out is a rough estimate, which the few such cases in 2026 did
not contradict. A line ESPN has withdrawn is evidence of its own, read from
2026. On game day the inactive list settles it, and the fall in the last hours
before kickoff is read from 2026. One still on injured reserve whose club has
him practicing is read from the official reports of 2020 to 2025 together with
ESPN's tags in 2026.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Literal

from .position import Position

type Participation = Literal["full", "limited", "did_not_participate"]


@dataclass(frozen=True, slots=True)
class PracticeLine:
    """His latest practice on his club's injury report for the week."""

    participation: Participation
    illness: bool
    """The report gives illness as the reason."""


class Tagged(Enum):
    """When ESPN tagged him, against his last game and his club's first practice
    report of the week."""

    BY_LAST_GAME = "by_last_game"
    """On or before the day of his last game."""
    AFTER_LAST_GAME = "after_last_game"
    """Since that day, before his club's first practice report of the week: an
    injury from the game, most often."""
    FROM_PRACTICE_REPORT = "from_practice_report"
    """At or after that report, which lists everyone held back in practice."""
    UNKNOWN = "unknown"
    """Nothing says when: he already carried it when the recorder first saw
    him, or nothing is recorded."""


class Injury(Enum):
    """What is wrong with him, as far as it changes how often he sits."""

    CONCUSSION = "concussion"
    """He has a protocol to clear, whatever he does in practice."""
    HAMSTRING = "hamstring"
    """Clubs rest one, since playing on it risks a longer absence."""
    ILLNESS = "illness"
    """Most often over by the game."""
    OTHER = "other"


CEILING = 0.98
"""Short of certain, which is a player ruled out rather than one in doubt."""

QUESTIONABLE_WITHDRAWN = 0.76

ACTIVE: dict[Position | None, float] = {Position.QB: 0.1, Position.K: 0.02, None: 0.01}
"""The highest chance he sits once his game's inactive list is out and he is not
on it: a quarterback left active is now and then the backup who does not play."""

LAST_HOURS = 0.55
"""What the odds he sits are multiplied by within four hours of kickoff, for a
Questionable player whose line ESPN still lists after his club's final report:
by then the game-day news has moved about half of those who will sit off the
tag or the line, and almost none of those who will play."""

ILLNESS = 0.18
"""A Questionable player kept out of practice by illness after playing his last
game sits far less often than one kept out by an injury. Too few who missed the
game were ill to tell apart from the rest."""

_AFTER_REPORT: dict[tuple[Position | None, bool], dict[Participation | None, float]] = {
    (None, True): {
        "did_not_participate": 0.75,
        "limited": 0.36,
        "full": 0.13,
        None: 0.34,
    },
    # A quarterback who practiced fully after playing sat in none of 22 weeks,
    # and one who missed both the game and practice is too rare to measure:
    # each takes everyone else's figure, being too few to tell apart from it.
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
"""A Questionable player's chance once the final report is in, by position (a
quarterback, a kicker, or anyone else), whether he missed his last game, and
his last practice, or nothing where no practice is known."""

_FROM_GAME: dict[Tagged, bool | None] = {
    Tagged.BY_LAST_GAME: True,
    Tagged.AFTER_LAST_GAME: True,
    Tagged.FROM_PRACTICE_REPORT: False,
    Tagged.UNKNOWN: None,
}
"""Whether ESPN tagged him from his last game, before his club's first practice
report of the week, or from that report on, or nothing where nothing says. One
tagged from a game he played was hurt in it or came out of it sore, and sits far
more often at the same practice line than one the practice report added."""

_AFTER_REPORT_PLAYED: dict[bool | None, dict[Participation | None, float]] = {
    True: {"did_not_participate": 0.8, "limited": 0.27, "full": 0.12, None: 0.36},
    False: {"did_not_participate": 0.25, "limited": 0.1, "full": 0.03, None: 0.1},
    None: {"did_not_participate": 0.5, "limited": 0.16, "full": 0.05, None: 0.21},
}
"""A Questionable player's chance once the final report is in, for anyone but a
quarterback or a kicker who played his last game, by whether ESPN tagged him
from that game and his last practice."""

_TAG_ALONE: dict[bool | None, float] = {True: 0.38, False: 0.14, None: 0.2}
"""A Questionable player's chance before the final report after playing his last
game, where no practice line is known, by whether ESPN tagged him from it. His
injury, where it is known, moves this by `_INJURY_ODDS`."""

_MIDWEEK_PLAYED: dict[bool | None, dict[Participation, float]] = {
    True: {"did_not_participate": 0.75, "limited": 0.21, "full": 0.02},
    False: {"did_not_participate": 0.3, "limited": 0.05, "full": 0.02},
    None: {"did_not_participate": 0.5, "limited": 0.08, "full": 0.02},
}
"""A Questionable player's chance before the final report after playing his last
game, where his injury is not known, by whether ESPN tagged him from that game
and his latest line on his club's midweek practice reports."""

_MIDWEEK_QB_LIMITED = 0.22
"""The same for a quarterback limited in practice, the one line at which a
quarterback sits more often than anyone else."""

_HURT: dict[bool | None, dict[Participation, float]] = {
    True: {"did_not_participate": 0.72, "limited": 0.13, "full": 0.02},
    False: {"did_not_participate": 0.31, "limited": 0.045, "full": 0.02},
    None: {"did_not_participate": 0.41, "limited": 0.05, "full": 0.02},
}
"""A Questionable player's chance before the final report after playing his last
game, where his injury is known and is none of those `_INJURY_ODDS` moves, by
whether ESPN tagged him from that game and his latest midweek line."""

_HURT_QB_LIMITED: dict[bool | None, float] = {True: 0.3, False: 0.12, None: 0.13}
"""The same for a quarterback limited in practice."""

_INJURY_ODDS = {
    Injury.CONCUSSION: 3.0,
    Injury.HAMSTRING: 3.5,
    Injury.ILLNESS: 0.2,
    Injury.OTHER: 1.0,
}
"""What the injury multiplies the odds he sits by, whether or not a practice
line is known."""


def _scaled(chance: float, odds: float) -> float:
    """The chance with its odds multiplied by `odds`."""
    scaled = chance / (1 - chance) * odds
    return scaled / (1 + scaled)


_MIDWEEK_MISSED: dict[Position | None, dict[Participation, float]] = {
    None: {"did_not_participate": 0.94, "limited": 0.31, "full": 0.1},
    Position.QB: {"did_not_participate": 0.95, "limited": 0.5, "full": 0.25},
}
"""A Questionable player's chance before the final report after missing his last
game, by his latest midweek line, where neither his injury nor when ESPN set the
tag adds anything. Kickers are too few to measure either way, so a kicker keeps
the figure his tag gives."""


def sit_chance(
    designation: str | None,
    *,
    position: Position | None,
    missed_last_game: bool,
    after_bye: bool,
    line_withdrawn: bool,
    tagged: Tagged,
    practice: PracticeLine | None,
    injury: Injury | None,
    final_report: bool,
    kickoff_near: bool,
    active: bool | None,
) -> float | None:
    """The chance he sits: 1.0 where his club's final report or his game's
    inactive list rules him out, and nothing where he is not in doubt,
    undesignated after playing his club's last game.

    `designation` is ESPN's, or his club's where its final report lists him,
    and `position` his own. `missed_last_game` says his club played its last
    game without him, and `after_bye` that his club has had a bye since.
    `line_withdrawn` says ESPN projects nothing for him this week, and `tagged`
    when ESPN tagged him. `final_report` says his club's final injury report
    for the game is in, and `practice` is his last practice on it, where it
    lists him, or before it his latest line on a midweek practice report.
    `injury` is what is wrong with him, or nothing where that is not known, and
    is read before the final report for one who played his last game.
    `kickoff_near` says his game kicks off within four hours, and
    `active` whether he is on the active roster once his game's inactive list
    is out, or nothing before it is or where the list cannot say.
    """
    if active is False:
        return 1.0
    if designation == "OUT":
        # An Out that stands keeps his figure even when left active: the few
        # regulars left active while Out sat.
        if final_report:
            return 1.0
        if line_withdrawn:
            return CEILING
        if missed_last_game and tagged is Tagged.UNKNOWN and practice is None:
            return 0.42
        if not (missed_last_game and tagged in (Tagged.BY_LAST_GAME, Tagged.UNKNOWN)):
            return 0.9
        # His Out is the one from the game he missed, which ESPN has not yet
        # moved on, or one of an unknown age that a midweek line speaks to: he
        # sits as often as a Questionable who missed it.
        designation = "QUESTIONABLE"
    chance = _before_the_list(
        designation,
        position=position,
        missed_last_game=missed_last_game,
        after_bye=after_bye,
        line_withdrawn=line_withdrawn,
        tagged=tagged,
        practice=practice,
        injury=injury,
        final_report=final_report,
        kickoff_near=kickoff_near,
    )
    # Being left active only removes a way to sit.
    if active and chance is not None:
        return min(chance, ACTIVE.get(position, ACTIVE[None]))
    return chance


def _before_the_list(
    designation: str | None,
    *,
    position: Position | None,
    missed_last_game: bool,
    after_bye: bool,
    line_withdrawn: bool,
    tagged: Tagged,
    practice: PracticeLine | None,
    injury: Injury | None,
    final_report: bool,
    kickoff_near: bool,
) -> float | None:
    if designation == "DOUBTFUL":
        return CEILING
    if designation == "QUESTIONABLE":
        if line_withdrawn:
            return QUESTIONABLE_WITHDRAWN
        group = position if position in (Position.QB, Position.K) else None
        ill = (
            practice is not None
            and practice.participation == "did_not_participate"
            and practice.illness
            and not missed_last_game
        )
        from_game = _FROM_GAME[tagged]
        if final_report:
            participation = None if practice is None else practice.participation
            if ill:
                chance = ILLNESS
            elif (
                participation is None
                and missed_last_game
                and after_bye
                and group is None
            ):
                chance = 0.21
            elif group is None and not missed_last_game:
                chance = _AFTER_REPORT_PLAYED[from_game][participation]
            else:
                chance = _AFTER_REPORT[group, missed_last_game][participation]
            if kickoff_near:
                chance = _scaled(chance, LAST_HOURS)
            return chance
        if injury is not None and not missed_last_game and position is not Position.K:
            if practice is None:
                chance = _TAG_ALONE[from_game]
            elif position is Position.QB and practice.participation == "limited":
                chance = _HURT_QB_LIMITED[from_game]
            else:
                chance = _HURT[from_game][practice.participation]
            return _scaled(chance, _INJURY_ODDS[injury])
        if practice is not None and position is not Position.K:
            if missed_last_game:
                return _MIDWEEK_MISSED[group][practice.participation]
            if position is Position.QB and practice.participation == "limited":
                return _MIDWEEK_QB_LIMITED
            return _MIDWEEK_PLAYED[from_game][practice.participation]
        if missed_last_game:
            if position is Position.K:
                return 0.44
            return 0.2 if after_bye else 0.33
        return _TAG_ALONE[from_game]
    if designation in (None, "ACTIVE", "NORMAL") and missed_last_game:
        if line_withdrawn:
            return CEILING
        return 0.22 if final_report and position is Position.QB else 0.04
    return None


_RESERVE_DESIGNATED = 0.23
"""The chance of a player still on injured reserve whom his club's final report
lists as Questionable, whatever he did in practice."""

_RESERVE_PRACTICING: dict[Participation, float] = {"limited": 0.5, "full": 0.32}
"""The same where that report gives him no status or is not in yet, by his latest
line on a practice report. It is higher because that report rules some of them
out. Limited is set below the share who sat after a limited last practice, since
some limited midweek go on to practice fully."""


def reserve_sit_chance(
    designation: str | None,
    *,
    practice: PracticeLine | None,
    deadline_passed: bool,
) -> float:
    """The chance a player ESPN still has on injured reserve sits this week's
    game: certain unless his club gives him a status short of Out, or has him
    practicing and gives him none.

    `designation` is his club's own, where its final report lists him, and
    `practice` his latest line on its reports for the week. `deadline_passed`
    says his club can no longer activate him for the game and ESPN has had time
    to show it.
    """
    if designation == "QUESTIONABLE":
        chance = _RESERVE_DESIGNATED
    elif designation == "DOUBTFUL":
        chance = CEILING
    elif designation is None and practice is not None:
        chance = _RESERVE_PRACTICING.get(practice.participation, 1.0)
    else:
        return 1.0
    # Not certain, since ESPN is now and then later still to drop the tag of a
    # player who was activated.
    return max(chance, CEILING) if deadline_passed else chance
