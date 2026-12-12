"""An installation's `secrets.env` is often written the way `.env` files are,
with quoted values, and a quote kept as part of the owner's id would leave the
bot answering nobody.
"""

import runpy
import sys
from pathlib import Path

import pytest

LAUNCHER = Path(__file__).resolve().parent.parent / "infra" / "local" / "agm.py"


def read_values(prefix: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    monkeypatch.setattr(sys, "argv", ["agm", "--prefix", str(prefix)])
    values: dict[str, str] = runpy.run_path(str(LAUNCHER))["read_values"]()
    return values


def test_quotes_around_a_value_are_not_part_of_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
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
