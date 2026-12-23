"""The same ESPN categories on a weekly line and every recorded revision."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal

from espn_fantasy import STAT_NAMES, stat_id, stat_name
from pydantic import Field

StatSelection = Literal["all"] | Annotated[Sequence[str], Field(min_length=1)]

# ESPN can report the same catches under both 41 and 53 in a result,
# but publish only 53 in the projection.
_LABELS = {
    4: "passing touchdowns",
    23: "carries",
    25: "rushing touchdowns",
    41: "Receptions (stat 41)",
    43: "receiving touchdowns",
    53: "receptions",
    58: "targets",
}
_IDS = {name.casefold(): n for n, name in STAT_NAMES.items()}
_IDS.update({name.casefold(): n for n, name in _LABELS.items()})


def selected(stats: StatSelection) -> tuple[int, ...] | None:
    if stats == "all":
        return None
    ids = []
    for name in stats:
        number = _IDS.get(name.casefold())
        if number is None:
            try:
                number = stat_id(name)
            except ValueError:
                raise ValueError(
                    f"Unknown stat {name!r}. Ask for all to see ESPN's categories."
                ) from None
        ids.append(number)
    return tuple(ids)


def figures(
    components: Mapping[int, float], ids: tuple[int, ...] | None
) -> dict[str, float]:
    return {
        _LABELS.get(n, stat_name(n)): components.get(n, 0.0)
        for n in (components if ids is None else ids)
    }


@dataclass(frozen=True)
class Revision:
    points: float
    stats: Mapping[str, float]


@dataclass(frozen=True)
class Window:
    since: datetime | None
    until: datetime | None
