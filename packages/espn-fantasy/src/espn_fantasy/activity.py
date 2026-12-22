"""The league's activity feed, and what each of its events means.

ESPN carries activity and chat on one communication surface, one topic per
event, and says what an event is only through a numeric message type. The table
below names them, and an id outside it keeps its number and gets no name.
"""

import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from .teams import Team

_logger = logging.getLogger(__name__)

TRANSACTION_TOPIC = "ACTIVITY_TRANSACTIONS"
"""The topic type carrying adds, drops and trade events."""

SETTINGS_TOPIC = "ACTIVITY_SETTINGS"
"""The topic type carrying a change to the league's settings.

These two are the ones asked for. The surface also holds `ACTIVITY_STATUS`,
`CHAT_ALL_MEMBERS` and `CHAT_DIRECT_MESSAGE`, whose messages put other things in
the same keys."""

EVENT_NAMES: Mapping[int, str] = {
    100: "ACQUISITION_SETTINGS_LIMIT_CHANGE",
    101: "ACQUISITION_SETTINGS_MATCHUP_LIMITS_CHANGE",
    102: "ACQUISITION_SETTINGS_MIN_BID_CHANGE",
    103: "ACQUISITION_SETTINGS_TYPE_CHANGE",
    104: "ACQUISITION_SETTINGS_WAIVER_HOURS_CHANGE",
    105: "DIVISION_ADD",
    106: "DIVISION_MODIFY",
    107: "DIVISION_REMOVE",
    108: "DIVISIONS_UPDATE",
    109: "DRAFT_SETTINGS_CURRENT_KEEPER_CHANGE",
    110: "DRAFT_SETTINGS_CURRENT_KEEPER_DATE_CHANGE",
    111: "DRAFT_SETTINGS_DATE_CHANGE",
    112: "DRAFT_SETTINGS_FUTURE_KEEPER_CHANGE",
    113: "DRAFT_SETTINGS_FUTURE_KEEPER_DATE_CHANGE",
    114: "DRAFT_SETTINGS_ORDER_CHANGE",
    115: "DRAFT_SETTINGS_ORDERTYPE_CHANGE",
    116: "DRAFT_SETTINGS_TIME_PER_SELECTION_CHANGE",
    117: "DRAFT_SETTINGS_TRADING_CHANGE",
    118: "DRAFT_SETTINGS_TYPE_CHANGE",
    119: "DRAFT_STATUS_DRAFT_COMPLETE",
    120: "DRAFT_STATUS_IN_PROGRESS",
    121: "DRAFT_STATUS_RESET",
    122: "FINANCE_SETTINGS_FEE_CHANGE",
    123: "INVITE",
    124: "LEAGUE_CREATE",
    125: "LEAGUE_DELETE",
    126: "LEAGUE_UNDELETE",
    127: "MEMBER_ADD_LM",
    128: "MEMBER_LEAVE",
    129: "MEMBER_REMOVE_LM",
    130: "NOTIFICATION_SETTING_TOGGLE",
    131: "ROSTER_SETTINGS_LINEUP_LOCKTIME_CHANGE",
    132: "ROSTER_SETTINGS_LOCKTIME_CHANGE",
    133: "ROSTER_SETTINGS_POSITION_CHANGE",
    134: "ROSTER_SETTINGS_SLOT_STATLIMIT_CHANGE",
    135: "ROSTER_SETTINGS_SLOTCOUNT_CHANGE",
    136: "ROSTER_SETTINGS_UNDROPPABLE_CHANGE",
    137: "ROSTER_SETTINGS_UNIVERSE_CHANGE",
    138: "SCHEDULE_MODIFY",
    139: "SCHEDULE_RESET",
    140: "SCHEDULE_SETTINGS_PLAYOFF_MATCHUP_LENGTH_CHANGE",
    141: "SCHEDULE_SETTINGS_PLAYOFF_TEAM_COUNT_CHANGE",
    142: "SCHEDULE_SETTINGS_PLAYOFF_TIE_RULE_CHANGE",
    143: "SCHEDULE_SETTINGS_REG_MATCHUP_PERIOD_COUNT_CHANGE",
    144: "SCORING_SETTING_HOME_TEAM_BONUS_CHANGE",
    145: "SCORING_SETTING_ITEM_ADD",
    146: "SCORING_SETTING_ITEM_CHANGE",
    147: "SCORING_SETTING_ITEM_MODIFY",
    148: "SCORING_SETTING_ITEM_REMOVE",
    149: "SCORING_SETTING_TIE_RULE_CHANGE",
    150: "SCORING_SETTING_TYPE_CHANGE",
    151: "SETTINGS_CUSTOMIZABLE_CHANGE",
    152: "SETTINGS_LEAGUE_TYPE_CHANGE",
    153: "SETTINGS_MAKE_PRIVATE",
    154: "SETTINGS_MAKE_PUBLIC",
    155: "SETTINGS_MOTTO_CHANGE",
    156: "SETTINGS_NAME_CHANGE",
    157: "SETTINGS_PUBLIC_CHANGE",
    158: "SETTINGS_RESTRICTION_CHANGE",
    159: "SETTINGS_SIZE_CHANGE",
    160: "STATUS_ACTIVATE",
    161: "STATUS_FIRST_SCORING_PERIOD_CHANGE",
    162: "TEAM_ABBREV_CHANGE",
    163: "TEAM_DIVISION_CHANGE",
    164: "TEAM_NAME_CHANGE",
    165: "TEAM_OWNER_DELETE",
    166: "TEAM_OWNER_JOIN",
    167: "TEAM_TRAN_COUNTER_CHANGE",
    168: "TEAM_UPDATE",
    169: "TEAM_WAIVER_ORDER_CHANGE",
    170: "TEAMS_ADD",
    171: "TEAMS_JOINED_COUNT_CHANGE",
    172: "TEAMS_REMOVE",
    173: "TRADE_SETTINGS",
    174: "TRADE_SETTINGS_DEADLINE_CHANGE",
    175: "TRADE_SETTINGS_LIMIT_CHANGE",
    176: "TRADE_SETTINGS_REVISION_HOURS_CHANGE",
    177: "TRADE_SETTINGS_VOTES_REQ_CHANGE",
    178: "TRANSACTION_FREEAGENT_ADD",
    179: "TRANSACTION_FREEAGENT_DROP",
    180: "TRANSACTION_WAIVER_ADD",
    181: "TRANSACTION_WAIVER_DROP",
    182: "TRANSACTION_TRADE_ACCEPT",
    183: "TRANSACTION_TRADE_DECLINE",
    184: "TRANSACTION_TRADE_PROPOSAL",
    185: "TRANSACTION_TRADE_UPHOLD",
    186: "TRANSACTION_TRADE_VETO",
    187: "TRANSACTION_TRADE_PROCESSED",
    188: "TRANSACTION_ROSTER",
    189: "TRANSACTION_DRAFT",
    190: "TRANSACTION_DRAFT_TRADE",
    191: "TRANSACTION_FAILED_POSITIONLIMIT",
    192: "TRANSACTION_FAILED_TRADELOCK",
    193: "TRANSACTION_FAILED_NOTCLEAREDWAIVERS",
    194: "TRANSACTION_FAILED_ROSTERLOCK",
    195: "TRANSACTION_FAILED_LINEUPLOCK",
    196: "TRANSACTION_FAILED_TRADELIMIT",
    197: "TRANSACTION_FAILED_ACQUISITIONLIMIT",
    198: "TRANSACTION_FAILED_SLOTLIMIT",
    199: "TRANSACTION_FAILED_INELIGIBLESLOT",
    200: "TRANSACTION_FAILED_IRSLOT",
    201: "TRANSACTION_FAILED_ROSTERLIMIT",
    202: "TRANSACTION_FAILED_INVALIDPLAYERSOURCE",
    203: "TRANSACTION_FAILED_TRANSVALIDATIONFAILED",
    204: "TRANSACTION_FAILED_NOPERMISSION",
    205: "TRANSACTION_FAILED_INVALIDROSTER",
    206: "TRANSACTION_FAILED_CANCELTRANSACTION",
    207: "TRANSACTION_FAILED_CANCELACCEPTEDTRADE",
    208: "TRANSACTION_FAILED_UNDROPPABLEPLAYER",
    209: "TRANSACTION_FAILED_BADUNIVERSE",
    210: "TRANSACTION_FAILED_PLAYERALREADYDROPPED",
    211: "TRANSACTION_FAILED_TRADEPLAYERTOIR",
    212: "TRANSACTION_FAILED_DROPRESERVEDPLAYER",
    213: "TRANSACTION_FAILED_MATCHUPACQUISITIONLIMIT",
    214: "TRANSACTION_FAILED_AUCTIONBUDGETEXCEEDED",
    215: "TRANSACTION_FAILED_PLAYERNOTONROSTER",
    216: "TRANSACTION_FAILED_MINIMUMBID",
    217: "TRANSACTION_FAILED_INVALID_FORMAT",
    218: "SCHEDULE_SETTINGS_PLAYOFF_SEEDING_RULE_CHANGE",
    219: "ACQUISITION_SETTINGS_WAIVER_ORDER_RESET_ENABLED",
    220: "ACQUISITION_SETTINGS_WAIVER_ORDER_RESET_DISABLED",
    221: "ROSTER_SETTINGS_NOT_USING_UNDROPPABLES",
    222: "STATUS_COMPLETE_LEAGUE_SETUP",
    223: "TEAM_OWNER_LEAVE",
    224: "TRANSACTION_TRADE_ACCEPT_TRADE",
    225: "TRANSACTION_TRADE_ACCEPT_DROP",
    226: "TRANSACTION_TRADE_ACCEPT_DRAFT_TRADE",
    227: "TRANSACTION_TRADE_DECLINE_TRADE",
    228: "TRANSACTION_TRADE_DECLINE_DROP",
    229: "TRANSACTION_TRADE_DECLINE_DRAFT_TRADE",
    230: "TRANSACTION_TRADE_PROPOSAL_TRADE",
    231: "TRANSACTION_TRADE_PROPOSAL_DROP",
    232: "TRANSACTION_TRADE_PROPOSAL_DRAFT_TRADE",
    233: "TRANSACTION_TRADE_UPHOLD_TRADE",
    234: "TRANSACTION_TRADE_UPHOLD_DROP",
    235: "TRANSACTION_TRADE_UPHOLD_DRAFT_TRADE",
    236: "TRANSACTION_TRADE_VETO_TRADE",
    237: "TRANSACTION_TRADE_VETO_DROP",
    238: "TRANSACTION_TRADE_VETO_DRAFT_TRADE",
    239: "TRANSACTION_ROSTER_DROP",
    240: "TRANSACTION_TRADE_VETO_LM",
    241: "TRANSACTION_TRADE_VETO_LM_TRADE",
    242: "TRANSACTION_TRADE_VETO_LM_DROP",
    243: "TRANSACTION_TRADE_VETO_LM_DRAFT_TRADE",
    244: "TRANSACTION_TRADE_PROCESSED_TRADE",
    245: "TRANSACTION_TRADE_PROCESSED_DROP",
    246: "TRANSACTION_TRADE_PROCESSED_DRAFT_TRADE",
    247: "SCHEDULE_MATCHUP_ADJUSTMENT_CHANGE",
    252: "TRANSACTION_LIKELY_TO_TRADE",
    284: "TRANSACTION_TRADE_ACCEPT_ACQUISITION_BUDGET",
    286: "TRANSACTION_TRADE_PROPOSAL_ACQUISITION_BUDGET",
    290: "TRANSACTION_TRADE_PROCESSED_ACQUISITION_BUDGET",
}
"""ESPN's own table, as its web client carries it. The live feed also emits ids
it leaves out, each a post into league chat."""

_ROSTER_DROP = "TRANSACTION_ROSTER_DROP"

ACCEPTED = "TRANSACTION_TRADE_ACCEPT_TRADE"
LEAGUE_MANAGER_VETO = "TRANSACTION_TRADE_VETO_LM_TRADE"
VETOED = frozenset({"TRANSACTION_TRADE_VETO_TRADE", LEAGUE_MANAGER_VETO})
"""A veto by vote, written by the vote that meets the league's threshold and not
by one short of it, and a veto by the league manager."""

TRADE_EXECUTED = "TRANSACTION_TRADE_PROCESSED_TRADE"
"""A trade executing, whether its review ended or the league manager upheld it.
One message per player it moves."""

DRAFT_DATE = "DRAFT_SETTINGS_DATE_CHANGE"
TEAM_DIVISION = "TEAM_DIVISION_CHANGE"


@dataclass(frozen=True, slots=True)
class ActivityMessage:
    message_id: str
    event_type_id: int
    event: str | None
    """ESPN's own name for that type, and nothing for an id its table omits."""

    occurred_at: datetime | None
    author: str | None
    """The acting member's SWID, empty on events ESPN generated itself and on
    every message the history kept."""

    target_id: int | None
    """What the event is about: the player added, dropped or traded."""

    from_team_id: int | None
    to_team_id: int | None
    """A trade's two sides. An add or a drop puts the team that made it in
    `to`."""

    previous_value: str | None
    value: str | None
    """A setting's old and new value, in that setting's own encoding, where the
    two team fields would otherwise carry them: a count, an id, an epoch
    instant, or an abbreviation. Nothing outside a settings topic."""


@dataclass(frozen=True, slots=True)
class ActivityTopic:
    topic_id: str
    topic_type: str
    """ESPN's own token for what the topic carries."""

    occurred_at: datetime | None
    messages: tuple[ActivityMessage, ...]
    """One event usually writes one message, except a trade offer, which writes
    one per player it moves."""


def _instant(value: Any) -> datetime | None:
    return None if value is None else datetime.fromtimestamp(value / 1000, UTC)


def _message(payload: Mapping[str, Any], *, setting: bool) -> ActivityMessage:
    event_type_id = payload["messageTypeId"]
    event = EVENT_NAMES.get(event_type_id)
    teams: tuple[Any, Any] = (payload.get("from"), payload.get("to"))
    values: tuple[str | None, str | None] = (None, None)
    if setting:
        values = (_value(teams[0]), _value(teams[1]))
        teams = (None, None)
    elif event == _ROSTER_DROP:
        # A drop alone names its team under `for`, and puts the lineup slot the
        # player left and -1 where every other drop puts its teams.
        teams = (None, payload.get("for"))
    return ActivityMessage(
        message_id=payload["id"],
        event_type_id=event_type_id,
        event=event,
        occurred_at=_instant(payload.get("date")),
        author=payload.get("author"),
        target_id=payload.get("targetId"),
        from_team_id=teams[0],
        to_team_id=teams[1],
        previous_value=values[0],
        value=values[1],
    )


def _value(raw: Any) -> str | None:
    return None if raw is None else str(raw)


def _topic(payload: Mapping[str, Any]) -> ActivityTopic:
    return ActivityTopic(
        topic_id=payload["id"],
        topic_type=payload["type"],
        occurred_at=_instant(payload.get("date")),
        messages=tuple(
            _message(message, setting=payload["type"] == SETTINGS_TOPIC)
            for message in payload.get("messages") or ()
        ),
    )


def parse_activity(payload: Any) -> tuple[ActivityTopic, ...]:
    """Build the feed, in the order ESPN returned it."""
    topics = (payload or {}).get("topics")
    if topics is None:
        raise ValueError("no topics")
    return tuple(_topic(topic) for topic in topics)


def recorded_activity(
    topics: Iterable[Mapping[str, Any]],
) -> tuple[ActivityTopic, ...]:
    """Topics as the history keeps them, in no order. One that cannot be read
    is left out rather than failing the rest: the history never changes what
    it kept, so it would fail every read after it."""
    parsed = []
    for topic in topics:
        try:
            parsed.append(_topic(topic))
        except (KeyError, TypeError, ValueError) as failure:
            _logger.warning("topic unread", extra={"detail": repr(failure)})
    return tuple(parsed)


def activity_filter(*, limit: int, offset: int) -> dict[str, Any]:
    """The `X-Fantasy-Filter` body selecting which slice of the feed to return."""
    return {
        "topics": {
            "filterType": {"value": [TRANSACTION_TOPIC, SETTINGS_TOPIC]},
            "limit": limit,
            "offset": offset,
            # ESPN rejects a limit with no sort, and the sort decides which
            # topics the limit keeps rather than only their order.
            "sortMessageDate": {"sortPriority": 1, "sortAsc": False},
        }
    }


def settings_changes(
    feed: Iterable[ActivityTopic], *, since: datetime | None
) -> tuple[ActivityTopic, ...]:
    """The feed's settings changes, from `since` on where it names one."""
    return tuple(
        topic
        for topic in feed
        if topic.topic_type == SETTINGS_TOPIC
        and (
            since is None
            or (topic.occurred_at is not None and topic.occurred_at >= since)
        )
    )


def author_team(message: ActivityMessage, teams: Iterable[Team]) -> Team | None:
    """The team of the member who wrote `message`, or nothing for a member who
    holds none and for ESPN's own jobs."""
    return next((team for team in teams if message.author in team.owner_ids), None)


def describe_setting(
    message: ActivityMessage,
    *,
    team: Callable[[int], str],
    quote: Callable[[str], str],
) -> str:
    """One changed setting as a line of text. `team` names the team a division
    change moves, and `quote` marks a value that is not a number, which a
    member may have written, such as a team's new name."""
    name = message.event or f"setting {message.event_type_id}"
    if message.event == TEAM_DIVISION:
        # This one names the team moved, by id and by abbreviation, and the
        # division it moved to.
        moved = (
            "a team ESPN did not name"
            if message.target_id is None
            else team(message.target_id)
        )
        return f"{name}: {moved} to division {message.value}"
    previous, value = message.previous_value, message.value
    if message.event == DRAFT_DATE:
        previous, value = _instant_text(previous), _instant_text(value)
    else:
        previous, value = _marked(previous, quote), _marked(value, quote)
    return (
        f"{name}{'' if previous is None else f' from {previous}'}"
        f"{'' if value is None else f' to {value}'}"
    )


def _marked(value: str | None, quote: Callable[[str], str]) -> str | None:
    if value is None or value.removeprefix("-").isdigit():
        return value
    return quote(value)


def _instant_text(value: str | None) -> str | None:
    if value is None:
        return value
    moment = datetime.fromtimestamp(int(value) / 1000, UTC)
    return moment.strftime("%a %Y-%m-%d %H:%M UTC")
