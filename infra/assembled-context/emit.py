#!/usr/bin/env python3
"""Render one session's assembled model context from the runtime's own records.

Those records are the runtime's view at compile time rather than the bytes that
left the machine. They insert a cache-boundary marker, redact the session id,
drop the timestamp prepended to the trigger, and truncate nested tool schemas.
Composition, size, and injected content survive that. A claim that a capability
is absent does not, and needs a capture of the request itself.
"""

import argparse
import base64
import contextlib
import json
import os
import sqlite3
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn

# Short enough that a leaked piece of a token is still caught, long enough that
# no run of ordinary prose collides with one.
FRAGMENT_CHARS = 12

MEMORY_FILES = ("USER.md", "MEMORY.md")

# What the recorder writes in place of text it takes for malformed JSON, which a
# quoted name followed by a colon is enough for.
REDACTED = {
    "[Malformed diagnostic JSON redacted]",
    "[Oversized diagnostic JSON redacted]",
}

# The runtime stores a large trajectory event as Brotli, which the standard
# library cannot read. Node can, and it is the runtime's own, so it is wherever
# the records are.
BROTLI = """
const { brotliDecompressSync } = require("node:zlib");
const payloads = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
const texts = payloads.map((payload) =>
  brotliDecompressSync(Buffer.from(payload, "base64")).toString("utf8"),
);
process.stdout.write(JSON.stringify(texts));
"""


def _fail(message: str) -> NoReturn:
    """Exit 2, which is the emitter running nothing rather than 1 for a failure."""
    print(message, file=sys.stderr)
    raise SystemExit(2)


@dataclass
class Component:
    name: str
    chars: int


@dataclass
class Assertion:
    """`passed` is `None` where the records the assertion reads were not kept."""

    name: str
    passed: bool | None
    detail: list[str]


@dataclass
class InjectedFile:
    """What the runtime reported about one file, and what it actually injected."""

    reported: dict[str, Any]
    injected: str | None
    state: str
    complaint: str | None


COMPILED_FIELDS = {
    "systemPrompt": str,
    "prompt": str,
    "messages": list,
    "tools": list,
}


def _truncation(value: Any) -> dict[str, Any] | None:
    """The one shape every trajectory limit leaves behind, whatever it replaced.

    A value over the runtime's size or depth cap becomes this outright; an array
    over its item cap is sliced and carries it as a final element.
    """
    if isinstance(value, dict) and value.get("truncated"):
        return value
    if isinstance(value, list) and value:
        return _truncation(value[-1])
    return None


def _database(state_dir: Path, agent: str) -> Path:
    path = state_dir / "agents" / agent / "agent" / "openclaw-agent.sqlite"
    if not path.exists():
        _fail(f"{path} does not exist, so the agent has recorded no session")
    return path


def _query(database: Path, statement: str, parameters: tuple[str, ...]) -> list[Any]:
    # Read-only, and not immutable: the store is in WAL mode, and an immutable
    # open ignores the write-ahead log, which is where a live Gateway's most
    # recent turn still is. WAL readers do not block its writer.
    uri = f"file:{database}?mode=ro"
    with contextlib.closing(sqlite3.connect(uri, uri=True)) as connection:
        return connection.execute(statement, parameters).fetchall()


def _session_entry(state_dir: Path, agent: str, key: str) -> dict[str, Any]:
    """The session row and the injection report the runtime keeps beside it,
    joined as the runtime's own read of a whole session joins them."""
    database = _database(state_dir, agent)
    rows = _query(
        database,
        "select entry_json, value_json from session_nodes "
        "left join session_entry_snapshots "
        "on session_entry_snapshots.session_key = session_nodes.session_key "
        "and field = 'systemPromptReport' "
        "where session_nodes.session_key = ?",
        (key,),
    )
    if not rows:
        _fail(f"{database} carries no session {key}")
    entry_json, report_json = rows[0]
    entry: dict[str, Any] = json.loads(entry_json)
    if report_json is not None:
        entry["systemPromptReport"] = json.loads(report_json)
    return entry


def _brotli(payloads: list[bytes]) -> list[str]:
    if not payloads:
        return []
    try:
        result = subprocess.run(
            ["node", "-e", BROTLI],
            input=json.dumps(
                [base64.b64encode(payload).decode() for payload in payloads]
            ),
            capture_output=True,
            encoding="utf-8",
            check=True,
        )
    except FileNotFoundError:
        _fail("node is not on PATH, and the runtime compresses the records this reads")
    except subprocess.CalledProcessError as error:
        _fail(
            f"node could not decompress the runtime's records: {error.stderr.strip()}"
        )
    texts: list[str] = json.loads(result.stdout)
    return texts


def _records(state_dir: Path, agent: str, session_id: str) -> list[dict[str, Any]]:
    rows = _query(
        _database(state_dir, agent),
        "select event_json, event_codec, event_payload "
        "from trajectory_runtime_events where session_id = ? order by seq",
        (session_id,),
    )
    # A compressed row leaves its text empty, and Brotli is the one codec the
    # runtime writes.
    texts = iter(_brotli([payload for _, codec, payload in rows if codec is not None]))
    return [
        json.loads(text if codec is None else next(texts)) for text, codec, _ in rows
    ]


def _last(records: list[dict[str, Any]], kind: str) -> dict[str, Any]:
    for record in reversed(records):
        if record.get("type") == kind:
            data: dict[str, Any] = record["data"]
            return data
    _fail(f"the trajectory carries no {kind} record")


def _judge(
    reported: dict[str, Any], injected: str | None, recorded: bool
) -> InjectedFile:
    name = reported["name"]
    raw_chars = reported["rawChars"]
    injected_chars = reported["injectedChars"]
    if reported["missing"]:
        state, complaint = "missing", None
    # The flag is the runtime's own word for it; the counts are the invariant.
    elif reported["truncated"] or injected_chars != raw_chars:
        state = "truncated" if reported["truncated"] else "short"
        complaint = (
            f"{name}: {injected_chars:,} chars injected of {raw_chars:,} on disk"
        )
    # The counts agree, and there is no recorded prompt to check them against.
    elif not recorded:
        state, complaint = "counts only", None
    elif injected is None:
        state = "not injected"
        complaint = f"{name}: no delimiting heading in the prompt"
    # The runtime trims what trails the file and leaves what leads it.
    elif injected != Path(reported["path"]).read_text(encoding="utf-8").rstrip():
        state = "rewritten"
        complaint = f"{name}: the injected copy is not the file on disk"
    else:
        state, complaint = "whole", None
    return InjectedFile(reported, injected, state, complaint)


def _injected_files(
    system_prompt: str | None, report: dict[str, Any]
) -> list[InjectedFile]:
    """Cut each injected copy out of the prompt at the length the runtime says.

    Files are delimited by a heading carrying the absolute path, and the file's
    own headings are indistinguishable from it, so the reported length is what
    ends the block rather than the next heading.
    """
    files = []
    for reported in report["injectedWorkspaceFiles"]:
        injected = None
        if system_prompt is not None:
            heading = f"## {reported['path']}\n"
            start = system_prompt.find(heading)
            if start >= 0:
                body = start + len(heading)
                injected = system_prompt[body : body + reported["injectedChars"]]
        files.append(_judge(reported, injected, system_prompt is not None))
    return files


def _bootstrap_assertion(files: list[InjectedFile]) -> Assertion:
    complaints = [entry.complaint for entry in files if entry.complaint]
    return Assertion(
        "injected size equals raw size for every bootstrap file",
        not complaints,
        complaints,
    )


def _budget_assertion(measured: int, budget: dict[str, Any]) -> Assertion:
    before_reserve = budget["promptBudgetBeforeReserve"]
    passed = measured <= before_reserve
    return Assertion(
        "the measured total sits within the route's effective budget",
        passed,
        []
        if passed
        else [f"{measured:,} tokens against a prompt budget of {before_reserve:,}"],
    )


def _workspace_assertion(used: str, expected: Path) -> Assertion:
    """The runtime seeds a stock workspace of its own when it cannot use the
    configured path, and that one passes every other assertion here.
    """
    passed = Path(used) == expected
    return Assertion(
        "the runtime read the workspace the deployment installs",
        passed,
        [] if passed else [f"read {used} rather than {expected}"],
    )


def _installed_assertion(files: list[InjectedFile], installed: Path) -> Assertion:
    """`_judge` leaves a file the runtime reported missing without a complaint,
    so an unassembled workspace at the right path passes every other assertion.
    """
    reported = {entry.reported["name"]: entry for entry in files}
    complaints = []
    for path in sorted(installed.iterdir()):
        # A name the runtime never mentions is either not a bootstrap file,
        # which the workspace is free to carry, or one it withheld, which only
        # the memory assertion below catches.
        entry = reported.get(path.name)
        if path.is_file() and entry and entry.reported["missing"]:
            complaints.append(f"{path.name}: installed, and not where the runtime read")
    return Assertion(
        "every bootstrap file the deployment installs reached the prompt",
        not complaints,
        complaints,
    )


def _memory_assertion(files: list[InjectedFile], workspace: Path) -> Assertion:
    """The deployment seeds these once and then leaves them to the agent, so
    they are not among the files it installs, and a runtime that withholds one
    drops it from its report rather than reporting it missing."""
    reported = {entry.reported["name"] for entry in files}
    complaints = [
        f"{name}: in the workspace, and not in the prompt"
        for name in MEMORY_FILES
        if (workspace / name).is_file() and name not in reported
    ]
    return Assertion(
        "every memory file the agent keeps reached the prompt",
        not complaints,
        complaints,
    )


def _assembled_assertion(workspace: Path, installed: Path) -> Assertion:
    """The runtime names only the files it injects, so anything the workspace
    carries for the agent to open is outside every reading above. A module that
    did not arrive is nine failed reads and an answer from the summary.
    """
    complaints = []
    for source in sorted(installed.rglob("*")):
        if not source.is_file():
            continue
        target = workspace / source.relative_to(installed)
        if not target.is_file():
            complaints.append(
                f"{source.relative_to(installed)}: installed, not assembled"
            )
        elif target.read_bytes() != source.read_bytes():
            complaints.append(
                f"{source.relative_to(installed)}: assembled copy differs"
            )
    return Assertion(
        "every file the deployment installs is in the assembled workspace",
        not complaints,
        complaints,
    )


def _plugin_context_assertion(contributed: int) -> Assertion:
    """A Gateway that never starts the plugin's hooks reports the plugin enabled
    and logs nothing, and every turn then runs without what it adds."""
    passed = contributed > 0
    return Assertion(
        "the plugin added to the system prompt",
        passed,
        [] if passed else ["the system prompt holds nothing beyond the runtime's own"],
    )


def _credential_assertion(text: str | None, secrets: dict[str, str]) -> Assertion:
    name = "no credential value or fragment appears in the assembled text"
    if text is None:
        return Assertion(name, None, ["the runtime did not record the text"])
    detail = []
    for secret, value in secrets.items():
        for start in range(len(value) - FRAGMENT_CHARS + 1):
            at = text.find(value[start : start + FRAGMENT_CHARS])
            if at >= 0:
                detail.append(f"{secret}: {FRAGMENT_CHARS} chars of it at offset {at}")
                break
    return Assertion(name, not detail, detail)


def _components(
    compiled: dict[str, Any],
    report: dict[str, Any],
    files: list[InjectedFile],
    contributed: int,
    trigger_chars: int | None,
) -> list[Component]:
    system_prompt_chars = report["systemPrompt"]["chars"]
    injected = sum(
        entry.reported["injectedChars"]
        for entry in files
        if not entry.reported["missing"]
    )
    # Skill bodies sit inside the system prompt rather than beside it.
    skills = report["skills"]["promptChars"]
    components = [
        Component(
            "platform material and framing", system_prompt_chars - injected - skills
        ),
        Component("plugin system context", contributed),
    ]
    for entry in files:
        if entry.reported["missing"]:
            continue
        state = "" if entry.state == "whole" else f" ({entry.state})"
        components.append(
            Component(
                f"workspace file {entry.reported['name']}{state}",
                entry.reported["injectedChars"],
            )
        )
    components.append(Component("skill bodies", skills))
    tools = report["tools"]
    components.append(
        Component(f"tool schemas ({len(tools['entries'])} tools)", tools["schemaChars"])
    )
    messages = sum(len(json.dumps(message)) for message in compiled["messages"])
    components.append(Component(f"messages ({len(compiled['messages'])})", messages))
    components.append(
        Component("current trigger", trigger_chars)
        if trigger_chars is not None
        else Component("current trigger (not recorded)", 0)
    )
    return components


def _assembled_text(compiled: dict[str, Any]) -> str:
    return "\n".join(
        [
            f"===== system prompt ({len(compiled['systemPrompt'])} chars) =====",
            compiled["systemPrompt"],
            f"===== messages ({len(compiled['messages'])}) =====",
            json.dumps(compiled["messages"], indent=2),
            f"===== tool schemas ({len(compiled['tools'])}) =====",
            json.dumps(compiled["tools"], indent=2),
            f"===== current trigger ({len(compiled['prompt'])} chars) =====",
            compiled["prompt"],
        ]
    )


def _summary(
    metadata: dict[str, Any],
    report: dict[str, Any],
    cut: dict[str, Any] | None,
    tools_cut: dict[str, Any] | None,
    trigger_recorded: bool,
    budget: dict[str, Any],
    components: list[Component],
    files: list[InjectedFile],
    measured: int,
    assertions: list[Assertion],
    searched: list[str],
    output: Path,
) -> str:
    harness = metadata["harness"]
    model = metadata["model"]
    chars = sum(component.chars for component in components)
    rate = chars / measured if measured else 0
    lines = [
        "# Assembled context",
        "",
        (
            f"Emitted {datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')} from the "
            "runtime's own record of one turn."
        ),
        "",
        f"- Runtime: {harness['name']} {harness['version']} ({harness['gitSha']})",
        f"- Route: {model['provider']}/{model['name']} over {model['api']}",
        f"- Session: {report['sessionKey']} ({report['sessionId']})",
        f"- Workspace: {report['workspaceDir']}",
        f"- Artifact: {output}",
        "",
        "## Size against the route budget",
        "",
        "| Measure | Tokens |",
        "| --- | ---: |",
        f"| Provider-reported prompt, cache included | {measured:,} |",
        f"| Runtime pre-prompt estimate | {budget['estimatedPromptTokens']:,} |",
        f"| Prompt budget before reserve | {budget['promptBudgetBeforeReserve']:,} |",
        f"| Reserve applied | {budget['effectiveReserveTokens']:,} |",
        f"| Route context budget | {budget['contextTokenBudget']:,} |",
        "",
        "## Components",
        "",
        f"Tokens are the measured total apportioned at {rate:.2f} chars per token.",
        "",
        "| Component | Chars | Tokens |",
        "| --- | ---: | ---: |",
    ]
    for component in components:
        share = round(component.chars / rate) if rate else 0
        lines.append(f"| {component.name} | {component.chars:,} | {share:,} |")
    lines += [
        f"| **total** | **{chars:,}** | **{measured:,}** |",
        "",
        "## Injected workspace files",
        "",
        "| File | On disk | Injected | State |",
        "| --- | ---: | ---: | --- |",
    ]
    for entry in files:
        reported = entry.reported
        lines.append(
            f"| {reported['name']} | {reported['rawChars']:,} | "
            f"{reported['injectedChars']:,} | {entry.state} |"
        )
    truncation = report["bootstrapTruncation"]
    lines += [
        "",
        (
            f"Caps: {report['bootstrapMaxChars']:,} chars per file, "
            f"{report['bootstrapTotalMaxChars']:,} across all of them. The runtime "
            f"counts {truncation['truncatedFiles']} truncated and "
            f"{truncation['nearLimitFiles']} near a limit, and announces a cut "
            f"'{truncation['warningMode']}'."
        ),
        "",
    ]
    if cut is not None:
        lines += [
            (
                "The runtime recorded a marker where the compiled system prompt "
                f"goes: {cut['originalChars']:,} chars against its own "
                f"{cut['limitChars']:,} limit ({cut['reason']}). So the injected "
                "copies are held against the runtime's own counts rather than "
                "against the files on disk, and the assembled text is neither "
                "searched nor written."
            ),
            "",
        ]
    if tools_cut is not None:
        lines += [
            (
                f"The runtime recorded {tools_cut['limitItems']} of the "
                f"{tools_cut['originalLength']} tool schemas against its own item "
                f"limit ({tools_cut['reason']}), so the assembled text is neither "
                "searched nor written."
            ),
            "",
        ]
    if not trigger_recorded:
        lines += [
            (
                "The runtime recorded no text for the current trigger, so the "
                "assembled text is neither searched nor written."
            ),
            "",
        ]
    lines += ["## Assertions", ""]
    for assertion in assertions:
        outcome = (
            "NOT ESTABLISHED"
            if assertion.passed is None
            else ("PASS" if assertion.passed else "FAIL")
        )
        lines.append(f"- {outcome} {assertion.name}")
        lines += [f"  - {line}" for line in assertion.detail]
    lines += [
        "",
        f"Credentials searched for by name: {', '.join(searched)}.",
        "",
        (
            "This is the runtime's compiled view, which differs from the bytes sent: "
            "it adds a cache-boundary marker, redacts the session id, omits the "
            "timestamp prepended to the trigger, and truncates nested tool schemas. "
            "It does not establish that a capability is absent."
        ),
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--agent", default="main")
    parser.add_argument("--session-key", required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument(
        "--installed",
        type=Path,
        required=True,
        help="directory of the files the deployment installs into the workspace",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--secret-env",
        action="append",
        required=True,
        metavar="NAME",
        help="environment variable holding a credential to search for",
    )
    arguments = parser.parse_args()

    secrets = {}
    for name in arguments.secret_env:
        value = os.environ.get(name)
        if not value:
            _fail(f"{name} is unset, so nothing would be searched for")
        if len(value) < FRAGMENT_CHARS:
            _fail(f"{name} is too short to tell from ordinary prose")
        secrets[name] = value

    entry = _session_entry(arguments.state_dir, arguments.agent, arguments.session_key)
    cut: dict[str, Any] | None = None
    trigger_cut: dict[str, Any] | None = None
    tools_cut: dict[str, Any] | None = None
    try:
        records = _records(arguments.state_dir, arguments.agent, entry["sessionId"])
        compiled = _last(records, "context.compiled")
        metadata = _last(records, "trace.metadata")
        report = entry["systemPromptReport"]
        budget = entry["contextBudgetStatus"]
        completed = _last(records, "model.completed")
        usage = completed.get("usage") or {}
        for field, kind in COMPILED_FIELDS.items():
            value = compiled[field]
            marker = _truncation(value)
            if marker is None and isinstance(value, kind):
                continue
            # This installation's prompt is permanently past the limit, so a
            # marker in that one field is the record this reads rather than a
            # broken one.
            if marker and field == "systemPrompt":
                cut = marker
                continue
            # A long trigger passes the same limit.
            if marker and field == "prompt":
                trigger_cut = marker
                continue
            # The tool list passes its item cap on some turns. Nothing below
            # measures it, since the report sizes the schemas, but the assembled
            # text would be missing the ones past the cap.
            if marker and field == "tools":
                tools_cut = marker
                continue
            # The marker is the runtime's own and holds no prompt material. The
            # value may, and this text reaches a run log.
            found = json.dumps(marker) if marker else f"a {type(value).__name__}"
            _fail(
                f"the runtime did not record {field} as this reads it, and "
                f"every measurement below does: {found}"
            )
    except (OSError, KeyError, ValueError) as error:
        _fail(f"the runtime's records are not the shape this reads: {error}")
    if "input" not in usage:
        _fail("the session's last run reported no input usage")
    if not report.get("injectedWorkspaceFiles"):
        _fail("the runtime named no injected file, so nothing would be compared")

    # The release counts a cached prefix apart from `input`, and the whole
    # prompt is the three together.
    measured = usage["input"] + usage.get("cacheRead", 0) + usage.get("cacheWrite", 0)
    files = _injected_files(None if cut else compiled["systemPrompt"], report)
    trigger_recorded = not trigger_cut and compiled["prompt"] not in REDACTED
    if trigger_cut:
        trigger_chars: int | None = trigger_cut["originalChars"]
    else:
        trigger_chars = len(compiled["prompt"]) if trigger_recorded else None
    assembled = (
        None if cut or tools_cut or not trigger_recorded else _assembled_text(compiled)
    )
    # The report describes the prompt before a plugin adds to it, and the
    # compiled record describes it after.
    compiled_chars = cut["originalChars"] if cut else len(compiled["systemPrompt"])
    contributed = compiled_chars - report["systemPrompt"]["chars"]
    assertions = [
        _workspace_assertion(report["workspaceDir"], arguments.workspace),
        _installed_assertion(files, arguments.installed),
        _memory_assertion(files, arguments.workspace),
        _assembled_assertion(arguments.workspace, arguments.installed),
        _bootstrap_assertion(files),
        _plugin_context_assertion(contributed),
        _budget_assertion(measured, budget),
        _credential_assertion(assembled, secrets),
    ]
    summary = _summary(
        metadata,
        report,
        cut,
        tools_cut,
        trigger_recorded,
        budget,
        _components(compiled, report, files, contributed, trigger_chars),
        files,
        measured,
        assertions,
        sorted(secrets),
        arguments.output,
    )

    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    # The artifact carries assembled prompt material.
    descriptor = os.open(arguments.output, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(f"{summary}\n")
        if assembled is not None:
            handle.write(f"{assembled}\n")

    print(summary)
    # An assertion that could not be established is not one that failed.
    return 0 if all(entry.passed is not False for entry in assertions) else 1


if __name__ == "__main__":
    sys.exit(main())
