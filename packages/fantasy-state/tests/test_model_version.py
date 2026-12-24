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

import pytest
from fantasy_engine import nfl_model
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


def test_the_game_model_version_follows_its_code_and_its_fitted_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    versions = {game_model_version()}
    for name, value in (("fitted", lambda: b"another fit"), ("DST_BASE", -1)):
        with monkeypatch.context() as patch:
            patch.setattr(nfl_model, name, value)
            game_model_version.cache_clear()
            versions.add(game_model_version())
    game_model_version.cache_clear()
    assert len(versions) == 3
