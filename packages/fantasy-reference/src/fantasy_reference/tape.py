"""What happened in the league lately, and what was left out of it.

Each transaction reaches the tape once, with what became of it, and a settings
change as the feed files it. Everything else is counted under the rule that
dropped it.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from espn_fantasy import ActivityTopic, Transaction
from espn_fantasy.activity import SETTINGS_TOPIC
from espn_fantasy.league_activity import Activity, activities

WINDOW = timedelta(days=14)
"""How far back the tape reaches. Two scoring periods covers this week's
nightly waiver runs and last week's, which is as far back as a claim, a drop, or
a rival's trade still bears on what to do this week."""

CAP = 80
"""The most events the tape carries, newest kept. Leagues have been seen to fill
about thirty in a scoring period, most of them adds, drops and waiver results."""


class Omission(Enum):
    """Why a transaction the history carried is not on the tape."""

    OUTSIDE_WINDOW = "older than the window"
    NO_MOVE = "lineup changes, draft picks and other records moving nobody"
    WITHDRAWN_CLAIM = "claims their filer withdrew"
    STILL_OPEN = "offers and claims still waiting on an answer or a run"
    OVER_CAP = "beyond the cap"


@dataclass(frozen=True, slots=True)
class Event:
    at: datetime
    """When anything last happened to it."""

    happened: Activity | ActivityTopic
    """A transaction and its outcome, or a feed topic changing settings."""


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
    if activity.kind == "waiver_claim" and activity.outcome == "canceled":
        return Omission.WITHDRAWN_CLAIM
    if activity.outcome == "pending":
        return Omission.STILL_OPEN
    return None


def material(
    history: Sequence[Transaction],
    feed: Iterable[ActivityTopic] = (),
    *,
    now: datetime,
) -> Tape:
    """Apply the rules to one league's transaction history and activity feed."""
    feed = tuple(feed)
    since = now - WINDOW
    omitted: Counter[Omission] = Counter()
    kept: list[tuple[datetime, str, Activity | ActivityTopic]] = []
    for activity in activities(history, feed):
        reason = _dropped(activity, since=since)
        if reason is None:
            kept.append((activity.latest, activity.transaction_id, activity))
        else:
            omitted[reason] += 1
    kept.extend(
        (topic.occurred_at, topic.topic_id, topic)
        for topic in feed
        if topic.topic_type == SETTINGS_TOPIC
        and topic.occurred_at is not None
        and topic.occurred_at >= since
    )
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
