"""The league itself: where the season stands, and the rules it enforces."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

NO_LIMIT = -1
"""ESPN's sentinel for an unbounded count, which reads as a real cap if kept."""

NON_STARTING_SLOTS = frozenset({20, 21})
"""The lineup slots that hold a player without starting one: bench and injured
reserve."""

LINEUP_SLOT_NAMES: Mapping[int, str] = {
    0: "QB",
    2: "RB",
    3: "RB/WR",
    4: "WR",
    5: "WR/TE",
    6: "TE",
    7: "OP",
    16: "D/ST",
    17: "K",
    20: "Bench",
    21: "IR",
    23: "FLEX",
}
"""ESPN's abbreviation for each slot whose admitted positions have been decoded,
so a slot ESPN defines and this does not name is unknown rather than unused.
`OP` admits a quarterback and `FLEX` does not."""


@dataclass(frozen=True, slots=True)
class ScoringRule:
    stat_id: int
    points: float
    """Points per unit of the stat, for every position without an override."""

    points_overrides: Mapping[int, float]
    """Points for one id instead of `points`, `16` for a defence in ESPN's
    position and slot spaces alike. Most rules score a defence this way and
    leave `points` at zero, so `points` alone gives those positions nothing."""

    is_reverse: bool
    """ESPN's flag for a rule settled by league ranking rather than by the
    stat, which leaves `points` meaning something other than points per unit."""


@dataclass(frozen=True, slots=True)
class RosterStructure:
    lineup_slot_counts: Mapping[int, int]
    """How many of each lineup slot a team carries, keyed by ESPN slot id.
    Slots the league does not use are present with a count of zero."""

    lineup_slot_names: Mapping[int, str]
    """`LINEUP_SLOT_NAMES` whatever the league fields: ESPN sends no names
    beside the counts above."""

    lineup_lock: str
    """ESPN's own token for when a started player locks."""

    roster_lock: str
    """ESPN's own token for when the roster itself locks, which a league may set
    coarser than the lineup lock beside it."""

    uses_undroppable_list: bool

    @property
    def starting_slot_counts(self) -> Mapping[int, int]:
        """The slots that score, keyed by slot id."""
        return {
            slot: count
            for slot, count in self.lineup_slot_counts.items()
            if count and slot not in NON_STARTING_SLOTS
        }


@dataclass(frozen=True, slots=True)
class AcquisitionRules:
    acquisition_type: str
    """ESPN's own token, and the only field saying whether the league has
    waivers at all rather than straight free agency. The waiver fields below
    stay populated either way."""

    waiver_order_reset: bool
    """True where the order is regenerated each period, false where a claiming
    team drops to last."""

    waiver_hours: int
    """How long a player sits on waivers, a duration rather than an hour of day."""

    waiver_process_days: tuple[str, ...]
    """Day names, in ESPN's own spelling."""

    waiver_process_hour: int
    """Which hour of those days claims process, in a zone ESPN does not state,
    so this does not yield a moment on its own."""

    uses_acquisition_budget: bool
    acquisition_budget: int
    minimum_bid: int
    season_acquisition_limit: int | None
    """Nothing where the league sets no limit."""

    matchup_acquisition_limit: int | None
    """The cap that binds a single week rather than the season. Nothing where
    the league sets no limit."""

    matchup_limit_per_scoring_period: bool
    """Whether that cap is spent per scoring period or per matchup period,
    which differ wherever a matchup covers more than one week."""


@dataclass(frozen=True, slots=True)
class TradeRules:
    deadline: datetime
    max_trades: int | None
    """Nothing where the league sets no limit."""

    review_window_hours: int
    """How long a trade stays open to review once accepted. Zero is a setting a
    league can hold rather than a sign that review is off."""

    veto_votes_required: int
    """Independent of the review window beside it: ESPN reports no review mode,
    and this pair does not encode one."""


@dataclass(frozen=True, slots=True)
class WaiverStatus:
    """Where waiver processing has actually got to, as against the settings in
    `AcquisitionRules` that schedule it.

    Every field is nullable because none of them is worth failing a league read
    over: this is what the league says about itself, and the reads that carry it
    are the ones a connection check and every league question run through.
    """

    last_execution: datetime | None
    """When claims last processed. Nothing before the first run of a season."""

    runs: Mapping[datetime, int]
    """How many transactions each run processed, keyed by the run's own
    timestamp. ESPN writes an entry only for a run that had something to do, so
    an empty map is a league whose runs have all been idle rather than one that
    has never run."""

    order_edited: bool | None
    """Whether a commissioner has hand-edited the waiver order."""

    transaction_scoring_period: int | None
    """The period a transaction filed now counts against."""


@dataclass(frozen=True, slots=True)
class League:
    league_id: int
    name: str
    season: int
    size: int
    """The team count the league is configured for, which is a cap rather than
    a count of the teams present."""

    scoring_type: str
    """ESPN's own token for how a matchup is decided."""

    current_scoring_period: int
    """The week this read is scoped to, and the one to ask other reads for."""

    current_matchup_period: int
    first_scoring_period: int
    final_scoring_period: int
    playoff_team_count: int
    is_active: bool
    scoring_rules: tuple[ScoringRule, ...]
    roster: RosterStructure
    acquisition: AcquisitionRules
    trade: TradeRules
    waiver_status: WaiverStatus


def _limit(value: float) -> int | None:
    return None if value == NO_LIMIT else int(value)


def _scoring_rule(payload: Mapping[str, Any]) -> ScoringRule:
    return ScoringRule(
        stat_id=payload["statId"],
        points=payload["points"],
        points_overrides={
            int(key): points for key, points in payload["pointsOverrides"].items()
        },
        is_reverse=payload["isReverseItem"],
    )


def _roster(payload: Mapping[str, Any]) -> RosterStructure:
    return RosterStructure(
        lineup_slot_counts={
            int(slot): count for slot, count in payload["lineupSlotCounts"].items()
        },
        lineup_slot_names=LINEUP_SLOT_NAMES,
        lineup_lock=payload["lineupLocktimeType"],
        roster_lock=payload["rosterLocktimeType"],
        uses_undroppable_list=payload["isUsingUndroppableList"],
    )


def _acquisition(payload: Mapping[str, Any]) -> AcquisitionRules:
    return AcquisitionRules(
        acquisition_type=payload["acquisitionType"],
        waiver_order_reset=payload["waiverOrderReset"],
        waiver_hours=payload["waiverHours"],
        waiver_process_days=tuple(payload["waiverProcessDays"]),
        waiver_process_hour=payload["waiverProcessHour"],
        uses_acquisition_budget=payload["isUsingAcquisitionBudget"],
        acquisition_budget=payload["acquisitionBudget"],
        minimum_bid=payload["minimumBid"],
        season_acquisition_limit=_limit(payload["acquisitionLimit"]),
        matchup_acquisition_limit=_limit(payload["matchupAcquisitionLimit"]),
        matchup_limit_per_scoring_period=payload["matchupLimitPerScoringPeriod"],
    )


def _waiver_status(payload: Mapping[str, Any]) -> WaiverStatus:
    last_execution = payload.get("waiverLastExecutionDate")
    return WaiverStatus(
        last_execution=(
            None
            if last_execution is None
            else datetime.fromtimestamp(last_execution / 1000, UTC)
        ),
        # Absent until a run processes something, rather than empty.
        runs={
            datetime.fromisoformat(run): count
            for run, count in (payload.get("waiverProcessStatus") or {}).items()
        },
        order_edited=payload.get("isWaiverOrderEdited"),
        transaction_scoring_period=payload.get("transactionScoringPeriod"),
    )


def _trade(payload: Mapping[str, Any]) -> TradeRules:
    return TradeRules(
        deadline=datetime.fromtimestamp(payload["deadlineDate"] / 1000, UTC),
        max_trades=_limit(payload["max"]),
        review_window_hours=payload["revisionHours"],
        veto_votes_required=payload["vetoVotesRequired"],
    )


def parse_league(payload: Any) -> League:
    """Build the league record from `mSettings`.

    A body carrying no view at all still answers with a `settings` object, but
    one holding the league name alone, so an unhonoured view shows as a missing
    sub-object rather than as a missing `settings` key.
    """
    payload = payload or {}
    settings = payload.get("settings") or {}
    scoring = settings.get("scoringSettings")
    status = payload.get("status")
    if scoring is None or status is None:
        raise ValueError("no league settings or status")

    return League(
        league_id=payload["id"],
        name=settings["name"],
        season=payload["seasonId"],
        size=settings["size"],
        scoring_type=scoring["scoringType"],
        current_scoring_period=payload["scoringPeriodId"],
        current_matchup_period=status["currentMatchupPeriod"],
        first_scoring_period=status["firstScoringPeriod"],
        final_scoring_period=status["finalScoringPeriod"],
        playoff_team_count=settings["scheduleSettings"]["playoffTeamCount"],
        is_active=status["isActive"],
        scoring_rules=tuple(_scoring_rule(item) for item in scoring["scoringItems"]),
        roster=_roster(settings["rosterSettings"]),
        acquisition=_acquisition(settings["acquisitionSettings"]),
        trade=_trade(settings["tradeSettings"]),
        waiver_status=_waiver_status(status),
    )
