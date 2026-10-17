"""Which teams can no longer earn a first-round bye.

Division winners take the top seeds, every other team follows on winning
percentage, and the bracket hands its byes to the top seeds. Points break a tie
on percentage, and points still to be scored cannot be bounded, so a team is out
only where it trails on percentage whatever the games left produce.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True, slots=True)
class Contender:
    team_id: int
    division_id: int
    wins: int
    losses: int
    ties: int
    games_left: int
    """Regular-season games not yet in the record, the one in progress
    included."""

    def _percentage(self, wins_to_come: int) -> Fraction | None:
        games = self.wins + self.losses + self.ties + self.games_left
        if not games:
            return None
        return (self.wins + wins_to_come + Fraction(self.ties, 2)) / games

    def ceiling(self) -> Fraction | None:
        return self._percentage(self.games_left)

    def floor(self) -> Fraction | None:
        return self._percentage(0)


def bye_count(playoff_team_count: int) -> int:
    """The byes a playoff field of this size gets: the bracket's first round is
    filled out to the next power of two."""
    if playoff_team_count < 2:
        return 0
    return (1 << (playoff_team_count - 1).bit_length()) - playoff_team_count


def out_of_bye_race(contenders: Sequence[Contender], *, byes: int) -> frozenset[int]:
    """The teams no remaining result can give a bye."""
    if byes <= 0:
        return frozenset()
    divisions = len({contender.division_id for contender in contenders})
    out: set[int] = set()
    for team in contenders:
        ceiling = team.ceiling()
        if ceiling is None:
            continue
        ahead = [
            other
            for other in contenders
            if other is not team
            and (floor := other.floor()) is not None
            and floor > ceiling
        ]
        if any(other.division_id == team.division_id for other in ahead):
            # Without its division the team seeds after every division winner,
            # and each team ahead of it takes a seed above it too.
            if byes <= divisions or len(ahead) >= byes:
                out.add(team.team_id)
        elif len({other.division_id for other in ahead}) >= byes:
            # Every other division holding a team ahead is won by a team ahead,
            # and division winners seed first.
            out.add(team.team_id)
    return frozenset(out)
