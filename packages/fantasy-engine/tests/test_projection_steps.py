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
    Change,
    Pass,
    full_passes,
    moved_defences,
    rerated,
    retyped,
    steps,
)
from fantasy_engine.projection_update import Pending

KICKOFF = 1.8e9
WEEK = 1
CLUBS = range(1, 33)


def season() -> Season:
    """Thirty-two clubs, each with a kicker (its id) and a D/ST, playing in
    weeks 1 and 2, all at once each week."""
    teams: dict[str, Team] = {}
    for club in CLUBS:
        opponent = club + 1 if club % 2 else club - 1
        home, away = (club, opponent) if club % 2 else (opponent, club)
        teams[str(club)] = {
            "abbrev": f"C{club}",
            "games": {
                str(week): [
                    ((KICKOFF + (week - 1) * 604800.0) * 1000.0, home, away, False)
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
        "kickers": {},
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
    after_rating = inputs(LEVELS, d, moved_r)
    after_review = inputs(
        {**LEVELS, 30: 2.4}, {c: v + 0.1 * (c % 2) for c, v in d.items()}, moved_r
    )
    states = {
        share_only.start - BEFORE: base,
        share_only.end + 90.0: base,
        rating.start - BEFORE: base,
        rating.end + 90.0: after_rating,
        review.start - BEFORE: after_rating,
        review.end + 90.0: after_review,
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
    assert after_rates.last_intake == rating.start
    assert after_rates.last_rerating == rating.start


def test_a_gap_in_the_history_leaves_the_steps_unknown() -> None:
    over = KICKOFF + OVER
    taken = Pass(over + 3600.0, over + 3700.0)
    found = steps(season(), WEEK, taken.end + 600.0, [taken], lambda t: None)
    assert found.pending[1] is None
