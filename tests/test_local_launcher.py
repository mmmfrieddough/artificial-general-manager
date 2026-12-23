import json
import runpy
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

SOURCE = Path(__file__).resolve().parent.parent
LAUNCHER = SOURCE / "infra" / "local" / "agm.py"


def read_values(prefix: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    monkeypatch.setattr(sys, "argv", ["agm", "--prefix", str(prefix)])
    values: dict[str, str] = runpy.run_path(str(LAUNCHER))["read_values"]()
    return values


def test_quotes_around_a_value_are_not_part_of_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An installation's `secrets.env` is often written the way `.env` files
    are, with quoted values, and a quote kept as part of the owner's id would
    leave the bot answering nobody."""
    (tmp_path / "secrets.env").write_text(
        'TELEGRAM_BOT_TOKEN="123:abc"\n'
        "AGM_OWNER_TELEGRAM_ID='42'\n"
        "AGM_ESPN_WRITE_MODE=dry-run\n"
        'UNBALANCED="open\n',
        encoding="utf-8",
    )

    assert read_values(tmp_path, monkeypatch) == {
        "TELEGRAM_BOT_TOKEN": "123:abc",
        "AGM_OWNER_TELEGRAM_ID": "42",
        "AGM_ESPN_WRITE_MODE": "dry-run",
        "UNBALANCED": '"open',
    }


def local_config(
    prefix: Path, monkeypatch: pytest.MonkeyPatch, *flags: str
) -> dict[str, object]:
    monkeypatch.setattr(
        sys, "argv", ["agm", "--prefix", str(prefix), "--source", str(SOURCE), *flags]
    )
    runpy.run_path(str(LAUNCHER))["write_config"]({"AGM_OWNER_TELEGRAM_ID": "42"})
    config: dict[str, object] = json.loads(
        (prefix / "config" / "local.json").read_text(encoding="utf-8")
    )
    return config


def test_a_named_model_replaces_the_configured_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = local_config(tmp_path, monkeypatch, "--model", "provider/some-model")

    assert config["agents"] == {"defaults": {"model": "provider/some-model"}}


def test_without_one_the_configured_model_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "agents" not in local_config(tmp_path, monkeypatch)


@pytest.mark.parametrize(
    ("mode", "count"),
    [("checkout", 5), ("installed", 4), ("gateway-only", 1), ("missing", 4)],
)
def test_preview_belongs_to_the_development_process_group(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str, count: int
) -> None:
    source = tmp_path / "source"
    prefix = tmp_path if mode == "installed" else source / ".run"
    monkeypatch.setattr(
        sys, "argv", ["agm", "--prefix", str(prefix), "--source", str(source)]
    )
    if mode == "gateway-only":
        monkeypatch.setenv("AGM_GATEWAY_ONLY", "1")
    else:
        monkeypatch.delenv("AGM_GATEWAY_ONLY", raising=False)

    children = [Mock(poll=Mock(return_value=None)) for _ in range(count)]
    # Only the missing preview should reach the extra launch attempt.
    launch = Mock(side_effect=[*children, FileNotFoundError()])
    monkeypatch.setattr("subprocess.Popen", launch)
    monkeypatch.setattr("socket.create_connection", Mock())
    monkeypatch.setattr("signal.signal", Mock())
    monkeypatch.setattr("time.sleep", Mock(side_effect=KeyboardInterrupt))
    serve = runpy.run_path(str(LAUNCHER))["serve"]
    with pytest.raises(FileNotFoundError if mode == "missing" else KeyboardInterrupt):
        serve({}, 1234)

    if mode == "checkout":
        launch.assert_called_with(
            [source / ".venv/bin/fantasy-dashboard-preview"], cwd=source, env={}
        )
    for child in children:
        child.terminate.assert_called_once()
        child.wait.assert_called_once()
