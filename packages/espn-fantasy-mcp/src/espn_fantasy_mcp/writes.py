"""How far a write may get, answered once for the whole installation.

An MCP child's environment is nearly bare, so an unset variable is the ordinary
state rather than a misconfiguration, and silence has to mean no writes.
"""

import os
from typing import Literal

WRITE_MODE_VARIABLE = "AGM_ESPN_WRITE_MODE"

type WriteMode = Literal["disabled", "dry_run", "enabled"]


def configured_write_mode() -> WriteMode:
    match os.environ.get(WRITE_MODE_VARIABLE):
        case "enabled":
            return "enabled"
        # Hyphenated in the configuration, underscored in Python: setting
        # `dry_run` in an `env` block is unrecognized and disables writes.
        case "dry-run":
            return "dry_run"
        case _:
            return "disabled"
