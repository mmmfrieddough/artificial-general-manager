"""Weekly injury report pages, hand-written from a real one.

Reduced to the markup the parser keys on: the report wrapper, a unit per game,
a sub-title per club, and a five-column row per player.
"""

_ROW = (
    '<tr><td scope="row" tabindex="0"><a href="/players/{slug}/"'
    ' class="nfl-o-cta--link">{player}</a></td>'
    "<td>{position}</td><td>{injury}</td><td>{practice}</td><td>{game}</td></tr>"
)

_HEAD = (
    "<thead><tr><th>Player</th><th>Position</th><th>Injuries</th>"
    "<th>Practice Status</th><th>Game Status</th></tr></thead>"
)


def row(
    *, player: str, slug: str, position: str, injury: str, practice: str, game: str
) -> str:
    return _ROW.format(
        slug=slug,
        player=player,
        position=position,
        injury=injury,
        practice=practice,
        game=game,
    )


def club(name: str, *rows: str) -> str:
    """A club with a filing under its heading."""
    table = (
        '<table class="d3-o-table d3-o-table--detailed">'
        f"{_HEAD}<tbody>{''.join(rows)}</tbody></table>"
    )
    return awaited(name) + table


def awaited(name: str) -> str:
    """A club heading rendered with no table beneath it."""
    return f'<div class="d3-o-section-sub-title"><span>{name}</span></div>'


def page(*units: str) -> str:
    return (
        '<html><body><div class="nfl-o-injury-report__wrap">'
        '<h2 class="d3-o-section-title">SUNDAY, SEPTEMBER 13TH</h2>'
        + "".join(
            f'<section class="nfl-o-injury-report__unit">{unit}</section>'
            for unit in units
        )
        + "</div></body></html>"
    )


DIGGS = row(
    player="Trevon Diggs",
    slug="trevon-diggs",
    position="CB",
    injury="",
    practice="Full Participation in Practice",
    game="",
)

LAMB = row(
    player="CeeDee Lamb",
    slug="ceedee-lamb",
    position="WR",
    injury="Ankle",
    practice="Limited Participation in Practice",
    game="Questionable",
)

BROWN = row(
    player="A.J. Brown",
    slug="aj-brown",
    position="WR",
    injury="Not injury related - personal matter",
    practice="Did Not Participate In Practice",
    game="Out",
)

SMITH = row(
    player="DeVonta Smith",
    slug="devonta-smith",
    position="WR",
    injury="Knee",
    practice="",
    game="Doubtful",
)

PUBLISHED = page(club("Cowboys", DIGGS, LAMB), club("Eagles", BROWN, SMITH))

PARTIALLY_PUBLISHED = page(awaited("Cowboys") + club("Eagles", BROWN, SMITH))

SCAFFOLD_ONLY = page(awaited("Cowboys") + awaited("Eagles"))

NOT_THE_REPORT = "<html><body><h1>Page not found</h1></body></html>"
