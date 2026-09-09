"""The draft: when it happens, and every pick it produced."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

UNFILLED_SLOT = -1
"""ESPN's player id for a slot nobody has taken. A defence carries a negative
id of its own, so a completed pick is this exact value rather than any positive
id."""

AUTO_DRAFT_NAMES: Mapping[int, str] = {
    0: "owner",
    2: "autopick from queue",
    3: "autopick from rankings",
    6: "commissioner",
}
"""What made a pick, for each `autoDraftTypeId` that has been decoded, so a
mechanism ESPN adds is absent here rather than named as one of these."""


@dataclass(frozen=True)
class DraftSchedule:
    date: datetime | None
    """When the draft starts. Nothing where the league never scheduled one, and
    nothing where ESPN reset a schedule it had, since the reset removes the
    field rather than restoring an earlier value."""

    available_date: datetime | None
    """When the draft room opens, and when the schedule itself freezes. Read
    rather than computed from `date`, which it precedes by an hour for a
    snake draft and equals for an autopick one, having no room to open."""

    in_progress: bool
    """ESPN's flag for a running draft, and one of the two flags that close the
    board to writes. It is a stored field rather than one derived from the
    schedule, and it has been seen set before the scheduled start, so no
    elapsed time substitutes for reading it."""

    drafted: bool
    """ESPN's flag for a finished draft. It closes the board permanently: it is
    set with `in_progress` already back to false, and only the commissioner's
    draft reset clears it."""

    draft_type: str
    """ESPN's own token for how the draft runs, and what decides whether the
    room opens ahead of the start: a snake draft has an hour of room, an
    autopick draft none."""

    order_type: str
    """ESPN's own token for how the pick order is set."""

    time_per_selection: int
    """Seconds a team holds the clock for one pick. ESPN publishes no end time
    for a draft, so the whole slot count at this rate is the longest the room
    can run."""

    slot_count: int | None
    """How many picks the draft holds, published in full before the first one
    is made. Nothing where the reduced views omitted `picks` altogether."""


@dataclass(frozen=True, slots=True)
class DraftPick:
    overall_pick_number: int
    round_number: int
    round_pick_number: int
    team_id: int
    player_id: int
    """Negative for a defence, as everywhere else ESPN names a player."""

    lineup_slot_id: int
    """Where the pick landed on the roster."""

    auto_draft_type_id: int
    """ESPN's own token for the mechanism that made the pick, which is what
    distinguishes an owner's choice from the clock's. `AUTO_DRAFT_NAMES` names
    the ones decoded."""


@dataclass(frozen=True)
class DraftRecord:
    drafted: bool
    slot_count: int
    """How many picks the draft holds. ESPN publishes every slot before the
    draft begins, so the count is the size of the draft and never its
    progress."""

    picks: tuple[DraftPick, ...]
    """The completed picks, in draft order."""

    def drafted_rosters(self) -> Mapping[int, tuple[DraftPick, ...]]:
        """Each team's drafted roster, in the order the team took it.

        Refuses a record that is not complete. ESPN reports no picks at all
        until the draft ends, so rosters read from an unfinished one come back
        empty rather than visibly wrong, and an empty roster is a plausible
        enough answer to be acted on.
        """
        if not self.drafted:
            raise ValueError("the draft has not completed")
        rosters: dict[int, list[DraftPick]] = {}
        for pick in self.picks:
            rosters.setdefault(pick.team_id, []).append(pick)
        return {team_id: tuple(picks) for team_id, picks in rosters.items()}


def _instant(value: Any) -> datetime | None:
    return None if value is None else datetime.fromtimestamp(value / 1000, UTC)


def _pick(payload: Mapping[str, Any]) -> DraftPick:
    return DraftPick(
        overall_pick_number=payload["overallPickNumber"],
        round_number=payload["roundId"],
        round_pick_number=payload["roundPickNumber"],
        team_id=payload["teamId"],
        player_id=payload["playerId"],
        lineup_slot_id=payload["lineupSlotId"],
        auto_draft_type_id=payload["autoDraftTypeId"],
    )


def parse_draft_schedule(payload: Any) -> DraftSchedule:
    """Build the draft's schedule and state from `mSettings` and `mDraftDetail`.

    The two timestamps are read permissively and everything else strictly,
    because absence means opposite things: a dropped timestamp is a league with
    no draft, and anything else missing is a view ESPN did not honour. A reset
    takes the timestamps and leaves the rest of the settings in place. `picks`
    is counted rather than read, so a view that reduces `draftDetail` to its
    flags still answers this, without the slot count.
    """
    payload = payload or {}
    settings = (payload.get("settings") or {}).get("draftSettings")
    detail = payload.get("draftDetail")
    if settings is None or detail is None:
        raise ValueError("no draft settings or draft detail")

    slots = detail.get("picks")
    return DraftSchedule(
        date=_instant(settings.get("date")),
        available_date=_instant(settings.get("availableDate")),
        in_progress=detail["inProgress"],
        drafted=detail["drafted"],
        draft_type=settings["type"],
        order_type=settings["orderType"],
        time_per_selection=settings["timePerSelection"],
        slot_count=None if slots is None else len(slots),
    )


def parse_draft_record(payload: Any) -> DraftRecord:
    """Build the draft record from `mDraftDetail`.

    A body carrying no view at all omits `draftDetail` entirely, and the views
    that reduce it to its flags omit `picks`, so either absence is a view ESPN
    did not honour rather than a draft with nothing in it.
    """
    detail = (payload or {}).get("draftDetail")
    if detail is None:
        raise ValueError("no draft detail")
    slots = detail["picks"]
    picks = [_pick(slot) for slot in slots if slot["playerId"] != UNFILLED_SLOT]
    # Position in the array is not a stated order, so the pick number is what
    # fixes one.
    picks.sort(key=lambda pick: pick.overall_pick_number)
    return DraftRecord(
        drafted=detail["drafted"],
        slot_count=len(slots),
        picks=tuple(picks),
    )


def parse_draft_board(payload: Any) -> tuple[int, ...] | None:
    """Build the stored board from a team object carrying `draftStrategy`.

    Nothing where no list reaches this. ESPN omits `draftList` for a team the
    reading session does not own, and omits `draftStrategy` outright for a team
    that has never had a board. The payload separates neither case from the
    other, so what the absence means is the caller's to decide.
    """
    strategy = (payload or {}).get("draftStrategy") or {}
    entries = strategy.get("draftList")
    if entries is None:
        return None
    return tuple(entry["playerId"] for entry in entries)
