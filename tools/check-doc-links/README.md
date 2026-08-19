# Documentation link and path check

Fails when a documentation cross-reference points at nothing.

```bash
python3 check.py
```

Python standard library only, and it anchors its own path, so it runs from any
directory. An optional argument scans a different tree instead. Exit status 1
lists every dangling reference with its file and line.

## What it covers

Every `.md` file in the repository, in two forms:

| Form | Resolved against |
| --- | --- |
| a relative markdown link, `#anchor` stripped | the containing file's directory |
| a backtick path opening with `docs/`, `infra/`, or `tools/` | the repository root |

A bare path in running text is not checked. It is indistinguishable from the
tail of an upstream URL, and the research notes quote plenty of those.

A backtick match must open the span, so a quoted upstream path such as
`lib/openclaw/docs/channels/telegram.md` is not read as a reference to this
repository. A token counts as a path when it ends in `/` or its last segment
carries a suffix, which is what separates a path from the MCP method name
`tools/call`.

## Why

The backtick form is the half that rots unseen. A routing table of backtick
paths reads as prose, so a wrong entry survives every review that did not happen
to open the file it names. Eleven references to a documentation layout that was
never adopted lasted three weeks in this tree, and a checker scoped to markdown
links alone would have caught none of them: the file carrying them had thirteen
backtick paths and no links at all.
