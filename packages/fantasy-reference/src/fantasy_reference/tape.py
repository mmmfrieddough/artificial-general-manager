"""What happened in the league lately, and what was left out of it.

Each transaction reaches the tape once, with what became of it, and so does
each change to the settings that the history kept. Everything else is counted
under the rule that dropped it.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from enum import Enum

from espn_fantasy import Transaction
from espn_fantasy.league_activity import Activity, Review, activities
from fantasy_state import SettingsChange

WINDOW = timedelta(days=14)
"""How far back the tape reaches. Two scoring periods covers this week's
nightly waiver runs and last week's, which is as far back as a claim, a drop, or
a rival's trade still bears on what to do this week."""


def window_start(now: datetime) -> datetime:
    """The first midnight UTC within `WINDOW` of `now`. Rounding to a day keeps
    the reference that names it the same from turn to turn, and rounding forward
    keeps it inside the periods read for the window."""
    earliest = now - WINDOW
    midnight = datetime.combine(earliest.astimezone(UTC).date(), time(), UTC)
    return midnight if midnight >= earliest else midnight + timedelta(days=1)


CAP = 40
"""The most events the tape carries, newest kept: about 5,000 characters, which
is what the block is sized to rather than what a busy window holds. What it
cuts is counted on the tape, and the league activity tool reads it back."""


class Omission(Enum):
    """Why a transaction the history carried is not on the tape."""

    OUTSIDE_WINDOW = "older than the window"
    NO_MOVE = "lineup changes, draft picks and other records moving nobody"
    WITHDRAWN_CLAIM = "claims their filer withdrew"
    WAITING_CLAIM = "claims still waiting on their run"
    MOOT_CLAIM = "claims a run skipped because their drop had already gone"
    UNNAMED_TRADE = "trades this account sees without their players"
    OVER_CAP = "beyond the cap"


ALREADY_DROPPED = "FAILED_PLAYERALREADYDROPPED"
"""ESPN's status on a claim whose drop had already left the roster when the run
reached it, usually through the same team's claim granted earlier in that run.
Nobody beat the team to the player, so it says nothing about the league."""


@dataclass(frozen=True, slots=True)
class Event:
    at: datetime
    """When anything last happened to it."""

    happened: Activity | SettingsChange
    """A transaction and its outcome, or a change to the league's settings."""


@dataclass(frozen=True, slots=True)
class Tape:
    """The league's recent events, oldest first, and what the rules dropped."""

    events: tuple[Event, ...]
    since: datetime
    read: int
    """How many history records the rules were applied to."""

    omitted: Mapping[Omission, int]

    @property
    def players(self) -> tuple[int, ...]:
        """Every player named here, so one figures read carries them all."""
        return tuple(
            sorted(
                {
                    item.player_id
                    for event in self.events
                    if isinstance(event.happened, Activity)
                    for item in event.happened.record.items
                }
            )
        )


def _dropped(activity: Activity, *, since: datetime) -> Omission | None:
    """Which rule drops a transaction, or nothing where none of them does."""
    if activity.latest < since:
        return Omission.OUTSIDE_WINDOW
    if activity.kind not in ("add_drop", "waiver_claim", "trade"):
        return Omission.NO_MOVE
    if activity.kind == "waiver_claim":
        if activity.outcome == "canceled":
            return Omission.WITHDRAWN_CLAIM
        if activity.outcome == "pending":
            return Omission.WAITING_CLAIM
        if activity.detail == ALREADY_DROPPED:
            return Omission.MOOT_CLAIM
    if activity.kind == "trade" and not activity.record.items:
        # Every member reads a decline with no trade or players in it, and an
        # acceptance the same way where nothing kept names its players.
        return Omission.UNNAMED_TRADE
    return None


def material(
    history: Sequence[Transaction],
    *,
    now: datetime,
    reviews: Mapping[str, Review] | None = None,
    settings: Iterable[SettingsChange] = (),
) -> Tape:
    """Apply the rules to one league's transaction history, with what else the
    recorder kept of its trades and each change to its settings."""
    since = window_start(now)
    omitted: Counter[Omission] = Counter()
    kept: list[tuple[datetime, str, Activity | SettingsChange]] = []
    for activity in activities(history, reviews=reviews):
        reason = _dropped(activity, since=since)
        if reason is None:
            kept.append((activity.latest, activity.transaction_id, activity))
        else:
            omitted[reason] += 1
    kept.extend((change.at, "", change) for change in settings if change.at >= since)
    # The cap keeps the newest, so this sort decides which events survive it.
    # One nightly run stamps every claim it decided alike, and the id breaks
    # that tie rather than ESPN's array position, which is not a stated order.
    kept.sort(key=lambda entry: (entry[0], entry[1]))
    if len(kept) > CAP:
        omitted[Omission.OVER_CAP] = len(kept) - CAP
        kept = kept[-CAP:]
    return Tape(
        events=tuple(Event(at=at, happened=happened) for at, _, happened in kept),
        since=since,
        read=len(history),
        omitted=omitted,
    )
