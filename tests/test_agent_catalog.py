import json
import subprocess
import sys
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent
CHECK = REPOSITORY / "tools" / "check-agent-catalog" / "check.py"
CONFIG = REPOSITORY / "openclaw" / "config" / "openclaw.json"


def _run(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CHECK), str(path)],
        check=False,
        capture_output=True,
        text=True,
    )


def test_the_shipped_configuration_passes() -> None:
    result = _run(CONFIG)
    assert result.returncode == 0, result.stdout


def test_every_rule_fires(tmp_path: Path) -> None:
    """One configuration violating every rule at once, so a rule that has
    stopped matching shows up as a smaller count rather than as silence.
    """
    broken = {
        "tools": {
            "profile": "coding",
            "toolSearch": True,
            "codeMode": True,
            "alsoAllow": ["bundle-mcp", "message", "cron"],
            "deny": ["group:fs", "group:automation"],
            "sandbox": {"tools": {"alsoAllow": ["message"]}},
            "message": {"allowCrossContextSend": True},
        },
        "mcp": {
            "servers": {"espn-fantasy": {"toolFilter": {"exclude": ["prompts_*"]}}}
        },
        "agents": {"defaults": {"sandbox": {"mode": "all"}}},
        "channels": {"telegram": {"dmPolicy": "open", "groupPolicy": "open"}},
        # The superseded per-hook shape, which fires the rule as an absent switch does.
        "hooks": {"internal": {"entries": {"session-memory": {"enabled": False}}}},
    }
    path = tmp_path / "openclaw.json"
    path.write_text(json.dumps(broken), encoding="utf-8")

    result = _run(path)

    assert result.returncode == 1, result.stdout
    assert "tools.profile is not minimal" in result.stdout
    assert "tools.toolSearch is not false" in result.stdout
    assert "tools.codeMode is not false" in result.stdout
    for entry in ("group:runtime", "group:web", "group:ui", "group:agents"):
        assert f"tools.deny is missing {entry}," in result.stdout
    for entry in ("gateway", "subagents", "sessions_spawn", "write", "apply_patch"):
        assert f"tools.deny is missing {entry}," in result.stdout
    assert "tools.deny names group:fs" in result.stdout
    assert "tools.deny names group:automation" in result.stdout
    assert "tools.alsoAllow is missing read" in result.stdout
    assert "tools.alsoAllow is missing edit" in result.stdout
    assert "tools.alsoAllow is missing automations" in result.stdout
    assert "tools.alsoAllow names cron" in result.stdout
    assert "tools.fs.workspaceOnly is not true" in result.stdout
    assert "hooks.internal.enabled is not false" in result.stdout
    assert "mcp.servers.espn-fantasy does not exclude" in result.stdout
    assert "tools.sandbox.tools.alsoAllow is missing bundle-mcp" in result.stdout
    assert "tools.message.actions.allow is not exactly [send]" in result.stdout
    assert (
        "tools.message.crossContext.allowWithinProvider is not false" in result.stdout
    )
    assert "tools.message.allowCrossContextSend is true" in result.stdout
    assert "channels.telegram.dmPolicy is not allowlist" in result.stdout
    assert "channels.telegram.groupPolicy is not disabled" in result.stdout
    # Nine prohibitions, the two group denials, two memory tools, the scheduler
    # named twice over, once absent and once by its stale id, the profile, tool
    # search, code mode, workspaceOnly, the hooks switch, the five messaging
    # rules, the one server, and the two sandbox entries the gate does not repeat.
    assert "28 violation(s) found." in result.stdout


def test_the_sandbox_gate_is_checked_only_when_sandboxing_is_on(tmp_path: Path) -> None:
    """The gate's default is off, so an unconditional rule would fail every
    configuration that never enables it.
    """
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    config["agents"]["defaults"]["sandbox"] = {"mode": "all"}
    path = tmp_path / "openclaw.json"
    path.write_text(json.dumps(config), encoding="utf-8")

    result = _run(path)

    assert result.returncode == 1, result.stdout
    assert "tools.sandbox.tools.alsoAllow is missing read" in result.stdout
    # One per entry in tools.alsoAllow, which the sandbox gate does not repeat.
    assert "5 violation(s) found." in result.stdout
