"""The draft record: every pick ESPN publishes once a draft has finished."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

UNFILLED_SLOT = -1
"""ESPN's player id for a slot nobody has taken. A defence carries a negative
id of its own, so a completed pick is this exact value rather than any positive
id."""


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
    distinguishes an owner's choice from the clock's. `0` is a manual pick, `2`
    an autopick taking a queued player, `3` an autopick from rankings, and `6`
    a commissioner picking on the team's behalf."""


@dataclass(frozen=True, slots=True)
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
