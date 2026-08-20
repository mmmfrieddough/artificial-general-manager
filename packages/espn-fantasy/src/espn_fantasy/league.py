"""The league itself: where the season stands, and the rules it enforces."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

NO_LIMIT = -1
"""ESPN's sentinel for an unbounded count, which reads as a real cap if kept."""


@dataclass(frozen=True, slots=True)
class ScoringRule:
    stat_id: int
    points: float
    """Points per unit of the stat, for every position without an override."""

    position_overrides: Mapping[int, float]
    """Points for the named positions instead of `points`. Most of this
    league's rules score a defence this way and carry `points: 0.0`, so a
    scorer reading `points` alone gives defences nothing."""

    is_reverse: bool
    """ESPN's flag for a rule settled by league ranking rather than by the
    stat, which leaves `points` meaning something other than points per unit.
    No rule observed sets it."""


@dataclass(frozen=True, slots=True)
class RosterStructure:
    lineup_slot_counts: Mapping[int, int]
    """How many of each lineup slot a team carries, keyed by ESPN slot id.
    Slots the league does not use are present with a count of zero."""

    lineup_lock: str
    """ESPN's own token for when a started player locks."""

    uses_undroppable_list: bool
    """Whether ESPN may refuse a drop, which is what makes `Player.droppable`
    able to read false."""


@dataclass(frozen=True, slots=True)
class AcquisitionRules:
    acquisition_type: str
    """ESPN's own token, and the only field establishing whether the league has
    waivers at all rather than straight free agency. The waiver fields below
    stay populated whichever it reads."""

    waiver_order_reset: bool
    """True where the order is regenerated each period, false where a claiming
    team drops to last."""

    waiver_hours: int
    waiver_process_days: tuple[str, ...]
    """Day names, in ESPN's own spelling."""

    waiver_process_hour: int
    uses_acquisition_budget: bool
    acquisition_budget: int
    minimum_bid: int
    season_acquisition_limit: int | None
    """Nothing where the league sets no limit."""


@dataclass(frozen=True, slots=True)
class TradeRules:
    deadline: datetime
    max_trades: int | None
    """Nothing where the league sets no limit."""

    review_window_hours: int
    """How long a trade stays open to review once accepted. Zero is a value the
    write endpoint accepts, so it is not a sign that review is off."""

    veto_votes_required: int
    """Votes needed to overturn a trade. Independent of the review window: the
    two are separate integers and ESPN accepts combinations that no review mode
    describes, so neither one nor the pair reports which mode is configured.
    ESPN publishes no review-mode field anywhere in these settings."""


@dataclass(frozen=True, slots=True)
class League:
    league_id: int
    name: str
    season: int
    size: int
    scoring_type: str
    """ESPN's own token for how a matchup is decided."""

    current_scoring_period: int
    """The newest week ESPN has opened, which is the one a read of current
    players or matchups is about."""

    current_matchup_period: int
    first_scoring_period: int
    final_scoring_period: int
    playoff_team_count: int
    is_active: bool
    scoring_rules: tuple[ScoringRule, ...]
    roster: RosterStructure
    acquisition: AcquisitionRules
    trade: TradeRules


def _limit(value: int) -> int | None:
    return None if value == NO_LIMIT else value


def _scoring_rule(payload: Mapping[str, Any]) -> ScoringRule:
    return ScoringRule(
        stat_id=payload["statId"],
        points=payload["points"],
        position_overrides={
            int(position): points
            for position, points in payload["pointsOverrides"].items()
        },
        is_reverse=payload["isReverseItem"],
    )


def _roster(payload: Mapping[str, Any]) -> RosterStructure:
    return RosterStructure(
        lineup_slot_counts={
            int(slot): count for slot, count in payload["lineupSlotCounts"].items()
        },
        lineup_lock=payload["lineupLocktimeType"],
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
    status = payload.get("status") or {}
    scoring = settings.get("scoringSettings")
    if scoring is None:
        raise ValueError("no league settings")

    return League(
        league_id=payload["id"],
        name=settings["name"],
        season=payload["seasonId"],
        size=settings["size"],
        scoring_type=scoring["scoringType"],
        current_scoring_period=status["latestScoringPeriod"],
        current_matchup_period=status["currentMatchupPeriod"],
        first_scoring_period=status["firstScoringPeriod"],
        final_scoring_period=status["finalScoringPeriod"],
        playoff_team_count=settings["scheduleSettings"]["playoffTeamCount"],
        is_active=status["isActive"],
        scoring_rules=tuple(_scoring_rule(item) for item in scoring["scoringItems"]),
        roster=_roster(settings["rosterSettings"]),
        acquisition=_acquisition(settings["acquisitionSettings"]),
        trade=_trade(settings["tradeSettings"]),
    )
