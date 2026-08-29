# Credential scan rule check

Fails when `.gitleaks.toml` stops matching the credential shapes this project
actually holds.

```bash
just secret-rules
```

`gitleaks` has to be on PATH, and the recipe above runs this inside the
pre-commit hook that pins it. With gitleaks already on PATH, `python3 check.py`
does the same thing from any directory.

Python standard library only. Exit status 1 names every rule that stopped
matching, 2 means gitleaks was not found.

## What it covers

Four sample files are written to a temporary directory and scanned, each
expecting one rule to fire:

| Sample | Rule |
| --- | --- |
| a `Cookie:` header | `espn-s2-session-cookie` |
| a browser storage state | `espn-s2-session-cookie` |
| an account identifier | `espn-swid-account-identifier` |
| a bot token | `telegram-bot-api-token`, a bundled rule |

The bundled rule is there so that losing `useDefault` fails here rather than
silently dropping every vendor pattern. A fifth sample holds a placeholder
identifier that the SWID rule's entropy floor should keep quiet, so a rule
widened until it matches everything fails too.

## Why

A scan whose rules match nothing looks exactly like a scan of a clean
repository. Neither ESPN session value looks like a credential to a generic
rule, so this project's own patterns carry the weight, and a pattern that
stopped matching would leave every scan reporting success until a credential
was already in a published history.
