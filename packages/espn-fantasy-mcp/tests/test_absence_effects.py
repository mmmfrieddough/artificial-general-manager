"""A missing teammate need not promote the player the caller is considering."""

import json
from datetime import timedelta
from pathlib import Path

import pytest
from fantasy_state import WEEK as WEEK_SPLIT
from fantasy_state import Fact
from synthetic import BEFORE_KICKOFF, SEASON, install
from test_backup_estimate_tool import (
    BACKUP,
    CLUB_LINES_NOW,
    FIGURES_NOW,
    PASSER,
    PPR,
    PROMOTED,
    PROMOTED_GAME,
    RECEIVER,
    STARTER,
    THIRD,
    WEEK,
    answering,
    carrying,
    club,
    future,
    line,
    rebuilt,
    result,
    rows,
)
from test_player_tools import entry, expecting, read_at, unprojected_week


@pytest.fixture(autouse=True)
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)
    expecting(monkeypatch, None)


def test_a_second_back_sitting_exposes_the_work_without_assigning_it_to_the_leader() -> (
    None
):
    asked = rows(
        answering(club()),
        STARTER,
        absences={str(WEEK): {"out_ids": [BACKUP], "beneficiary_id": STARTER}},
    )
    effect = asked[BACKUP]["absence_effects"][str(WEEK)]
    assert effect["reference_week"] == 4
    assert effect["backfield_work"]["targets"] == 7
    (competitor,) = effect["other_backs"]
    assert competitor["player"]["player_id"] == THIRD
    assert competitor["targets"] == 1
    assert effect["team_work"]["targets"] == 35
    assert effect["withdrawn_work"]["targets"] == 2
    (out,) = effect["absent"]
    assert out["change"] == -FIGURES_NOW[BACKUP]
    assert out["conditional"]["stats"]["carries"] == 0
    (lead,) = effect["teammates"]
    assert lead["ordinary"]["points"] == FIGURES_NOW[STARTER]
    assert out["reference_status"] == "played"
    assert lead["last_game"]["carries"] == 15
    assert lead["basis"] == "unresolved"
    assert lead["conditional"] is None and lead["change"] is None
    assert lead["note"]
    assert asked[STARTER]["if_out"] == []


def test_a_joint_loss_is_counted_once_and_does_not_bleed_into_the_next_week() -> None:
    asked = rows(
        answering(future(), scoring_items=PPR),
        STARTER,
        weeks=[6, 7],
        absences={
            "6": {"out_ids": [STARTER, BACKUP, STARTER]},
            "7": {"out_ids": [STARTER], "beneficiary_id": BACKUP},
        },
    )
    both, one = asked[STARTER]["absence_effects"].values()
    assert len(both["absent"]) == 2
    assert both["withdrawn_work"]["targets"] == 6
    assert all(p["conditional"] is None and p["note"] for p in both["teammates"])
    assert {p["player"]["player_id"] for p in both["teammates"]} == {
        THIRD,
        RECEIVER,
        PASSER,
    }
    (replacement,) = one["teammates"]
    assert replacement["basis"] == "rebuilt"
    assert replacement["conditional"]["points"] == pytest.approx(rebuilt())
    assert replacement["change"] == pytest.approx(rebuilt() - FIGURES_NOW[BACKUP])
    assert (
        replacement["conditional"]["stats"]["carries"]
        > replacement["ordinary"]["stats"]["carries"]
    )


def test_continuation_shows_the_last_game_only_once() -> None:
    players = club(then=PROMOTED, game=PROMOTED_GAME)
    for p in players:
        if p["id"] == STARTER:
            p["player"]["stats"].append(result(4, {}))
    row = rows(
        answering(players, scoring_items=PPR),
        STARTER,
        absences={str(WEEK): {"out_ids": [STARTER], "beneficiary_id": BACKUP}},
        include_absences=True,
        estimate_if_out=True,
        promotion_stats=["targets", "carries"],
    )[STARTER]
    (replacement,) = row["absence_effects"][str(WEEK)]["teammates"]
    (direct,) = row["if_out"]
    assert row["absence_effects"][str(WEEK)]["absent"][0]["reference_status"] == "sat"
    assert replacement["basis"] == "already promoted"
    assert replacement["conditional"]["points"] == direct["estimate"]
    assert replacement["prior_absences"] == direct["prior_absences"]
    assert replacement["prior_absences"][0]["actual"]["carries"] == 18


def test_unprojected_player_can_be_named_and_compared_in_a_joint_absence() -> None:
    players = club()
    for p in players:
        if p["id"] in (STARTER, BACKUP):
            p["player"]["stats"].extend(
                [result(2, {}), result(3, {} if p["id"] == STARTER else {"23": 3})]
            )
    players.append(
        entry(
            123,
            "Reserve",
            unprojected_week(WEEK),
            result(2, {"23": 8}),
            result(3, {"23": 7}),
            line(2, {24: 40}),
            line(3, {24: 35}),
        )
    )
    row = rows(
        answering(players),
        STARTER,
        absences={str(WEEK): {"out_ids": [STARTER, BACKUP], "beneficiary_id": 123}},
        include_absences=True,
    )[STARTER]
    (reserve,) = row["absence_effects"][str(WEEK)]["teammates"]
    assert reserve["ordinary"] is None and reserve["change"] is None
    assert reserve["basis"] == "unresolved"
    (prior,) = reserve["prior_absences"]
    assert prior["week"] == 2 and prior["projected_points"] == 4


def test_projected_receiver_gains_targets_at_his_own_rates_in_non_ppr() -> None:
    items = [
        {"statId": 42, "points": 0.1, "isReverseItem": False, "pointsOverrides": {}}
    ]
    players = club()
    players.extend(
        [
            entry(21, "Second", line(WEEK, {58: 8, 53: 4, 42: 60}, 6.0), position=3),
            entry(22, "Third WR", line(WEEK, {58: 4, 53: 3, 42: 32}, 3.2), position=3),
            entry(23, "Fourth", line(WEEK, {58: 2, 53: 1, 42: 10}, 1), position=3),
            entry(24, "Returner", line(WEEK, {101: 0.1}, 0.6), position=3),
        ]
    )
    row = rows(
        answering(players, scoring_items=items),
        21,
        absences={str(WEEK): {"out_ids": [21]}},
    )[21]
    effects = {
        e["player"]["player_id"]: e
        for e in row["absence_effects"][str(WEEK)]["teammates"]
    }
    assert effects[RECEIVER]["change"] is None
    assert effects[22]["basis"] == "target share"
    targets = 4 + 8 * 0.2386363636
    assert effects[22]["conditional"]["stats"]["targets"] == pytest.approx(targets)
    assert effects[22]["conditional"]["stats"]["receptions"] == pytest.approx(
        0.75 * targets
    )
    assert effects[22]["change"] == pytest.approx(targets * 0.8 - 3.2)
    assert effects[23]["conditional"]["stats"]["targets"] == pytest.approx(3.6)
    assert effects[24]["conditional"] is None


def test_a_recorded_withdrawal_shows_the_loss_even_if_it_arrived_a_poll_earlier() -> (
    None
):
    def fact(pid: int, yards: float | None) -> Fact:
        return Fact(
            "projections",
            (SEASON, pid, WEEK_SPLIT, WEEK),
            (json.dumps({24: yards}) if yards else None,),
        )

    at = BEFORE_KICKOFF - timedelta(hours=1)
    read_at(at - timedelta(days=1), fact(BACKUP, 70), fact(STARTER, 180))
    read_at(at - timedelta(minutes=5), fact(STARTER, 163.6))
    read_at(at, fact(BACKUP, None))
    players = club()
    for p in players:
        if p["id"] == BACKUP:
            p["player"]["stats"][1] = unprojected_week(WEEK)
    effect = rows(
        answering(players),
        BACKUP,
        absences={str(WEEK): {"out_ids": [BACKUP], "beneficiary_id": STARTER}},
    )[BACKUP]["absence_effects"][str(WEEK)]
    assert effect["withdrawn_work"]["carries"] == 0
    assert effect["absent"][0]["basis"] == "already priced"
    (lead,) = effect["teammates"]
    assert lead["basis"] == "already priced"
    assert lead["change"] == 0
    assert lead["before_pull"]["points"] == 18
    assert lead["observed_change"] == pytest.approx(-1.64)


def test_a_third_tight_end_gets_a_share_even_when_not_the_promoted_player() -> None:
    players = club()
    for pid, targets in [(41, 6.5), (42, 3.0), (43, 1.0)]:
        receiving = {
            58: targets,
            42: targets * 6,
            53: targets * 0.5,
            43: targets * 0.02,
            71: targets * 0.01,
            72: targets * 0.01,
        }
        players.append(
            entry(
                pid,
                f"Tight end {pid}",
                line(4, receiving, targets),
                line(WEEK, receiving, targets),
                position=4,
            )
        )
    row = rows(
        answering(players, scoring_items=PPR),
        41,
        absences={str(WEEK): {"out_ids": [41], "beneficiary_id": 43}},
        promotion_stats="all",
    )[41]
    (third,) = row["absence_effects"][str(WEEK)]["teammates"]
    assert third["ppr_rank"] == 3
    projected = third["conditional"]
    assert projected["stats"]["targets"] == pytest.approx(3)
    assert projected["stats"]["receptions"] == pytest.approx(1.5)
    assert projected["points"] == pytest.approx(1.8 + 1.5 + 0.36)


def test_a_named_unprojected_replacement_can_be_promoted() -> None:
    players = club()
    for p in players:
        if p["id"] == THIRD:
            p["player"]["stats"][1] = unprojected_week(WEEK)
    row = rows(
        answering(players, scoring_items=PPR),
        STARTER,
        absences={str(WEEK): {"out_ids": [STARTER], "beneficiary_id": THIRD}},
        replacement_ids={str(STARTER): THIRD},
    )[STARTER]
    (third,) = row["absence_effects"][str(WEEK)]["teammates"]
    assert third["ordinary"] is None
    assert (
        third["change"]
        == third["conditional"]["points"]
        == row["if_out"][0]["estimate"]
    )
    assert third["change"] > 0


def test_wrong_club_only_affects_that_week() -> None:
    row = rows(
        answering(future()),
        STARTER,
        weeks=[6, 7],
        absences={
            "6": {"out_ids": [STARTER], "beneficiary_id": 9999},
            "7": {"out_ids": [STARTER]},
        },
    )[STARTER]
    assert isinstance(row["absence_effects"]["6"], str)
    assert row["absence_effects"]["7"]["reference_week"] == 4


def test_non_ppr_ranking_cannot_promote_the_ppr_leader_after_an_rb2_loss() -> None:
    now = {**CLUB_LINES_NOW, STARTER: carrying(8, 6), BACKUP: carrying(11, 2)}
    figures = {i: s.get(24, 0) * 0.1 for i, s in now.items()}
    row = rows(
        answering(club(now=now, figures=figures)),
        BACKUP,
        estimate_if_out=True,
        absences={str(WEEK): {"out_ids": [BACKUP], "beneficiary_id": STARTER}},
    )[BACKUP]
    assert row["if_out"][0]["replacement"]["player_id"] == STARTER
    effect = row["absence_effects"][str(WEEK)]
    assert effect["absent"][0]["ppr_rank"] == 2
    assert effect["teammates"][0]["basis"] == "unresolved"
