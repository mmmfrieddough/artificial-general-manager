"""A step read as landed before it has, which the estimate would then leave
out, or as still to come after it has, which it would apply twice."""

import copy
import functools
from collections.abc import Callable
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from fantasy_engine.projection_model import (
    DST_BASE,
    Defence,
    Inputs,
    Season,
    State,
    Team,
    Unit,
)
from fantasy_engine.projection_steps import (
    BEFORE,
    SETTLED,
    Change,
    Pass,
    full_passes,
    kickers_rerated,
    line_verdicts,
    moved_defences,
    rerated,
    retyped,
    steps,
)
from fantasy_engine.projection_update import Pending
from projection_league import OVER, QB, finish_games, league, player, published, rerate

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
    result = Season({"season": 2026, "players": players, "rows": [], "teams": teams})
    finish_games(result)
    return result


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


def test_a_pass_takes_in_the_early_final_but_not_the_game_still_in_overtime() -> None:
    schedule = season()
    early = KICKOFF + 3 * 3600
    late = KICKOFF + 4 * 3600
    for club in CLUBS:
        schedule.finals[club, WEEK] = early if club < 3 else late
    intake = Pass(early + 600, early + 660)
    before = steps(schedule, WEEK, early + 1, [], lambda t: None)
    assert set(before.pending) == {1, 2}
    during = steps(schedule, WEEK, late - 1, [intake], lambda t: None)
    assert set(during.pending) == {1, 2}
    after = steps(schedule, WEEK, late, [intake], lambda t: None)
    assert after.pending[1] is None  # No lines to read the earlier pass from.
    assert after.pending[3] == Pending(True, True, True, True)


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


def moved(*changes: Callable[[Inputs], None]) -> tuple[Season, list[State]]:
    """The synthetic league's lines, then the same once each change in turn
    has moved its inputs further."""
    league_season, inputs = league()
    states = [published(league_season, inputs)]
    for change in changes:
        inputs = copy.deepcopy(inputs)
        change(inputs)
        states.append(published(league_season, inputs))
    return league_season, states


def apart(*changes: Callable[[Inputs], None]) -> tuple[Season, list[State]]:
    """The synthetic league's lines, then the same once each change alone has
    moved its inputs."""
    league_season, (base,) = moved()
    return league_season, [base] + [moved(change)[1][1] for change in changes]


def write_defences(inputs: Inputs) -> None:
    for club in range(1, 5):
        inputs["defs"][club]["D"] += 0.1


def rescale_defences(inputs: Inputs) -> None:
    for defence in inputs["defs"].values():
        defence["D"] = 1.01 * defence["D"] + 0.02


def type_a_level(inputs: Inputs) -> None:
    unit = inputs["units"][(7, player(7, QB))]
    level = unit["a"]
    assert level is not None
    unit["a"] = level + 0.1


def test_the_lines_show_a_rerating_of_every_defence_and_every_kicker() -> None:
    league_season, (base, all_moved, few_moved) = apart(
        rerate, functools.partial(rerate, clubs=range(1, 3))
    )
    every = line_verdicts(league_season, base, all_moved, [5, 6], ())
    few = line_verdicts(league_season, base, few_moved, [5, 6], ())
    assert (every.rerated, every.kickers_rerated) == (True, True)
    assert (few.rerated, few.kickers_rerated) == (False, False)
    assert not every.reviewed and not every.retyped


def test_the_lines_show_the_review_in_defences_moved_off_the_rescaling() -> None:
    league_season, (base, written, rescaled) = apart(write_defences, rescale_defences)
    assert line_verdicts(league_season, base, written, [5, 6], ()).reviewed
    assert not line_verdicts(league_season, base, rescaled, [5, 6], ()).reviewed
    # One week shows a review only in how many clubs moved, and four is few.
    assert not line_verdicts(league_season, base, written, [6], ()).reviewed


def test_a_level_typed_afresh_reads_as_one_and_as_no_review() -> None:
    league_season, (base, typed, written) = apart(type_a_level, write_defences)
    for weeks in ([5, 6], [6]):
        verdicts = line_verdicts(league_season, base, typed, weeks, ())
        assert verdicts.retyped and not verdicts.reviewed
        # A write moves a club's touchdowns by its multiplier's share of a
        # step, off the tenths.
        assert not line_verdicts(league_season, base, written, weeks, ()).retyped


def test_each_step_lands_with_the_pass_that_carries_it_read_from_the_lines() -> None:
    league_season, (base, rated, reviewed) = moved(rerate, write_defences)
    over = league_season.game[(1, 4)][2] + OVER
    intake = Pass(over + 3600.0, over + 3700.0)
    rating = Pass(over + 7200.0, over + 7300.0)
    review = Pass(over + 10800.0, over + 10900.0)

    def lines_at(t: float) -> State:
        return base if t < rating.end else rated if t < review.end else reviewed

    def at(now: float) -> Pending | None:
        passes = [intake, rating, review]
        found = steps(league_season, 4, now, passes, lambda t: None, lines_at)
        return found.pending[1]

    assert at(rating.start) == Pending(False, True, True, True)
    assert at(review.start) == Pending(False, False, True, True)
    assert at(review.end + 600.0) == Pending(False, False, False, False)


def test_the_typed_steps_land_after_a_weeks_monday_night_game() -> None:
    eastern = ZoneInfo("America/New_York")

    def pending(monday_night: bool) -> list[Pending | None]:
        league_season, (base,) = moved()
        kickoff = league_season.game[(1, 5)][2]
        last = kickoff
        if monday_night:
            day = datetime.fromtimestamp(kickoff, eastern).date()
            monday = day + timedelta(days=(7 - day.weekday()) % 7 or 7)
            last = datetime.combine(monday, time(20, 15), eastern).timestamp()
            for club in (7, 8):
                opponent, side, _ = league_season.game[(club, 5)]
                league_season.game[(club, 5)] = (opponent, side, last)
            league_season.kickoffs[5] = (kickoff, last)
            finish_games(league_season)
        intake = Pass(kickoff + OVER + 3600.0, kickoff + OVER + 3700.0)
        after_last = Pass(last + OVER + 3600.0, last + OVER + 3700.0)
        found = []
        for passes in ([intake], [intake, after_last])[: 2 if monday_night else 1]:
            now = passes[-1].end + 600.0
            at = steps(league_season, 5, now, passes, lambda t: None, lambda t: base)
            found.append(at.pending[1])
        return found

    # No review shows in the lines, as one week cannot always show one.
    assert pending(monday_night=True) == [
        Pending(False, True, True, True),
        Pending(False, True, False, False),
    ]
    assert pending(monday_night=False) == [Pending(False, True, True, True)]
