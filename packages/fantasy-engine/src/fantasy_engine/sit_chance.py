"""The chance a player sits this week's game, from what is known of him now.

The figures after a game's final injury report are the share of regulars who
sat at each designation in the official reports of 2016 to 2025. Those before
it for a Questionable tag or a missed game are the share who sat in 2026 at the
tag ESPN showed, among players ESPN still projected, since one whose line ESPN
has withdrawn sits far more often. Those for Out and Doubtful are rough
estimates, which the few such cases in 2026 did not contradict.
"""

QUARTERBACK_EXTRA = 0.2
"""A quarterback sits more often at every designation in the final report.
Before it, at ESPN's tag, he sits no more often than anyone else."""

CEILING = 0.98
"""Short of certain, which is a player ruled out rather than one in doubt."""


def sit_chance(
    designation: str | None,
    *,
    missed_last_game: bool,
    quarterback: bool,
    first_report_out: bool,
    final_report_out: bool,
    reset_done: bool,
) -> float | None:
    """The chance he sits, or nothing where he is not in doubt: undesignated
    after playing his club's last game, or ruled out by the final report.

    `designation` is ESPN's. `missed_last_game` says his club played its last
    game without him. `final_report_out` says the final injury report for this
    week's game is published, and `first_report_out` that the week's first
    practice report is, which is when ESPN tags most of the week's Questionable
    players. `reset_done` says ESPN has made its Tuesday afternoon pass, which
    turns last week's Out into Questionable; before it, an Out on a player who
    missed last week's game is that week's.
    """
    if designation == "OUT" and missed_last_game and not reset_done:
        designation = "QUESTIONABLE"
    if designation == "OUT":
        chance = None if final_report_out else 0.9
    elif designation == "DOUBTFUL":
        chance = 0.98 if final_report_out else 0.75
    elif designation == "QUESTIONABLE":
        if missed_last_game:
            chance = 0.35 if final_report_out else 0.33
        elif final_report_out:
            chance = 0.15
        else:
            chance = 0.18 if first_report_out else 0.4
    elif designation in (None, "ACTIVE", "NORMAL") and missed_last_game:
        chance = 0.04
    else:
        chance = None
    if chance is None:
        return None
    if quarterback and final_report_out:
        return min(chance + QUARTERBACK_EXTRA, CEILING)
    return chance
