"""A play of a live game in a few plain words, from ESPN's type and yards for it and
the names in its text."""

import re
from collections.abc import Mapping
from typing import Any

from .live_starts import (
    _GAMEBOOK,
    BLOCKED_FIELD_GOAL,
    FIELD_GOAL,
    MISSED_FIELD_GOAL,
    PENALTY,
    SAFETY,
    _ruling,
    _yards,
)

_CLUBS = {spelled: club for club, spelled in _GAMEBOOK.items()}
_LEAD = re.compile(
    r"^(?:\([^)]*\)\s*"
    r"|[\w.'-]+ (?:and [\w.'-]+ )?reported in as eligible\.\s*"
    r"|Direct snap to [\w.'-]+\.\s*)+"
)
"""What can come before the play itself, such as the formation."""

_WHO = r"([A-Z][\w'’-]*\.\s?(?:St\. )?[\w'’-]+)"
_FLAG = re.compile(r"PENALTY on (\w+)(?:-[^,]+)?, ([^,]+), (\d+) yards?")
_LOST = re.compile(r"RECOVERED by (\w+)-([\w.'-]+?)(?= at| \(|\.\s|\.$)(.*)", re.DOTALL)


def _club(spelled: str) -> str:
    return _CLUBS.get(spelled, spelled)


def _count(yards: int) -> str:
    return f"{yards} yard{'' if yards == 1 else 's'}"


def describe(play: Mapping[str, Any]) -> str:
    """ESPN's own first sentence stands in where the play is of no usual kind."""
    text = _LEAD.sub("", " ".join(_ruling(play).split()).lstrip(". "))
    kind = play["type"]["id"]
    if not text:
        return _alone(str(play["text"]))
    flag = _FLAG.search(text)
    if kind == PENALTY and flag and flag.start() == 0:
        club, foul, yards = flag.groups()
        return f"{_club(club)} penalty: {foul.lower()}, {_count(int(yards))}"
    words = _play(text, kind, _yards(play))
    if lost := _LOST.search(text):
        club, player, rest = lost.groups()
        words += (
            f", fumble returned for a touchdown by {player}"
            if "TOUCHDOWN" in rest
            else f", fumble recovered by {_club(club)}"
        )
    elif "FUMBLES" in text and "fumble" not in words:
        words += ", fumble"
    if flag:
        words += f", {_club(flag[1])} penalty"
    if kind == SAFETY:
        words += ", safety"
    return words + _try(str(play["text"]))


def _alone(text: str) -> str:
    """A try that ESPN lists as a play of its own."""
    if two := re.search(r"ATTEMPT (FAILS|SUCCEEDS)", text):
        return f"Two-point try {'fails' if two[1] == 'FAILS' else 'is good'}"
    return " ".join(text.split())


def _try(text: str) -> str:
    """How a touchdown's try went, where it was anything but a good kick."""
    if "TOUCHDOWN" not in text:
        return ""
    if two := re.search(
        r"TWO-POINT CONVERSION ATTEMPT.*ATTEMPT (\w+)", text, re.DOTALL
    ):
        return f", two-point try {'fails' if two[1] == 'FAILS' else 'is good'}"
    if re.search(r"extra point is (?:no good|blocked)", text, re.IGNORECASE):
        return ", extra point missed"
    return ""


def _play(text: str, kind: str, yards: int) -> str:
    before = text.partition("FUMBLES")[0]
    called_back = "NULLIFIED" in text.upper()
    scored = "TOUCHDOWN" in before and not called_back

    def says(pattern: str) -> re.Match[str] | None:
        return re.match(_WHO + pattern, text)

    if found := says(r" FUMBLES \(Aborted\)"):
        return f"{found[1]} fumbles the snap"
    if called_back and (found := says(rf" (?:pass .*?to {_WHO})?")):
        return f"{found[2] or found[1]} touchdown called back"
    if found := says(r" (\d+) yard field goal"):
        if kind == BLOCKED_FIELD_GOAL:
            return f"{found[1]} has a {found[2]}-yard field goal blocked"
        if kind in (FIELD_GOAL, MISSED_FIELD_GOAL):
            done = "makes" if kind == FIELD_GOAL else "misses"
            return f"{found[1]} {done} a {found[2]}-yard field goal"
    if found := says(r" punts (\d+) yards?"):
        if scored and (back := re.search(rf"\. {_WHO} [^.]*?for \d+ yards?", before)):
            return f"{back[1]} returns the punt for a touchdown"
        return f"{found[1]} punts {_count(int(found[2]))}"
    if found := says(r" punt is BLOCKED"):
        return f"{found[1]} has a punt blocked"
    if says(r" kicks "):
        back = re.search(rf"\. {_WHO} [^.]*?for (\d+) yards?", before)
        if scored and back:
            return f"{back[1]} returns the kickoff for a touchdown"
        if back:
            return f"{back[1]} returns the kickoff {_count(int(back[2]))}"
        return "Kickoff, touchback" if "touchback" in text.lower() else "Kickoff"
    if found := says(r" sacked"):
        return f"{found[1]} sacked" + (f", loses {-yards}" if yards < 0 else "")
    if found := says(rf" pass .*INTERCEPTED by {_WHO}"):
        return f"{found[1]} intercepted by {found[2]}" + (
            ", touchdown" if scored else ""
        )
    if found := says(rf" pass incomplete(?: \w+ \w+)?(?: (?:to|intended for) {_WHO})?"):
        return f"{found[1]} incomplete" + (f" to {found[2]}" if found[2] else "")
    gained = f"loses {-yards}" if yards < 0 else _count(yards) if yards else "no gain"
    if found := says(rf" pass (?:\w+ \w+ )?to {_WHO}"):
        if scored:
            return f"{found[2]} {yards}-yard touchdown catch from {found[1]}"
        return f"{found[1]} to {found[2]}, {gained}"
    if found := says(r" (kneels|spiked)"):
        return f"{found[1]} {'kneels' if found[2] == 'kneels' else 'spikes the ball'}"
    if found := says(r" (?:scrambles|left|right|up|to|pushed|ran)\b"):
        if scored:
            return f"{found[1]} {yards}-yard touchdown run"
        if yards > 0:
            return f"{found[1]} runs {_count(yards)}"
        return f"{found[1]} {gained if yards else 'stopped for no gain'}"
    first = re.split(r"\.(?= |$)", re.sub(r"\s*\([^)]*\)?", "", text))[0]
    return first[:90]
