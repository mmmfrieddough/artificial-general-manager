"""Credential-bundle failures nothing announces: a lost pair, or a readable file."""

import os
import stat
from pathlib import Path

import pytest
from espn_fantasy import EspnCredentials, install_credentials, load_credentials

PAIR = EspnCredentials(swid="{SYNTHETIC-FIRST}", espn_s2="SYNTHETIC-FIRST")
REPLACEMENT = EspnCredentials(swid="{SYNTHETIC-SECOND}", espn_s2="SYNTHETIC-SECOND")


def test_a_replacement_leaves_the_new_pair_and_nothing_else(tmp_path: Path) -> None:
    path = tmp_path / "state" / "espn-credentials.json"
    install_credentials(path, PAIR)

    install_credentials(path, REPLACEMENT)

    assert load_credentials(path) == REPLACEMENT
    assert list(path.parent.iterdir()) == [path]


def test_no_identity_but_the_owner_is_granted_the_bundle(tmp_path: Path) -> None:
    path = tmp_path / "espn-credentials.json"

    install_credentials(path, PAIR)
    # The chmod stands in for a mode loosened by hand: a replacement restores
    # owner-only rather than preserving what it found.
    path.chmod(0o644)
    install_credentials(path, REPLACEMENT)

    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_a_replacement_that_fails_leaves_the_working_pair_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "espn-credentials.json"
    install_credentials(path, PAIR)

    def refuse(source: object, destination: object) -> None:
        raise OSError("no space left on device")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(OSError):
        install_credentials(path, REPLACEMENT)

    assert load_credentials(path) == PAIR
    assert list(tmp_path.iterdir()) == [path]
