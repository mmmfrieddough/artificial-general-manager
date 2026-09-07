"""Joining a record from one source to a player known from another.

No source carries another's player id, so the join rests on the name, and the
name alone is not enough: the same name belongs to more than one player, and
most of them are not the ones a fantasy roster holds. The club and the position
corroborate it.

Neither corroborator can be trusted to reject on its own. A player changes club
mid-season, and a source disagrees with itself about a position often enough
that requiring one to agree would refuse real matches. Two of them disagreeing
is a different player.
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

_SUFFIXES = frozenset({"jr", "sr", "ii", "iii", "iv", "v"})


def normalized_name(name: str) -> str:
    """A player's name reduced to what two sources agree on.

    A generational suffix is dropped because one source carries it where the
    other does not.
    """
    folded = (
        unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    )
    # A full stop and an apostrophe close up rather than separating, because one
    # source writes `D.K.` where the other writes `DK`; a hyphen separates.
    bare = folded.replace(".", "").replace("'", "").replace("-", " ")
    parts = re.sub(r"[^a-z0-9 ]", " ", bare).split()
    while len(parts) > 2 and parts[-1] in _SUFFIXES:
        parts.pop()
    return " ".join(parts)


class Evidence(Enum):
    """What one corroborating attribute says about a name match.

    `UNKNOWN` is a side that published nothing to compare, which is not a
    disagreement and never counts towards a rejection.
    """

    AGREES = "agrees"
    DISAGREES = "disagrees"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Identity:
    """Who a record is about, in whatever vocabulary its source publishes.

    The caller brings both sides into one vocabulary before comparing them;
    nothing here knows what any particular source calls a club.
    """

    name: str
    club: str | None = None
    position: str | None = None


@dataclass(frozen=True, slots=True)
class Corroborated:
    """One candidate whose name matched, and what the rest of it said."""

    candidate: int
    """Where the candidate sat in the sequence supplied."""

    club: Evidence
    position: Evidence

    @property
    def contradicted(self) -> bool:
        """Both corroborators name somebody else, which one alone never does."""
        return self.club is Evidence.DISAGREES and self.position is Evidence.DISAGREES

    @property
    def disagreed(self) -> tuple[str, ...]:
        """The corroborators naming somebody else, so a caller can report a
        join made over one without restating which they are."""
        return tuple(
            named
            for named, evidence in (("club", self.club), ("position", self.position))
            if evidence is Evidence.DISAGREES
        )

    @property
    def agreement(self) -> int:
        """How well the corroborators back this candidate against another of the
        same name. An attribute neither side published sits between the two,
        since it is weaker than agreement without being evidence against."""
        return _AGREEMENT[self.club] + _AGREEMENT[self.position]


_AGREEMENT = {Evidence.AGREES: 2, Evidence.UNKNOWN: 1, Evidence.DISAGREES: 0}


@dataclass(frozen=True, slots=True)
class Join:
    """Which candidate an identity joined to, and what was rejected on the way.

    `matched` is the one candidate the evidence backs over every other of the
    same name. Where the strongest is not unique, `matched` is empty and
    `ambiguous` carries every candidate the name matched, because a join
    nothing distinguishes is never settled by picking one.
    """

    matched: Corroborated | None
    ambiguous: tuple[Corroborated, ...]
    contradicted: tuple[Corroborated, ...]
    """Carried the name and was refused, the club and the position both naming
    somebody else."""


def _agreement(wanted: str | None, candidate: str | None) -> Evidence:
    if wanted is None or candidate is None:
        return Evidence.UNKNOWN
    if wanted.casefold() == candidate.casefold():
        return Evidence.AGREES
    return Evidence.DISAGREES


def join_identity(wanted: Identity, candidates: Sequence[Identity]) -> Join:
    """Which of these candidates is the player wanted, if the evidence says so."""
    name = normalized_name(wanted.name)
    corroborated = [
        Corroborated(
            candidate=index,
            club=_agreement(wanted.club, candidate.club),
            position=_agreement(wanted.position, candidate.position),
        )
        for index, candidate in enumerate(candidates)
        if normalized_name(candidate.name) == name
    ]
    contradicted = tuple(one for one in corroborated if one.contradicted)
    surviving = tuple(one for one in corroborated if not one.contradicted)
    if not surviving:
        return Join(None, (), contradicted)
    backed = max(one.agreement for one in surviving)
    strongest = [one for one in surviving if one.agreement == backed]
    if len(strongest) == 1:
        return Join(strongest[0], (), contradicted)
    return Join(None, surviving, contradicted)
