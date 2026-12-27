"""The model's version says when the model changed. One that moves with code
the model never runs, or with how its code is written, shows a model change
that never happened, and one that misses a change to what it runs passes an
earlier model's results off as today's."""

import importlib.util
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from textwrap import dedent

import _fantasy_snaps  # type: ignore[import-not-found]
import pytest
from fantasy_engine import play_by_play
from fantasy_engine.play_by_play import simulation
from fantasy_state.model_version import fingerprint, game_model_version

type Version = Callable[[str], str]

BASE = '''
LIMIT = 3


def entry(values):
    """The values, each capped, added up."""
    cap = LIMIT
    return sum(capped(value, cap) for value in values)


def capped(value, cap):
    return min(value, cap)


def unreached(value):
    return value * 2
'''

REWRITTEN = '''
LIMIT = 3


def entry(values: list[int]) -> int:
    """Every value up to the limit, summed."""
    ceiling = LIMIT  # Every value counts only up to this.
    return sum(capped(each, ceiling) for each in values)


def capped(value: int, bound: int) -> int:
    # No value counts past the limit.
    return min(value, bound)


def unreached(value: int) -> int:
    return value * 2
'''

HANDED = """
from dataclasses import dataclass


@dataclass
class Sized:
    size: int


class Box(Sized):
    def capped(self):
        return min(self.size, 3)


def entry(box: Box):
    return box.capped()
"""


@pytest.fixture
def version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Version:
    """The version of `entry` in a module's source. Every source loads under
    one name, as the model's own modules keep theirs from one change to the
    next."""

    def of(source: str) -> str:
        folder = tmp_path / str(len(list(tmp_path.iterdir())))
        folder.mkdir()
        path = folder / "model_under_test.py"
        path.write_text(dedent(source))
        spec = importlib.util.spec_from_file_location("model_under_test", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, "model_under_test", module)
        spec.loader.exec_module(module)
        return fingerprint(module.entry)

    return of


def test_a_change_to_what_the_model_runs_changes_its_version(version: Version) -> None:
    assert version(BASE) != version(BASE.replace("min(value, cap)", "max(value, cap)"))


def test_a_constant_the_model_reads_is_part_of_its_version(version: Version) -> None:
    assert version(BASE) != version(BASE.replace("LIMIT = 3", "LIMIT = 4"))


def test_code_the_model_never_reaches_leaves_its_version_alone(
    version: Version,
) -> None:
    assert version(BASE) == version(BASE.replace("value * 2", "value * 3"))


def test_comments_a_docstring_s_wording_type_hints_and_names_leave_it_alone(
    version: Version,
) -> None:
    assert version(BASE) == version(REWRITTEN)


def test_a_method_of_a_class_the_model_is_only_handed_counts(version: Version) -> None:
    assert version(HANDED) != version(
        HANDED.replace("min(self.size, 3)", "max(self.size, 3)")
    )


def test_where_the_code_is_installed_leaves_its_version_alone(
    version: Version,
) -> None:
    located = "def entry():\n    return open(__file__)\n"
    assert version(located) == version(located)


def test_the_environment_a_process_starts_in_leaves_its_version_alone(
    version: Version, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = """
    import os

    def entry():
        return os.environ.get("AGM_STATE_DIR")
    """
    before = version(source)
    monkeypatch.setenv("INVOCATION_ID", "another start")
    assert version(source) == before
    assert version(source.replace("AGM_STATE_DIR", "HOME")) != before


def test_the_model_s_version_is_the_same_in_every_process(tmp_path: Path) -> None:
    def version_in_a_process(**environment: str) -> str:
        return subprocess.run(
            [
                sys.executable,
                "-c",
                "import fantasy_state; print(fantasy_state.model_version())",
            ],
            env={**os.environ, **environment},
            capture_output=True,
            text=True,
            check=True,
        ).stdout

    # An empty bytecode cache makes a process compile the model from its
    # source, and one beside it reads what an earlier process compiled.
    versions = {
        version_in_a_process(
            PYTHONHASHSEED=str(seed), PYTHONPYCACHEPREFIX=str(tmp_path / str(seed))
        )
        for seed in (1, 2)
    } | {version_in_a_process(PYTHONHASHSEED="3")}

    assert len(versions) == 1


def test_the_game_model_version_follows_its_code_its_simulator_and_its_fit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    changed = tmp_path / "fit-2026.npz"
    changed.write_bytes(b"another build")

    def another_calibration() -> None: ...

    versions = {game_model_version()}
    for item, name, value in (
        (play_by_play, "__file__", str(tmp_path / "__init__.py")),
        (_fantasy_snaps, "__file__", str(changed)),
        # Only a cached property calls this one.
        (simulation, "learn", another_calibration),
    ):
        with monkeypatch.context() as patch:
            patch.setattr(item, name, value)
            game_model_version.cache_clear()
            versions.add(game_model_version())
    game_model_version.cache_clear()
    assert len(versions) == 4
