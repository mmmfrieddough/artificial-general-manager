#!/usr/bin/env python3
"""Fail when the deployed agent's configuration widens its capability surface.

Every rule guards a silent failure: the runtime starts and the turn succeeds
whether or not the capability moved.
"""

import json
import sys
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent.parent
CONFIG = REPOSITORY / "openclaw/config/openclaw.json"

# `NFR-SEC-015` prohibits each of these. The `minimal` profile holds out all of
# these but `gateway`, so the rest read as dead configuration and removing one
# of them costs nothing visible until the profile widens.
PROHIBITED = {
    "group:runtime": "generic shell and elevated execution",
    "group:web": "web search and fetch",
    "group:ui": "the browser and canvas",
    "group:agents": "the skill workshop and the goal and plan tools",
    # `group:automation` cannot be used here, because the scheduler belongs to
    # it and is admitted.
    "gateway": "configuration and self-update through the Gateway",
    "subagents": "subagent creation",
    "sessions_spawn": "session spawning",
    # `group:fs` cannot be used for these two, so they are named instead.
    "write": "a tool that can create the `memory/` note the retrieval tools index",
    "apply_patch": "a tool that can create and delete workspace paths",
}

# `read` and `edit` are the agent's only write path to its memory files
# (`FR-MEM-012`). Deny beats allow, so re-adding `group:fs` removes both while
# reading as a correction.
MEMORY_TOOLS = ("read", "edit")


def _tool_policy(config: dict) -> tuple[set[str], set[str]]:
    tools = config.get("tools", {})
    return set(tools.get("alsoAllow", [])), set(tools.get("deny", []))


def _sandboxing_enabled(config: dict) -> bool:
    mode = config.get("agents", {}).get("defaults", {}).get("sandbox", {}).get("mode")
    return mode is not None and mode != "off"


def _rules(config: dict):
    tools = config.get("tools", {})
    allow, deny = _tool_policy(config)

    if tools.get("profile") != "minimal":
        yield "tools.profile is not minimal, which is the smallest compatible profile"

    if tools.get("toolSearch") is not False:
        yield "tools.toolSearch is not false, which is what withholds tool search"

    if tools.get("codeMode") is not False:
        yield (
            "tools.codeMode is not false, which is what keeps the catalog direct "
            "rather than behind exec and wait"
        )

    for entry, capability in PROHIBITED.items():
        if entry not in deny:
            yield f"tools.deny is missing {entry}, which is how {capability} stays out"

    if "group:fs" in deny:
        yield "tools.deny names group:fs, which removes read and edit with it"

    for entry in MEMORY_TOOLS:
        if entry not in allow:
            yield f"tools.alsoAllow is missing {entry}, which the memory layer needs"

    if "group:automation" in deny:
        yield "tools.deny names group:automation, which removes automations with it"

    # The tool is `automations`. `cron` is the CLI command's name and was the
    # tool's own until the release renamed it, and an allowlist naming the old
    # id passes every validation while the tool never reaches the catalog.
    if "automations" not in allow:
        yield (
            "tools.alsoAllow is missing automations, which the tick reconciles "
            "jobs with"
        )
    if "cron" in allow:
        yield (
            "tools.alsoAllow names cron, which is the CLI command rather than "
            "the tool, so the scheduler would be absent from the catalog"
        )

    if tools.get("fs", {}).get("workspaceOnly") is not True:
        yield "tools.fs.workspaceOnly is not true, which is what confines read and edit"

    # Unset is not the same as false. It falls through to the entries map, read
    # as a positive allowlist, so what loads is decided by a key this rule
    # cannot see.
    if config.get("hooks", {}).get("internal", {}).get("enabled") is not False:
        yield (
            "hooks.internal.enabled is not false, which is what keeps every "
            "bundled hook out of the gateway"
        )

    message = tools.get("message", {})

    if message.get("actions", {}).get("allow") != ["send"]:
        yield (
            "tools.message.actions.allow is not exactly [send], which is what "
            "drops the per-provider id parameters and every other action"
        )

    if message.get("crossContext", {}).get("allowWithinProvider") is not False:
        yield (
            "tools.message.crossContext.allowWithinProvider is not false, which "
            "is what refuses a redirected send on a turn bound to a conversation"
        )

    # Deprecated but still read.
    if message.get("allowCrossContextSend") is True:
        yield (
            "tools.message.allowCrossContextSend is true, which returns from the "
            "cross-context guard before it reads crossContext"
        )

    # A turn is the only thing that hands the model a chat id it did not already
    # have, so these two bound what the messaging tool can be pointed at as much
    # as they bound what the agent reads.
    telegram = config.get("channels", {}).get("telegram", {})

    if telegram.get("dmPolicy") != "allowlist":
        yield (
            "channels.telegram.dmPolicy is not allowlist, which admits a turn "
            "from a stranger carrying their own chat id"
        )

    if telegram.get("groupPolicy") != "disabled":
        yield (
            "channels.telegram.groupPolicy is not disabled, which admits a turn "
            "from a group carrying that group's chat id"
        )

    # The Python SDK advertises the prompts and resources capabilities whether
    # or not a server serves anything through them, and a server advertising
    # both contributes four tools it never declared.
    for name, server in config.get("mcp", {}).get("servers", {}).items():
        excluded = set(server.get("toolFilter", {}).get("exclude", []))
        if not {"prompts_*", "resources_*"} <= excluded:
            yield (
                f"mcp.servers.{name} does not exclude prompts_* and resources_*, "
                "which admits four tools the server never declared"
            )

    # The sandbox gate is a second allowlist with a coding-shaped default of its
    # own, so a sandboxed turn keeps only what is named again here. It succeeds
    # with no tools rather than failing.
    if _sandboxing_enabled(config):
        repeated = set(
            tools.get("sandbox", {}).get("tools", {}).get("alsoAllow", []),
        )
        for entry in sorted(allow - repeated):
            yield (
                f"tools.sandbox.tools.alsoAllow is missing {entry}, which "
                "sandboxing then withholds from every turn"
            )


def main() -> int:
    path = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else CONFIG
    if not path.is_file():
        print(f"No such configuration: {path}")
        return 2

    violations = list(_rules(json.loads(path.read_text(encoding="utf-8"))))
    if not violations:
        return 0

    print("The agent's capability surface is wider or narrower than intended.\n")
    for violation in violations:
        print(f"  {violation}")
    print(f"\n{len(violations)} violation(s) found.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
