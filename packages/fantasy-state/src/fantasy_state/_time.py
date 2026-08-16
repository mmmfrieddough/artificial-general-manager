from dataclasses import fields
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from _typeshed import DataclassInstance


def require_aware_datetimes(record: "DataclassInstance") -> None:
    """Reject a naive instant on any field of a record.

    Every datetime in these records is eventually compared against another one,
    and the comparison that matters most is a lock deadline: naive against
    aware raises, and naive against a naive local clock answers wrong by the
    host's offset without raising anything.

    Fields are discovered rather than named, so a record that later gains a
    timestamp is covered without a second edit.
    """
    for field in fields(record):
        value = getattr(record, field.name)
        if isinstance(value, datetime) and value.tzinfo is None:
            raise ValueError(f"{field.name} must be timezone-aware")
