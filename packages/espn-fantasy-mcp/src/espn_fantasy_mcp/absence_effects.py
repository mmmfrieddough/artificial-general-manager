"""One week's changes across an NFL offense if the named players sit."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Literal

from espn_fantasy import NflGame, NflSeasonSchedule, Player, StatLine
from fantasy_engine.projection_model import skill_points
from fantasy_engine.promoted_line import ATTEMPTS, CARRIES, TARGETS, Played
from fantasy_engine.scoring import ScoringRule as Rule
from fantasy_engine.teammate_work import extra_targets
from fantasy_mcp import NamedPlayer
from fantasy_state import PulledWeek, WeeklyChange, league_points, pulled
from pydantic import Field

from .estimates import POSITIONS, Absence, Basis, OutEstimate, prior_absences
from .player_stats import Revision, figures

DEFAULT_STATS = (ATTEMPTS, CARRIES, TARGETS, 53, 24, 42, 25, 43)


@dataclass(frozen=True)
class AbsenceRequest:
    out_ids: Annotated[list[int], Field(min_length=1)]
    beneficiary_id: int | None = None


@dataclass(frozen=True)
class Conditional:
    points: float
    stats: Mapping[str, float] | None


ReferenceStatus = Literal["played", "sat", "projected only", "unknown"]
EffectBasis = Basis | Literal["out", "already priced", "target share", "unresolved"]


@dataclass(frozen=True)
class Effect:
    player: NamedPlayer
    ppr_rank: int | None
    ordinary: Revision | None
    conditional: Conditional | None
    change: float | None
    basis: EffectBasis
    note: str | None
    reference_status: ReferenceStatus
    last_game: Played | None
    prior_absences: tuple[Absence, ...] | None
    before_pull: Revision | None
    observed_change: float | None


@dataclass(frozen=True)
class Back:
    player: NamedPlayer
    carries: float
    targets: float
    last_game: Played | None


@dataclass(frozen=True)
class AbsenceEffects:
    reference_week: int | None
    team_work: Played
    backfield_work: Played
    other_backs: tuple[Back, ...]
    withdrawn_work: Played
    pulled_at: datetime | None
    absent: tuple[Effect, ...]
    teammates: tuple[Effect, ...]


def _work(lines: Sequence[Mapping[int, float]]) -> Played:
    return Played(
        targets=sum(line.get(TARGETS, 0.0) for line in lines),
        carries=sum(line.get(CARRIES, 0.0) for line in lines),
        attempts=sum(line.get(ATTEMPTS, 0.0) for line in lines),
    )


@dataclass(frozen=True)
class Scenario:
    season: int
    week: int
    request: AbsenceRequest
    club: Mapping[int, Player]
    game: NflGame | None
    previous: Mapping[int, Player]
    played: Mapping[int, Played]
    pulls: Mapping[tuple[int, int], PulledWeek]

    @property
    def reference(self) -> int | None:
        return self.game.scoring_period if self.game else None

    def reference_status(self, pid: int) -> ReferenceStatus:
        if pid in self.played:
            return "played"
        player = self.previous.get(pid)
        if player and self.game:
            week = self.game.scoring_period
            result = player.weekly_result(season=self.season, scoring_period=week)
            if (
                result
                and result.game_id == self.game.game_id
                and result.pro_team_id == self.club[pid].pro_team_id
                and not result.components
            ):
                return "sat"
            if (
                result
                and result.pro_team_id
                and result.pro_team_id != self.club[pid].pro_team_id
            ):
                return "unknown"
            line = player.pregame_projection(season=self.season, scoring_period=week)
            if line and line.components:
                return "projected only"
        return "unknown"

    def projection(self, pid: int) -> StatLine | None:
        return self.club[pid].pregame_projection(
            season=self.season, scoring_period=self.week
        )

    def line(self, pid: int) -> Mapping[int, float]:
        projection = self.projection(pid)
        return projection.components if projection else {}

    def points(self, pid: int) -> float | None:
        projection = self.projection(pid)
        return projection.points if projection else None

    @property
    def absent(self) -> tuple[int, ...]:
        return tuple(dict.fromkeys(self.request.out_ids))

    @property
    def missing(self) -> tuple[int, ...]:
        """Only work ESPN has yet to remove. A token after a recorded
        withdrawal is already priced, even if it still scores a few points."""
        return tuple(
            pid
            for pid in self.absent
            if ((self.points(pid) or 0) > 0 or skill_points(self.line(pid)) > 0)
            and self.withdrawal(pid) is None
        )

    @property
    def single(self) -> int | None:
        missing = self.missing
        return missing[0] if len(missing) == 1 else None

    def priced(self, pid: int) -> bool:
        result = self.club[pid].weekly_result(
            season=self.season, scoring_period=self.week
        )
        return self.withdrawal(pid) is not None or (
            result is not None
            and not result.components
            and result.pro_team_id == self.club[pid].pro_team_id
        )

    def withdrawal(self, pid: int) -> PulledWeek | None:
        previous = self.pulls.get((pid, self.week))
        return (
            previous if previous and pulled(self.points(pid), previous.points) else None
        )

    def effects(
        self,
        *,
        nfl: NflSeasonSchedule,
        rules: Mapping[int, Rule],
        named: Callable[[Player], NamedPlayer],
        stats: tuple[int, ...] | None,
        history: Mapping[int, Player] | None,
        changes: Sequence[WeeklyChange],
        promotion: OutEstimate | None,
        reason: str | None,
    ) -> AbsenceEffects:
        missing = self.missing
        starter = self.single
        game = nfl.team_week(self.club[self.absent[0]].pro_team_id, self.week).game
        # League scoring can reverse the PPR order used to measure these
        # roles, even making a backup look like the starter.
        ppr = {pid: skill_points(self.line(pid)) for pid in self.club}
        ranks = {
            pid: 1
            + sum(
                other.default_position_id == self.club[pid].default_position_id
                and ppr[i] > points
                for i, other in self.club.items()
            )
            for pid, points in ppr.items()
            if points > 0
        }
        at = max(
            (old.pulled_at for pid in self.absent if (old := self.withdrawal(pid))),
            default=None,
        )
        # Changes arrive oldest first per player. Skip the last 15 minutes
        # because teammates' updates can precede the withdrawal by a few polls.
        before = {
            item.player_id: item.stats or {}
            for item in changes
            if at is not None and item.seen_at < at - 15 * 60
        }

        def effect(pid: int) -> Effect:
            player = self.club[pid]
            position = player.default_position_id
            ordinary = self.line(pid)
            points = self.points(pid) or 0.0
            current = Revision(points, figures(ordinary, stats)) if ordinary else None

            basis: EffectBasis = "unresolved"
            conditional = None
            note = None
            if game is None:
                note = "No scheduled game this week."
            elif pid in missing:
                basis = "out"
                conditional = Conditional(0.0, figures({}, stats))
            elif pid in self.absent or not missing:
                priced = (
                    self.priced(pid)
                    if pid in self.absent
                    else all(self.priced(i) for i in self.absent)
                )
                if priced:
                    basis = "already priced"
                    conditional = Conditional(points, figures(ordinary, stats))
                else:
                    note = "No positive projection to withdraw. ESPN may never have projected the absent player."
            elif starter is None:
                note = "No measured joint allocation for overlapping absences."
            elif (
                promotion
                and promotion.replacement.player_id == pid
                and ranks.get(starter) == 1
                and (
                    promotion.named_by == "requested"
                    or position == 1
                    or ranks.get(pid) == 2
                )
            ):
                basis = promotion.basis
                note = promotion.doubt
                if promotion.line is None:
                    conditional = Conditional(promotion.estimate, None)
                    note = "Only a points adjustment is available for an already promoted QB."
                elif promotion.line.points < promotion.estimate:
                    conditional = Conditional(points, figures(ordinary, stats))
                    note = "Ordinary projection sets the floor." + (
                        f" {note}" if note else ""
                    )
                else:
                    conditional = Conditional(promotion.estimate, promotion.line.stats)
            elif not (
                ordinary.get(TARGETS) or ordinary.get(CARRIES) or ordinary.get(ATTEMPTS)
            ):
                note = "No ordinary workload. A new role cannot be assigned from the withdrawn work."
            elif self.club[starter].default_position_id != position:
                note = "No reliable change across positions."
            elif (
                rebuilt := extra_targets(
                    POSITIONS[position],
                    missing_rank=ranks.get(starter, 0),
                    player_rank=ranks.get(pid, 0),
                    withdrawn=self.line(starter).get(TARGETS, 0.0),
                    ordinary=ordinary,
                )
            ) is not None:
                conditional = Conditional(
                    league_points(rebuilt, rules, position), figures(rebuilt, stats)
                )
                basis = "target share"
                note = "Estimated at his own receiving rates. Small sample, with no calibrated range."
            elif position == 2 and ranks.get(starter) == 2 and ranks.get(pid) == 1:
                note = "The lead back gained a median 0.01 PPR points in 11 RB2 withdrawals. New backs appeared in six. No reliable individual change."
            else:
                note = (
                    reason
                    if ranks.get(starter) == 1 and reason
                    else "No reliable allocation to this role."
                )
            prior = None
            if history is not None and self.reference and pid not in self.absent:
                prior = prior_absences(
                    history,
                    absent=self.absent,
                    beneficiary=pid,
                    through=self.reference,
                    season=self.season,
                    nfl=nfl,
                    rules=rules,
                    stats=stats,
                )
            old = (
                Revision(
                    league_points(before[pid], rules, position),
                    figures(before[pid], stats),
                )
                if pid in before
                else None
            )
            estimate = conditional.points if conditional else None
            return Effect(
                player=named(player),
                ppr_rank=ranks.get(pid),
                ordinary=current,
                conditional=conditional,
                change=estimate - points if estimate is not None else None,
                basis=basis,
                note=note,
                reference_status=self.reference_status(pid),
                last_game=self.played.get(pid),
                prior_absences=prior,
                before_pull=old,
                observed_change=points - old.points if old else None,
            )

        focus = self.request.beneficiary_id
        return AbsenceEffects(
            reference_week=self.reference,
            team_work=_work([self.line(i) for i in self.club]),
            backfield_work=_work(
                [
                    self.line(i)
                    for i, p in self.club.items()
                    if p.default_position_id == 2
                ]
            ),
            other_backs=tuple(
                Back(
                    named(p),
                    self.line(i).get(CARRIES, 0.0),
                    self.line(i).get(TARGETS, 0.0),
                    self.played.get(i),
                )
                for i, p in self.club.items()
                if focus is not None
                and i != focus
                and i not in self.absent
                and p.default_position_id == 2
                and (self.line(i) or i in self.played)
            ),
            withdrawn_work=_work([self.line(i) for i in missing]),
            pulled_at=datetime.fromtimestamp(int(at), UTC) if at is not None else None,
            absent=tuple(effect(i) for i in self.absent),
            teammates=tuple(
                effect(i)
                for i in self.club
                if i not in self.absent
                and (
                    i == focus
                    if focus is not None
                    else self.line(i)
                    or i in self.played
                    or before.get(i)
                    or (promotion and promotion.replacement.player_id == i)
                )
            ),
        )
