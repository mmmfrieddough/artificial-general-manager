# Planning-document reference check

Fails when application code or agent-facing prose cites a planning document.

```bash
python3 check.py
```

Python standard library only, and it anchors its own path, so it runs from any
directory. Exit status 1 lists every reference with its file and line.

## What it covers

| Area | Rejected |
| --- | --- |
| `packages/`, `services/`, `openclaw/`, `tests/` | requirement ids, `ADR NNNN`, `docs/` paths, handbook claim ids |
| `knowledge/` | requirement ids, `ADR NNNN`, `docs/` paths |

Handbook claim ids like `LINE-C01` anchor the mechanics handbook's own evidence
tables, so they are internal references inside `knowledge/` and dangling ones
anywhere else.

`knowledge/espn-mechanics/README.md`, `manifest.yaml`, and `evidence/` are
excluded: they describe how the shipped artifact is generated and are never
part of it.

`tools/` is not checked. A tool is neither imported nor shipped, and it names
the decision record it supplies evidence for — a link that runs both ways by
design.

## Why

An id in code is a pointer the reader has to leave to resolve, and one nothing
keeps true: records get superseded and requirements get renumbered without the
citation noticing. The reason a line exists is durable in a way its citation is
not.

In prose that ships to the deployed agent the citation is worse than noise,
because that agent has no path to this repository's documents at all.

Traceability belongs in the commit message and the pull request, where a
reviewer is already looking and where blame leads from any line.
