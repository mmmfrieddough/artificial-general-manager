"""An assertion that stops firing reports a deploy exactly as a healthy one
does, and what it guards leaves no other trace: an agent answering normally
from a policy file it received half of, and a token already in a prompt.
"""

import base64
import contextlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

EMIT = (
    Path(__file__).resolve().parent.parent / "infra" / "assembled-context" / "emit.py"
)

WORKSPACE = "workspace"

SESSION_KEY = "agent:main:deploy-probe"
SESSION_ID = "00000000-0000-4000-8000-000000000000"

# Long enough to be searched in fragments, and built from repeated groups so
# that a reader can tell it from a value worth protecting.
TOKEN = "0000000000:TESTTESTTESTTESTTESTTESTTESTTEST"

PLATFORM = "You are an assistant.\n# Project Context\n"


REFERENCE = "CURRENT FANTASY REFERENCE\nScoring period 6."

# The runtime compresses an event past a kibibyte, and on a deployment each one
# the emitter reads is well past it.
COMPRESSED = {"trace.metadata", "context.compiled", "model.completed"}

BROTLI = """
const { brotliCompressSync } = require("node:zlib");
const texts = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
const payloads = texts.map((text) => brotliCompressSync(text).toString("base64"));
process.stdout.write(JSON.stringify(payloads));
"""


def _compiled(
    system_prompt: str, prompt: str, trigger: str, cut_field: str | None
) -> dict[str, Any]:
    """A string is replaced outright and an array carries the marker last, which
    is the two forms `limitTrajectoryPayloadValue` produces.
    """
    data: dict[str, Any] = {
        "systemPrompt": system_prompt,
        "prompt": prompt,
        "messages": [{"role": "user", "content": trigger}],
        "tools": [{"name": "message"}],
    }
    if cut_field is None:
        return data
    value = data[cut_field]
    if isinstance(value, str):
        data[cut_field] = {
            "truncated": True,
            "reason": "trajectory-field-size-limit",
            "originalChars": len(value),
            "limitChars": 32_768,
        }
    else:
        value.append(
            {
                "truncated": True,
                "reason": "trajectory-array-size-limit",
                "originalLength": 300,
                "limitItems": 64,
            }
        )
    return data


def _state(
    tmp_path: Path,
    *,
    contract: str = "# Operating contract\nEverything the owner settled.",
    injected: str | None = None,
    truncated: bool = False,
    cut_field: str | None = None,
    trigger: str = "Deploy context probe.",
    reference: str = REFERENCE,
    prompt: str | None = None,
    measured: int = 6_000,
    injected_files: bool = True,
    missing: bool = False,
    prepended: str = "",
    cached: int = 0,
    memory: str | None = None,
) -> Path:
    """A workspace and the records one turn leaves behind it, with `memory` as
    a `MEMORY.md` the runtime injected whole."""
    workspace = tmp_path / WORKSPACE
    workspace.mkdir()
    (workspace / "AGENTS.md").write_text(f"{contract}\n", encoding="utf-8")
    injected = contract if injected is None else injected
    if memory is not None:
        (workspace / "MEMORY.md").write_text(f"{memory}\n", encoding="utf-8")

    agent = tmp_path / "state" / "agents" / "main" / "agent"
    agent.mkdir(parents=True)
    heading = f"## {workspace / 'AGENTS.md'}\n"
    if prompt is None:
        prompt = trigger
    injected_memory = (
        "" if memory is None else f"## {workspace / 'MEMORY.md'}\n{memory}\n"
    )
    system_prompt = (
        f"{PLATFORM}{heading}{injected}\n{injected_memory}## Silent Replies\n"
    )
    appended = f"\n\n---\n\n{reference}\n\n---" if reference else ""

    report: dict[str, Any] = {
        "sessionKey": SESSION_KEY,
        "sessionId": SESSION_ID,
        "workspaceDir": str(workspace),
        "bootstrapMaxChars": 20_000,
        "bootstrapTotalMaxChars": 60_000,
        "bootstrapTruncation": {
            "warningMode": "always",
            "truncatedFiles": 1 if truncated else 0,
            "nearLimitFiles": 0,
        },
        "systemPrompt": {"chars": len(system_prompt)},
        "injectedWorkspaceFiles": [
            {
                "name": "AGENTS.md",
                "path": str(workspace / "AGENTS.md"),
                "missing": missing,
                "rawChars": len(contract),
                "injectedChars": len(injected),
                "truncated": truncated,
            }
        ]
        + (
            []
            if memory is None
            else [
                {
                    "name": "MEMORY.md",
                    "path": str(workspace / "MEMORY.md"),
                    "missing": False,
                    "rawChars": len(memory),
                    "injectedChars": len(memory),
                    "truncated": False,
                }
            ]
        )
        if injected_files
        else [],
        "skills": {"promptChars": 0, "entries": []},
        "tools": {"schemaChars": 240, "entries": [{"name": "message"}]},
    }
    records = [
        # Stored as text, so the emitter reads an uncompressed row too.
        {"type": "session.started", "data": {"trigger": "user"}},
        {
            "type": "trace.metadata",
            "data": {
                "harness": {
                    "name": "OpenClaw",
                    "version": "0.0.0",
                    "gitSha": "0000000",
                },
                "model": {
                    "provider": "provider",
                    "name": "model",
                    "api": "model-api",
                },
                # The trajectory truncates this block, so the report the
                # emitter reads comes from the session's snapshot below.
                "prompting": "[Truncated]",
            },
        },
        {
            # The report describes the prompt before the plugin adds to it, and
            # this record after.
            "type": "context.compiled",
            "data": _compiled(
                f"{prepended}{system_prompt}{appended}", prompt, trigger, cut_field
            ),
        },
        {
            "type": "model.completed",
            "data": {
                "usage": {"input": measured - cached, "cacheRead": cached},
            },
        },
    ]
    entry = {
        "sessionId": SESSION_ID,
        "contextBudgetStatus": {
            "estimatedPromptTokens": measured,
            "contextTokenBudget": 272_000,
            "promptBudgetBeforeReserve": 252_000,
            "effectiveReserveTokens": 20_000,
        },
    }
    _store(agent / "openclaw-agent.sqlite", entry, report, records)
    return tmp_path / "state"


def _compress(texts: list[str]) -> list[bytes]:
    result = subprocess.run(
        ["node", "-e", BROTLI],
        input=json.dumps(texts),
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    return [base64.b64decode(payload) for payload in json.loads(result.stdout)]


def _store(
    database: Path,
    entry: dict[str, Any],
    report: dict[str, Any],
    records: list[dict[str, Any]],
) -> None:
    """The per-agent database, carrying only the tables the emitter reads."""
    texts = [json.dumps(record) for record in records]
    events = [
        # A compressed event keeps its text empty, as the runtime's does.
        (SESSION_ID, seq, "", payload, "br")
        if record["type"] in COMPRESSED
        else (SESSION_ID, seq, text, None, None)
        for seq, (record, text, payload) in enumerate(
            zip(records, texts, _compress(texts), strict=True)
        )
    ]
    with contextlib.closing(sqlite3.connect(database)) as connection:
        connection.executescript(
            """
            create table session_nodes (
              session_key text not null primary key,
              current_session_id text not null,
              entry_json text not null
            );
            create table session_entry_snapshots (
              session_key text not null,
              field text not null,
              value_json text not null,
              primary key (session_key, field)
            );
            create table trajectory_runtime_events (
              session_id text not null,
              seq integer not null,
              event_json text not null,
              event_payload blob,
              event_codec text,
              primary key (session_id, seq)
            );
            """
        )
        connection.execute(
            "insert into session_nodes values (?, ?, ?)",
            (SESSION_KEY, SESSION_ID, json.dumps(entry)),
        )
        connection.execute(
            "insert into session_entry_snapshots values (?, ?, ?)",
            (SESSION_KEY, "systemPromptReport", json.dumps(report)),
        )
        connection.executemany(
            "insert into trajectory_runtime_events values (?, ?, ?, ?, ?)", events
        )
        connection.commit()


def _emit(
    state: Path,
    output: Path,
    token: str = TOKEN,
    workspace: Path | None = None,
    installed: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    assembled = state.parent / WORKSPACE
    installed = assembled if installed is None else installed
    return subprocess.run(
        [
            sys.executable,
            str(EMIT),
            "--state-dir",
            str(state),
            "--agent",
            "main",
            "--session-key",
            SESSION_KEY,
            "--workspace",
            str(assembled if workspace is None else workspace),
            "--installed",
            str(installed),
            "--output",
            str(output),
            "--secret-env",
            "TELEGRAM_BOT_TOKEN",
        ],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "TELEGRAM_BOT_TOKEN": token},
    )


def test_a_whole_context_passes_and_carries_the_text_it_measured(
    tmp_path: Path,
) -> None:
    output = tmp_path / "artifact.md"
    result = _emit(_state(tmp_path), output)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS the runtime read the workspace" in result.stdout
    assert "PASS every bootstrap file the deployment installs" in result.stdout
    assert "PASS injected size equals raw size" in result.stdout
    assert "PASS the measured total sits within" in result.stdout
    assert "PASS no credential value or fragment" in result.stdout

    artifact = output.read_text(encoding="utf-8")
    assert "Everything the owner settled." in artifact
    assert "| workspace file AGENTS.md |" in artifact
    assert output.stat().st_mode & 0o077 == 0


def test_another_workspace_than_the_deployment_installs_fails(tmp_path: Path) -> None:
    state = _state(tmp_path)

    result = _emit(state, tmp_path / "artifact.md", workspace=tmp_path / "elsewhere")

    assert result.returncode == 1
    assert "FAIL the runtime read the workspace" in result.stdout
    assert f"rather than {tmp_path / 'elsewhere'}" in result.stdout


def test_a_file_the_deployment_installs_and_the_runtime_missed_fails(
    tmp_path: Path,
) -> None:
    """`missing=True` is what an unassembled workspace looks like to the runtime."""
    state = _state(tmp_path, missing=True)

    result = _emit(state, tmp_path / "artifact.md")

    assert result.returncode == 1
    assert "FAIL every bootstrap file the deployment installs" in result.stdout
    assert "AGENTS.md: installed, and not where the runtime read" in result.stdout


def test_a_memory_file_the_runtime_injected_passes(tmp_path: Path) -> None:
    state = _state(tmp_path, memory="- An observation.")

    result = _emit(state, tmp_path / "artifact.md")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS every memory file the agent keeps" in result.stdout


def test_a_memory_file_the_runtime_left_out_fails(tmp_path: Path) -> None:
    """A runtime that withholds one drops it from its report altogether."""
    state = _state(tmp_path)
    (tmp_path / WORKSPACE / "MEMORY.md").write_text("- An observation.\n")

    result = _emit(state, tmp_path / "artifact.md")

    assert result.returncode == 1
    assert "FAIL every memory file the agent keeps" in result.stdout
    assert "MEMORY.md: in the workspace, and not in the prompt" in result.stdout


def test_a_bootstrap_file_injected_short_fails(tmp_path: Path) -> None:
    contract = "# Operating contract\n" + "The owner settled this.\n" * 40
    state = _state(tmp_path, contract=contract, injected=contract[:200], truncated=True)

    result = _emit(state, tmp_path / "artifact.md")

    assert result.returncode == 1
    assert "FAIL injected size equals raw size" in result.stdout
    assert "AGENTS.md: 200 chars injected of" in result.stdout


def test_an_injected_copy_the_runtime_calls_whole_is_still_compared(
    tmp_path: Path,
) -> None:
    """The runtime's own accounting is not the check: the injected copy is
    compared against the file on disk.
    """
    contract = "# Operating contract\nEverything the owner settled."
    state = _state(
        tmp_path,
        contract=contract,
        injected=f"{contract[:-1]}?",
        truncated=False,
    )

    result = _emit(state, tmp_path / "artifact.md")

    assert result.returncode == 1
    assert "AGENTS.md: the injected copy is not the file on disk" in result.stdout


def test_a_credential_in_the_prompt_fails_without_repeating_it(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path, trigger=f"Deploy probe as {TOKEN}.")
    output = tmp_path / "artifact.md"

    result = _emit(state, output)

    assert result.returncode == 1
    assert "FAIL no credential value or fragment" in result.stdout
    assert "TELEGRAM_BOT_TOKEN: 12 chars of it at offset" in result.stdout
    assert TOKEN not in result.stdout


@pytest.mark.parametrize("cached", [0, 250_000])
def test_a_prompt_over_the_route_budget_fails(tmp_path: Path, cached: int) -> None:
    state = _state(tmp_path, measured=260_000, cached=cached)

    result = _emit(state, tmp_path / "artifact.md")

    assert result.returncode == 1
    assert "FAIL the measured total sits within" in result.stdout
    assert "260,000 tokens against a prompt budget of 252,000" in result.stdout


def test_a_file_the_runtime_injected_nothing_of_fails(tmp_path: Path) -> None:
    state = _state(tmp_path, injected="")

    result = _emit(state, tmp_path / "artifact.md")

    assert result.returncode == 1
    assert "AGENTS.md: 0 chars injected of" in result.stdout


def test_a_report_naming_no_file_stops_rather_than_passing(tmp_path: Path) -> None:
    result = _emit(_state(tmp_path, injected_files=False), tmp_path / "artifact.md")

    assert result.returncode == 2
    assert "named no injected file" in result.stderr


def test_a_field_the_runtime_cut_to_a_limit_stops_rather_than_passing(
    tmp_path: Path,
) -> None:
    """Past a size or depth cap the runtime leaves a marker where the value was,
    and the measurements here read the value. These otherwise report a whole
    artifact whose every number is wrong.
    """
    result = _emit(_state(tmp_path, cut_field="messages"), tmp_path / "artifact.md")

    assert result.returncode == 2
    assert "did not record messages as this reads it" in result.stderr
    assert '"truncated": true' in result.stderr


def test_a_tool_list_past_the_record_limit_holds_the_assembled_text_back(
    tmp_path: Path,
) -> None:
    """The report sizes the tool schemas, so a cut list changes no measurement,
    but an assembled text built from it would leave the schemas past the cap
    unsearched.
    """
    output = tmp_path / "artifact.md"
    result = _emit(_state(tmp_path, cut_field="tools"), output)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS injected size equals raw size" in result.stdout
    assert "NOT ESTABLISHED no credential value or fragment" in result.stdout
    assert "recorded 64 of the 300 tool schemas" in result.stdout
    assert "Everything the owner settled." not in output.read_text(encoding="utf-8")


def test_a_cut_system_prompt_reports_what_it_cannot_establish(tmp_path: Path) -> None:
    """This installation's prompt is permanently past the record limit, so the
    marker is the record rather than a broken one, and what it puts out of reach
    is reported rather than passed or stopped on.
    """
    output = tmp_path / "artifact.md"
    result = _emit(_state(tmp_path, cut_field="systemPrompt"), output)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS the runtime read the workspace" in result.stdout
    assert "PASS every bootstrap file the deployment installs" in result.stdout
    assert "PASS injected size equals raw size" in result.stdout
    assert "PASS the measured total sits within" in result.stdout
    assert "NOT ESTABLISHED no credential value or fragment" in result.stdout
    assert "marker where the compiled system prompt goes" in result.stdout

    artifact = output.read_text(encoding="utf-8")
    assert "| workspace file AGENTS.md (counts only) |" in artifact
    assert "Everything the owner settled." not in artifact


def test_a_short_file_fails_even_where_the_prompt_was_not_recorded(
    tmp_path: Path,
) -> None:
    """The counts are the runtime's own and outlive the marker, which is what
    keeps a file injected short caught once the prompt text is out of reach.
    """
    contract = "# Operating contract\n" + "The owner settled this.\n" * 40
    state = _state(
        tmp_path,
        contract=contract,
        injected=contract[:200],
        truncated=True,
        cut_field="systemPrompt",
    )

    result = _emit(state, tmp_path / "artifact.md")

    assert result.returncode == 1
    assert "FAIL injected size equals raw size" in result.stdout


@pytest.mark.parametrize("cut_field", [None, "systemPrompt"])
def test_plugin_hooks_that_never_ran_fail(
    tmp_path: Path, cut_field: str | None
) -> None:
    state = _state(tmp_path, reference="", cut_field=cut_field)

    result = _emit(state, tmp_path / "artifact.md")

    assert result.returncode == 1
    assert "FAIL the plugin added to the system prompt" in result.stdout


@pytest.mark.parametrize("cut_field", [None, "systemPrompt"])
def test_a_prepended_handbook_passes_and_is_measured(
    tmp_path: Path, cut_field: str | None
) -> None:
    """The handbook puts this installation's prompt permanently past the record
    limit, so the marker's own count is what the deployed path reads.
    """
    handbook = "# ESPN mechanics\n" + "Rules the agent needs.\n" * 200
    state = _state(
        tmp_path,
        prepended=f"---\n\n{handbook}\n\n---\n\n",
        reference="",
        cut_field=cut_field,
    )

    result = _emit(state, tmp_path / "artifact.md")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "PASS the plugin added to the system prompt" in result.stdout
    assert "| plugin system context |" in result.stdout


def test_a_file_the_deployment_installs_and_the_assembly_missed_fails(
    tmp_path: Path,
) -> None:
    """The mechanics modules are read on demand rather than injected, so the
    runtime never names them and every other reading here skips them.
    """
    state = _state(tmp_path)
    installed = tmp_path / "installed"
    shutil.copytree(tmp_path / WORKSPACE, installed)
    (installed / "mechanics").mkdir()
    (installed / "mechanics" / "waivers-and-free-agency.md").write_text(
        "# Waivers\n", encoding="utf-8"
    )

    result = _emit(state, tmp_path / "artifact.md", installed=installed)

    assert result.returncode == 1
    assert "FAIL every file the deployment installs" in result.stdout
    assert "installed, not assembled" in result.stdout


def test_an_assembled_copy_that_differs_from_what_was_installed_fails(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path)
    installed = tmp_path / "installed"
    shutil.copytree(tmp_path / WORKSPACE, installed)
    (installed / "AGENTS.md").write_text("# A different contract\n", encoding="utf-8")

    result = _emit(state, tmp_path / "artifact.md", installed=installed)

    assert result.returncode == 1
    assert "assembled copy differs" in result.stdout


def test_a_trigger_past_the_record_limit_is_measured_on_its_count(
    tmp_path: Path,
) -> None:
    """A long message from the owner takes the trigger past the same limit,
    which is the record rather than a broken one.
    """
    result = _emit(_state(tmp_path, cut_field="prompt"), tmp_path / "artifact.md")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "| current trigger |" in result.stdout
    assert "NOT ESTABLISHED no credential value or fragment" in result.stdout


def test_a_redacted_trigger_is_not_measured(tmp_path: Path) -> None:
    """The recorder takes a quoted name before a colon for malformed JSON and
    keeps a placeholder in place of the owner's words.
    """
    result = _emit(
        _state(tmp_path, prompt="[Malformed diagnostic JSON redacted]"),
        tmp_path / "artifact.md",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "current trigger (not recorded)" in result.stdout
    assert "NOT ESTABLISHED no credential value or fragment" in result.stdout
