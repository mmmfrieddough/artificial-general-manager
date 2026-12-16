"""A step read as landed before it has, which the estimate would then leave
out, or as still to come after it has, which it would apply twice."""

from fantasy_engine.projection_model import (
    DST_BASE,
    Defence,
    Inputs,
    Season,
    Team,
    Unit,
)
from fantasy_engine.projection_steps import (
    BEFORE,
    OVER,
    SETTLED,
    Change,
    Pass,
    full_passes,
    kickers_rerated,
    moved_defences,
    rerated,
    retyped,
    steps,
)
from fantasy_engine.projection_update import Pending

KICKOFF = 1.8e9
WEEK = 1
CLUBS = range(1, 33)


def season(late: tuple[int, ...] = ()) -> Season:
    """Thirty-two clubs, each with a kicker (its id) and a D/ST, playing in
    weeks 1 and 2, all at once each week but the `late` clubs, a day later."""
    teams: dict[str, Team] = {}
    for club in CLUBS:
        opponent = club + 1 if club % 2 else club - 1
        home, away = (club, opponent) if club % 2 else (opponent, club)
        start = KICKOFF + (86400.0 if club in late else 0.0)
        teams[str(club)] = {
            "abbrev": f"C{club}",
            "games": {
                str(week): [
                    ((start + (week - 1) * 604800.0) * 1000.0, home, away, False)
                ]
                for week in (1, 2)
            },
        }
    players = {str(club): (f"K{club}", 5) for club in CLUBS}
    return Season({"season": 2026, "players": players, "rows": [], "teams": teams})


def inputs(
    levels: dict[int, float],
    d: dict[int, float],
    d_r: dict[int, float],
    d_c: float = 0.0,
    q: float = 0.0,
) -> Inputs:
    units: dict[tuple[int, int], Unit] = {
        (c, 100 + c): {"weeks_fit": 3, "a": a, "m": 1.0} for c, a in levels.items()
    }
    defs: dict[int, Defence] = {
        c: {"D": d[c], "dR": d_r[c], "dC": d_c, "dY": 0.0} for c in CLUBS
    }
    return {
        "units": units,
        "defs": defs,
        "rec": {},
        "ypc": {},
        "rw": {},
        "phi": {},
        "kret": {},
        "pret": {},
        "kickers": {
            (c, c): {"q": 0.8 + c / 100 + q, "home": None, "away": None} for c in CLUBS
        },
        "cw": {},
        "dst": {},
        "dst_line_rank": {},
    }


def rewrites(at: float, week: int = 2, clubs: range = CLUBS) -> list[Change]:
    """A pass's rewrites of every kicker and D/ST line, a second apart."""
    out = []
    for i, club in enumerate(clubs):
        out.append(Change(club, week, at + i))
        out.append(Change(DST_BASE - club, week, at + i))
    return out


def test_a_full_pass_rewrites_most_kickers_and_defences_within_minutes() -> None:
    later = KICKOFF + 5 * 3600.0
    found = full_passes(rewrites(later), season())
    assert found == [Pass(later, later + 31)]


def test_a_handful_of_rewrites_or_one_split_by_a_long_pause_is_no_full_pass() -> None:
    later = KICKOFF + 5 * 3600.0
    few = rewrites(later, clubs=range(1, 20))
    split = rewrites(later, clubs=range(1, 17)) + rewrites(
        later + 1800.0, clubs=range(17, 33)
    )
    assert full_passes(few, season()) == []
    assert full_passes(split, season()) == []


def test_rewrites_of_the_week_in_progress_do_not_count() -> None:
    later = KICKOFF + 5 * 3600.0
    assert full_passes(rewrites(later, week=1), season()) == []


ZERO = {c: 0.0 for c in CLUBS}
LEVELS = {c: 2.0 + c / 1000.0 for c in CLUBS}


def test_a_rerating_moves_every_defence_yardage_number() -> None:
    moved = {c: 0.01 * c for c in CLUBS}
    assert rerated(inputs(LEVELS, ZERO, ZERO), inputs(LEVELS, ZERO, moved))
    assert not rerated(inputs(LEVELS, ZERO, ZERO), inputs(LEVELS, ZERO, ZERO))


def test_a_review_types_a_level_for_a_club_the_pass_did_not_take_in() -> None:
    before = inputs(LEVELS, ZERO, ZERO)
    after = inputs({**LEVELS, 5: 2.3}, ZERO, ZERO)
    assert retyped(before, after, taken_in={1, 2})
    assert not retyped(before, after, taken_in={5})


def test_a_kicker_rerating_moves_most_kickers_skill() -> None:
    before = inputs(LEVELS, ZERO, ZERO)
    assert kickers_rerated(before, inputs(LEVELS, ZERO, ZERO, q=0.002))
    assert not kickers_rerated(before, inputs(LEVELS, ZERO, ZERO, q=1e-9))


def test_only_defences_off_the_common_rescaling_moved() -> None:
    d = {c: 0.1 * (c % 7) - 0.3 for c in CLUBS}
    # Every defence rescaled by 1.01 plus 0.02, and two moved besides.
    after = {c: 1.01 * v + 0.02 + (0.1 if c in (3, 9) else 0.0) for c, v in d.items()}
    assert moved_defences(inputs(LEVELS, d, ZERO), inputs(LEVELS, after, ZERO)) == {
        3,
        9,
    }


def test_each_step_lands_with_the_pass_that_carries_it() -> None:
    over = KICKOFF + OVER
    share_only = Pass(over + 3600.0, over + 3700.0)
    rating = Pass(over + 7200.0, over + 7300.0)
    review = Pass(over + 10800.0, over + 10900.0)
    d = {c: 0.1 * (c % 7) - 0.3 for c in CLUBS}
    moved_r = {c: 0.01 * c for c in CLUBS}
    base = inputs(LEVELS, d, ZERO)
    after_rating = inputs(LEVELS, d, moved_r, q=0.002)
    after_review = inputs(
        {**LEVELS, 30: 2.4},
        {c: v + 0.1 * (c % 2) for c, v in d.items()},
        moved_r,
        q=0.002,
    )
    states = {
        share_only.start - BEFORE: base,
        share_only.end + SETTLED: base,
        rating.start - BEFORE: base,
        rating.end + SETTLED: after_rating,
        review.start - BEFORE: after_rating,
        review.end + SETTLED: after_review,
    }

    def at(t: float) -> Inputs | None:
        return states.get(t, after_review)

    passes = [share_only, rating, review]
    before_any = steps(season(), WEEK, share_only.start - 60.0, passes, at)
    after_shares = steps(season(), WEEK, rating.start, passes, at)
    after_rates = steps(season(), WEEK, review.start, passes, at)
    after_all = steps(season(), WEEK, review.end + 600.0, passes, at)
    assert before_any.pending[1] == Pending(True, True, True, True)
    assert after_shares.pending[1] == Pending(False, True, True, True)
    assert after_rates.pending[1] == Pending(False, False, True, True)
    assert after_all.pending[1] == Pending(False, False, False, False)
    # A pass under way at the moment asked about is read from before it.
    assert before_any.at == share_only.start - 60.0
    assert after_shares.at == rating.start - BEFORE
    assert after_all.at == review.end + 600.0
    assert after_rates.last_intake == rating.start
    assert after_rates.last_rerating == rating.start
    assert after_all.last_kicker_rerating == rating.start


def test_a_review_that_types_no_club_level_afresh_still_reviews_the_levels() -> None:
    over = KICKOFF + OVER
    intake = Pass(over + 3600.0, over + 3700.0)
    review = Pass(over + 7200.0, over + 7300.0)
    d = {c: 0.1 * (c % 7) - 0.3 for c in CLUBS}
    rated = {c: 0.01 * c for c in CLUBS}
    after_intake = inputs(LEVELS, d, rated)
    # Every club's level as it was, the defences' numbers moved.
    after_review = inputs(LEVELS, {c: v + 0.1 * (c % 2) for c, v in d.items()}, rated)
    states = {
        intake.start - BEFORE: inputs(LEVELS, d, ZERO),
        intake.end + SETTLED: after_intake,
        review.start - BEFORE: after_intake,
    }

    def at(t: float) -> Inputs | None:
        return states.get(t, after_review)

    found = steps(season(), WEEK, review.end + 600.0, [intake, review], at)
    assert found.pending[1] == Pending(False, False, False, False)


def test_a_club_taken_in_after_the_weeks_review_is_reviewed_as_it_is_taken_in() -> None:
    over = KICKOFF + OVER
    intake = Pass(over + 3600.0, over + 3700.0)
    review = Pass(over + 50000.0, over + 50100.0)
    tuesday = Pass(over + 90000.0, over + 90100.0)
    d = {c: 0.1 * (c % 7) - 0.3 for c in CLUBS}
    reviewed = {c: v + 0.1 * (c % 2) for c, v in d.items()}
    rated = {c: 0.01 * c for c in CLUBS}
    after_intake = inputs(LEVELS, d, rated)
    after_review = inputs({**LEVELS, 5: 2.4}, reviewed, rated)
    # The late game's pass moves only its own clubs' numbers, re-rating aside.
    after_tuesday = inputs(
        {**LEVELS, 5: 2.4, 31: 2.2345},
        {**reviewed, 31: reviewed[31] + 0.05, 32: reviewed[32] - 0.03},
        {c: 0.02 * c for c in CLUBS},
    )
    states = {
        intake.start - BEFORE: inputs(LEVELS, d, ZERO),
        intake.end + SETTLED: after_intake,
        review.start - BEFORE: after_intake,
        review.end + SETTLED: after_review,
        tuesday.start - BEFORE: after_review,
    }

    def at(t: float) -> Inputs | None:
        return states.get(t, after_tuesday)

    def review_unread(t: float) -> Inputs | None:
        return None if t == review.end + SETTLED else at(t)

    late = season(late=(31, 32))
    later = tuesday.end + 600.0
    found = steps(late, WEEK, later, [intake, review, tuesday], at)
    unreviewed = steps(late, WEEK, later, [intake, tuesday], at)
    unread = steps(late, WEEK, later, [intake, review, tuesday], review_unread)
    assert found.pending[1] == Pending(False, False, False, False)
    assert found.pending[31] == Pending(False, False, False, False)
    assert unreviewed.pending[31] == Pending(False, False, True, True)
    assert unread.pending[31] is None


def test_a_gap_in_the_history_leaves_the_steps_unknown() -> None:
    over = KICKOFF + OVER
    taken = Pass(over + 3600.0, over + 3700.0)
    found = steps(season(), WEEK, taken.end + 600.0, [taken], lambda t: None)
    assert found.pending[1] is None
