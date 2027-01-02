"""The quarterback who plays where his club's starter sits, and what ESPN can be
expected to project him for, before it rules on the starter."""

from collections import Counter
from collections.abc import Collection, Mapping

from fantasy_engine.nfl_model import Line, Team
from fantasy_engine.position import Position
from fantasy_engine.promoted_line import ATTEMPTS, ClubWeek, Listed, Unbuilt
from fantasy_engine.promoted_passer import LEAD_PASSER, league, promoted_passer
from fantasy_state.engine_terms import POSITIONS

_OFFENSE = (Position.QB, Position.RB, Position.WR, Position.TE)


def starting_passers(lines: Team) -> list[int]:
    """Everyone projected to start. ESPN can leave two for a while."""
    return [p for p, line in lines.items() if line.get(ATTEMPTS, 0.0) >= LEAD_PASSER]


def starting_passer(lines: Team) -> int | None:
    leads = starting_passers(lines)
    return max(leads, key=lambda one: lines[one][ATTEMPTS], default=None)


def likely_backup(
    others: Collection[int],
    lines: Team,
    *,
    hurt: Collection[int],
    owned: Mapping[int, float],
) -> int | None:
    """The one projected to throw most. ESPN projects nothing for most backups, and
    among those one who is not `hurt`, then the most owned, comes first."""
    return max(
        others,
        key=lambda one: (
            lines[one].get(ATTEMPTS, 0.0),
            one not in hurt,
            owned.get(one, 0.0),
        ),
        default=None,
    )


def offense(lines: Team, positions: Mapping[int, int]) -> dict[int, Listed]:
    return {
        player: Listed(position, line)
        for player, line in lines.items()
        if line and (position := POSITIONS.get(positions[player])) in _OFFENSE
    }


def backup_line(
    starter: int,
    backup: int,
    *,
    lines: Mapping[int, Listed],
    last: Mapping[int, Mapping[int, Listed]],
    club: int,
) -> Line | None:
    """The backup's line once ESPN rules the starter out, from his club's `lines` now
    and every club's in `last`, as projected for the week of his club's last game.
    Nothing where neither of them was projected to start that game."""
    before = last.get(club, {})
    if (him := before.get(backup)) and him.stats.get(ATTEMPTS, 0.0) >= LEAD_PASSER:
        # ESPN carries a promotion into the next week almost unchanged.
        return Counter(him.stats)
    week = league(last.values())
    led = before.get(starter)
    if week is None or led is None or led.stats.get(ATTEMPTS, 0.0) < LEAD_PASSER:
        return None
    found = promoted_passer(
        starter=starter,
        named=backup,
        last=ClubWeek(before, None),
        coming=ClubWeek(lines, None),
        league=week,
        history=None,
    )
    return None if isinstance(found, Unbuilt) else Counter(found)
