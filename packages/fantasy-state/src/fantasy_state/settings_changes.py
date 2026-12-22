"""How the league's settings changed, from the versions of them the history
keeps."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any

from .history import SqliteHistory


@dataclass(frozen=True, slots=True)
class SettingsChange:
    at: datetime
    """When the read that first saw the new settings finished."""

    changes: tuple[tuple[str, Any, Any], ...]
    """Each value that differs: where it sits, what it was, and what it is,
    either of them `ABSENT` where the setting was added or taken away."""


def settings_changes_at(
    history: SqliteHistory, *, season: int, league_id: int, at: int
) -> tuple[SettingsChange, ...]:
    """Each change to the league's settings kept by attempt `at`, oldest
    first."""
    versions = history.league_state_versions(
        season=season, league_id=league_id, kind="settings", record_id=0, at=at
    )
    return tuple(
        SettingsChange(datetime.fromtimestamp(seen, UTC), tuple(changed))
        for (_, before), (seen, after) in pairwise(versions)
        if (changed := setting_changes(before, after))
    )


def setting_changes(
    before: Any, after: Any, path: str = ""
) -> list[tuple[str, Any, Any]]:
    """Each value that differs between two readings of the league's settings,
    by where it sits in them. A list of entries that each carry a stat or an
    id, such as the scoring items, is compared entry by entry."""
    if isinstance(before, dict) and isinstance(after, dict):
        return [
            change
            for key in sorted(before.keys() | after.keys())
            for change in setting_changes(
                before.get(key, ABSENT),
                after.get(key, ABSENT),
                f"{path}.{key}" if path else key,
            )
        ]
    field = _keyed_by(before, after)
    if field is not None:
        old = {entry[field]: entry for entry in before}
        new = {entry[field]: entry for entry in after}
        return [
            change
            for key in sorted(old.keys() | new.keys())
            for change in setting_changes(
                old.get(key, ABSENT), new.get(key, ABSENT), f"{path}[{field}={key}]"
            )
        ]
    return [] if before == after else [(path, before, after)]


ABSENT = object()


def _keyed_by(*readings: Any) -> str | None:
    for field in ("statId", "id"):
        if all(
            isinstance(reading, list)
            and all(isinstance(entry, dict) and field in entry for entry in reading)
            for reading in readings
        ):
            return field
    return None


def setting_text(
    path: str,
    value: Any,
    *,
    quote: Callable[[str], str],
    moment: Callable[[datetime], str],
) -> str:
    """A setting's value, a date as a time: ESPN keeps one in milliseconds,
    under a key that is `date` or ends in `Date`."""
    if value is ABSENT:
        return "nothing"
    if isinstance(value, str):
        return quote(value)
    key = path.rsplit(".", 1)[-1]
    # Zero is how ESPN keeps a date nobody set.
    if (
        (key == "date" or key.endswith("Date"))
        and isinstance(value, int | float)
        and value
    ):
        return moment(datetime.fromtimestamp(value / 1000, UTC))
    return json.dumps(value, sort_keys=True, separators=(",", ":"))
