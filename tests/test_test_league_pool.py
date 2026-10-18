"""Two checkouts that can hold one test league are the conflict the pool exists
to prevent, and a claim that outlives its checkout takes a league out of use.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

POOL = Path(__file__).resolve().parent.parent / "tools" / "test-league-pool" / "pool.py"


@pytest.fixture
def config(tmp_path: Path) -> Path:
    leagues = tmp_path / "config" / "agm" / "test-leagues"
    leagues.mkdir(parents=True)
    for number, league in ((1, "111"), (2, "222")):
        (leagues / str(number)).write_text(f"{league}\n")
    return tmp_path / "config"


def checkout(parent: Path, name: str) -> Path:
    path = parent / name
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path


def pool(config: Path, where: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(POOL), "--checkout", str(where), *args],
        env={"XDG_CONFIG_HOME": str(config), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )


def test_each_checkout_keeps_a_league_of_its_own(config: Path, tmp_path: Path) -> None:
    first, second = checkout(tmp_path, "first"), checkout(tmp_path, "second")
    assert pool(config, first, "claim").stdout == "111\n"
    assert pool(config, second, "claim").stdout == "222\n"
    (first / "inside").mkdir()
    assert pool(config, first / "inside", "claim").stdout == "111\n"
    full = pool(config, checkout(tmp_path, "third"), "claim")
    assert full.returncode != 0
    assert "all 2 test leagues are held" in full.stderr


def test_a_removed_checkout_releases_its_league(config: Path, tmp_path: Path) -> None:
    gone = checkout(tmp_path, "gone")
    pool(config, gone, "claim")
    shutil.rmtree(gone)
    assert pool(config, checkout(tmp_path, "next"), "claim", "1").stdout == "111\n"


def test_a_held_league_is_refused_and_a_free_one_is_moved_to(
    config: Path, tmp_path: Path
) -> None:
    first, second = checkout(tmp_path, "first"), checkout(tmp_path, "second")
    pool(config, first, "claim")
    refused = pool(config, second, "claim", "1")
    assert refused.returncode != 0
    assert str(first.resolve()) in refused.stderr
    assert pool(config, first, "claim", "2").stdout == "222\n"
    assert pool(config, second, "claim", "1").stdout == "111\n"


def test_release_frees_the_league(config: Path, tmp_path: Path) -> None:
    first, second = checkout(tmp_path, "first"), checkout(tmp_path, "second")
    pool(config, first, "claim")
    assert pool(config, first, "release").stdout == "released test league 1\n"
    assert pool(config, second, "claim").stdout == "111\n"


def test_a_claim_needs_a_checkout(config: Path, tmp_path: Path) -> None:
    loose = tmp_path / "loose"
    loose.mkdir()
    refused = pool(config, loose, "claim")
    assert refused.returncode != 0
    assert "no git checkout" in refused.stderr


def test_an_empty_claim_holds_nothing(config: Path, tmp_path: Path) -> None:
    (config / "agm" / "test-leagues" / "1.claim").write_text("")
    assert pool(config, checkout(tmp_path, "next"), "claim").stdout == "111\n"
