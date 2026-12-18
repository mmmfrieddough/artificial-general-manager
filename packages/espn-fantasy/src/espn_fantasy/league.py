"""The league itself: where the season stands, and the rules it enforces."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from .stats import stat_name

NO_LIMIT = -1
"""ESPN's sentinel for an unbounded count, which reads as a real cap if kept."""

NO_WAIVERS = "FREEAGENCY"
"""The acquisition type of a league where an available player is taken
outright."""

WAIVER_ACQUISITION_TYPES = frozenset({"WAIVERS_TRADITIONAL", "WAIVERS_CONTINUOUS"})
"""The acquisition types under which a player is claimed rather than added.
They differ in when a player reaches waivers, not in how a claim is settled."""

BENCH_SLOT = 20
INJURED_RESERVE_SLOT = 21
NON_STARTING_SLOTS = frozenset({BENCH_SLOT, INJURED_RESERVE_SLOT})
"""The lineup slots that hold a player without starting one."""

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


def slot_name(names: Mapping[int, str], slot_id: int) -> str:
    """The league's name for a slot, or the id spelled out where it has none.

    Every surface that shows a slot spells an undecoded one the same way, so a
    reader meeting `slot 22` anywhere learns the same thing about it.
    """
    return names.get(slot_id, f"slot {slot_id}")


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

    position_limits: Mapping[int, int | None]
    """The most players of each position a roster may hold, keyed by ESPN's
    `defaultPositionId` rather than by slot. Nothing where the league sets no
    limit."""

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

    @property
    def roster_capacity(self) -> int:
        """How many players the team may hold at once. Injured reserve is out:
        a player there is held without occupying one of these places."""
        return sum(
            count
            for slot, count in self.lineup_slot_counts.items()
            if slot != INJURED_RESERVE_SLOT
        )


@dataclass(frozen=True, slots=True)
class AcquisitionRules:
    acquisition_type: str
    """ESPN's own token, and the only field saying whether the league has
    waivers at all rather than straight free agency. The waiver fields below
    stay populated either way."""

    waiver_order_reset: bool
    """True where the order is also rebuilt from the reverse of the playoff
    seeding as each fantasy week opens. A claiming team drops to last either
    way."""

    waiver_hours: int
    """How long a player sits on waivers, a duration rather than an hour of day."""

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

    locks_teams_not_eligible_for_place: int | None
    """The place behind the league's playoff transaction lock: a team out of
    contention that is not eligible for it may not add, drop or trade in the
    playoff weeks. Nothing where the league locks no team."""

    def has_waivers(self) -> bool:
        """Whether a player is claimed here rather than taken outright.

        Refused rather than guessed where ESPN reports a type nothing here
        decodes, since every field around it stays populated either way and
        answering from those would describe a league that works differently.
        """
        if self.acquisition_type == NO_WAIVERS:
            return False
        if self.acquisition_type not in WAIVER_ACQUISITION_TYPES:
            raise ValueError(
                f"'{self.acquisition_type}' is not an acquisition type this "
                "decodes, so whether the league claims a player at all cannot "
                "be established"
            )
        return True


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


SLOT_POINTS = "SLOT_POINTS"
STAT_POINTS = "STAT_POINTS"

HEAD_TO_HEAD_POINTS = "H2H_POINTS"


@dataclass(frozen=True, slots=True)
class TieRule:
    rule: str
    """ESPN's own token for how a tied matchup is decided."""

    compares: str | None
    """The lineup slot under `SLOT_POINTS` or the stat under `STAT_POINTS`,
    by name, and nothing under any other rule."""

    def describe(self) -> str:
        return self.rule if self.compares is None else f"{self.rule} {self.compares}"


@dataclass(frozen=True, slots=True)
class StandingsRules:
    seeding_tiebreaker: str
    """ESPN's token for the criterion a League Manager picked to separate
    teams tied on record. It is the one configurable step: ESPN's fixed
    sequence follows it."""

    matchup_tie: TieRule
    playoff_matchup_tie: TieRule
    playoff_reseed: bool
    consolation_ladder: bool
    """Whether the teams that miss the playoffs play a consolation ladder
    through the playoff weeks."""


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
    standings: StandingsRules

    @property
    def ranks_on_record(self) -> bool:
        """Whether the standings are a won-lost record. The all-play formats
        rank on something no record bounds."""
        return self.scoring_type == HEAD_TO_HEAD_POINTS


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
        position_limits={
            int(position): _limit(limit)
            for position, limit in payload["positionLimits"].items()
        },
        lineup_lock=payload["lineupLocktimeType"],
        roster_lock=payload["rosterLocktimeType"],
        uses_undroppable_list=payload["isUsingUndroppableList"],
    )


def _acquisition(payload: Mapping[str, Any]) -> AcquisitionRules:
    return AcquisitionRules(
        acquisition_type=payload["acquisitionType"],
        waiver_order_reset=payload["waiverOrderReset"],
        waiver_hours=payload["waiverHours"],
        uses_acquisition_budget=payload["isUsingAcquisitionBudget"],
        acquisition_budget=payload["acquisitionBudget"],
        minimum_bid=payload["minimumBid"],
        season_acquisition_limit=_limit(payload["acquisitionLimit"]),
        matchup_acquisition_limit=_limit(payload["matchupAcquisitionLimit"]),
        matchup_limit_per_scoring_period=payload["matchupLimitPerScoringPeriod"],
        locks_teams_not_eligible_for_place=(
            payload["finalPlaceTransactionEligible"]
            if payload["transactionLockingEnabled"]
            else None
        ),
    )


def _trade(payload: Mapping[str, Any]) -> TradeRules:
    return TradeRules(
        deadline=datetime.fromtimestamp(payload["deadlineDate"] / 1000, UTC),
        max_trades=_limit(payload["max"]),
        review_window_hours=payload["revisionHours"],
        veto_votes_required=payload["vetoVotesRequired"],
    )


def _tie_rule(rule: str, by: int) -> TieRule:
    if rule == SLOT_POINTS:
        return TieRule(rule=rule, compares=slot_name(LINEUP_SLOT_NAMES, by))
    if rule == STAT_POINTS:
        return TieRule(rule=rule, compares=stat_name(by))
    return TieRule(rule=rule, compares=None)


def _standings(
    schedule: Mapping[str, Any], scoring: Mapping[str, Any]
) -> StandingsRules:
    return StandingsRules(
        seeding_tiebreaker=schedule["playoffSeedingRule"],
        matchup_tie=_tie_rule(scoring["matchupTieRule"], scoring["matchupTieRuleBy"]),
        playoff_matchup_tie=_tie_rule(
            scoring["playoffMatchupTieRule"], scoring["playoffMatchupTieRuleBy"]
        ),
        playoff_reseed=schedule["playoffReseed"],
        consolation_ladder=not schedule["consolationLadderDisabled"],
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
        standings=_standings(settings["scheduleSettings"], scoring),
    )


def recorded_league(
    *,
    league_id: int,
    season: int,
    scoring_period: int,
    settings: Mapping[str, Any],
    status: Mapping[str, Any],
) -> League:
    """The league as the history keeps it: `mSettings`' `settings` and
    `status`, and the scoring period ESPN named in the read that kept them."""
    return parse_league(
        {
            "id": league_id,
            "seasonId": season,
            "scoringPeriodId": scoring_period,
            "settings": settings,
            "status": status,
        }
    )
