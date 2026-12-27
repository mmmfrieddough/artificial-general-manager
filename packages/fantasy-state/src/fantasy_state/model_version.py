"""Which version of the season model computed a result.

The version is a digest of what the model's code does: every function, class,
and constant reachable from its entry points within this project's own code,
each function taken as its compiled instructions. Code the model never reaches
leaves it as it is, and so do comments, a docstring's wording, type hints, and
the names of locals in the code it does reach.
"""

import hashlib
import inspect
import os
import re
import sysconfig
import types
import typing
from collections.abc import Iterator, Mapping
from dataclasses import MISSING, fields, is_dataclass
from enum import Enum
from functools import cache, cached_property
from pathlib import Path

import annotationlib
from fantasy_engine import compare_seasons, season_odds

from .season_model import season_stages

_INSTALLED = tuple(
    Path(path).resolve()
    for name in ("stdlib", "platstdlib", "purelib", "platlib")
    if (path := sysconfig.get_paths().get(name))
)
"""The standard library and installed distributions: what the model calls there
is not the model's own code. This project's packages are installed editable,
so their code stays where the repository holds it."""

_ADDRESS = re.compile(r" at 0x[0-9a-f]+")


@cache
def model_version() -> str:
    """The season model's version, the same in every process running the same
    code."""
    return fingerprint(season_stages, season_odds, compare_seasons)


@cache
def game_model_version() -> str:
    """The NFL game model's version: its code, its compiled simulator, and the
    fitted data it draws from."""
    # NumPy is a large import for the many processes that never draw a game.
    import _fantasy_snaps  # type: ignore[import-not-found]
    from fantasy_engine import nfl_draws, play_by_play

    code = fingerprint(play_by_play.Forecast, nfl_draws.draw_nfl)
    version = hashlib.sha256(code.encode())
    fits = Path(play_by_play.__file__).parent.glob("fit-*.npz")
    for path in (Path(_fantasy_snaps.__file__), *sorted(fits)):
        version.update(path.read_bytes())
    return version.hexdigest()[:12]


def fingerprint(*roots: object) -> str:
    """A digest of what `roots` do, through everything of this project's own
    they reach."""
    parts: set[str] = set()
    seen: set[int] = set()
    pending = list(roots)
    while pending:
        item = pending.pop()
        if id(item) not in seen:
            seen.add(id(item))
            pending.extend(_reached(item, parts))
    return hashlib.sha256("\n".join(sorted(parts)).encode()).hexdigest()[:12]


@cache
def _ours(filename: str) -> bool:
    path = Path(filename)
    # A method a dataclass generates is compiled from a string, not a file.
    if not path.is_absolute() or not path.is_file():
        return False
    return not any(path.resolve().is_relative_to(root) for root in _INSTALLED)


def _reached(item: object, parts: set[str]) -> Iterator[object]:
    """What `item` reaches, adding what it is to `parts`."""
    if isinstance(item, (staticmethod, classmethod)):
        yield item.__func__
    elif isinstance(item, property):
        yield from (part for part in (item.fget, item.fset, item.fdel) if part)
    elif isinstance(item, cached_property):
        yield item.func
    elif inspect.isclass(item):
        yield from _class(item, parts)
    elif isinstance(item, types.FunctionType):
        yield from _function(item, parts)
    elif (wrapped := getattr(item, "__wrapped__", None)) is not None:
        yield wrapped


def _function(function: types.FunctionType, parts: set[str]) -> Iterator[object]:
    code = function.__code__
    if not _ours(code.co_filename):
        return
    found: list[object] = []
    where = f"{function.__module__}.{function.__qualname__}"
    compiled, names = _compiled(code, found)
    # A path differs between checkouts of the same code.
    names.discard("__file__")
    defaults = (
        *(function.__defaults__ or ()),
        *(function.__kwdefaults__ or {}).items(),
    )
    closure = tuple(cell.cell_contents for cell in function.__closure__ or ())
    parts.add(
        f"{where} {compiled} {_canonical(defaults, found)} {_canonical(closure, found)}"
    )
    namespace = function.__globals__
    for name in names:
        if name not in namespace:
            continue
        value = namespace[name]
        if isinstance(value, types.ModuleType):
            # `module.attribute` names the module and the attribute in the same
            # code, so each other name there may be one of its attributes.
            for attribute in names:
                if hasattr(value, attribute):
                    label = f"{value.__name__}.{attribute}"
                    found.extend(_value(label, getattr(value, attribute), parts))
        else:
            found.extend(_value(f"{function.__module__}.{name}", value, parts))
    yield from found
    yield from _annotated(function)


def _class(cls: type, parts: set[str]) -> Iterator[object]:
    try:
        if not _ours(inspect.getfile(cls)):
            return
    except TypeError:
        return
    where = f"{cls.__module__}.{cls.__qualname__}"
    yield from cls.__mro__[1:]
    for name, value in vars(cls).items():
        if name.startswith("__") and name.endswith("__"):
            # A method written by hand counts, and one generated is not a file's.
            # The type hints' function holds the class's namespace, which
            # changes as the hints are read.
            if isinstance(value, types.FunctionType) and name != "__annotate_func__":
                yield value
            continue
        # A slot is a field, which a dataclass's shape below counts.
        if (
            name.startswith("_")
            and name.endswith("_")
            or isinstance(value, types.MemberDescriptorType)
        ):
            continue
        yield from _value(f"{where}.{name}", value, parts)
    if is_dataclass(cls):
        found: list[object] = []
        shape = [
            (
                field.name,
                _canonical(field.default, found),
                _canonical(field.default_factory, found),
            )
            for field in fields(cls)
        ]
        # A subclass left undecorated takes its parameters from its base.
        params = getattr(cls, "__dataclass_params__", None)
        parts.add(f"{where} {params} {shape}")
        yield from found
    yield from _annotated(cls)


def _value(label: str, value: object, parts: set[str]) -> Iterator[object]:
    """A name's value: what it reaches, with a constant's value in `parts`."""
    if isinstance(value, types.ModuleType):
        return
    if (
        callable(value)
        and not isinstance(value, Enum)
        or isinstance(value, (staticmethod, classmethod, property, cached_property))
    ):
        yield value
        return
    found: list[object] = []
    parts.add(f"{label}={_canonical(value, found)}")
    yield from found


def _annotated(item: object) -> Iterator[object]:
    """The classes `item`'s type hints name, whose methods and properties it
    can call on whatever it is handed."""
    hints = annotationlib.get_annotations(item, format=annotationlib.Format.FORWARDREF)
    for hint in hints.values():
        yield from _hinted(hint)


def _hinted(hint: object) -> Iterator[object]:
    if inspect.isclass(hint):
        yield hint
    elif isinstance(hint, typing.TypeAliasType):
        yield from _hinted(hint.__value__)
    for argument in typing.get_args(hint):
        yield from _hinted(argument)


def _compiled(code: types.CodeType, found: list[object]) -> tuple[str, set[str]]:
    """What `code` does, and every name it looks up, its nested code's
    included. Its instructions name each local by its slot, so the local's own
    name is no part of it."""
    names = set(code.co_names)
    # A docstring is the first constant, and no instruction loads it.
    constants = code.co_consts[bool(code.co_flags & inspect.CO_HAS_DOCSTRING) :]
    shown: list[str] = []
    for constant in constants:
        if isinstance(constant, types.CodeType):
            nested, inner = _compiled(constant, found)
            names |= inner
            shown.append(f"<{nested}>")
        else:
            shown.append(_canonical(constant, found))
    signature = (
        code.co_argcount,
        code.co_posonlyargcount,
        code.co_kwonlyargcount,
        code.co_flags & ~inspect.CO_HAS_DOCSTRING,
    )
    parts = (signature, code.co_code.hex(), code.co_names, shown)
    return f"{parts} {code.co_exceptiontable.hex()}", names


def _canonical(value: object, found: list[object]) -> str:
    """`value` written the same way in every process, adding to `found` the
    functions and classes it holds."""
    match value:
        case types.ModuleType():
            return value.__name__
        case os._Environ():
            # Its contents vary by process: systemd sets a new id at each start.
            return "os.environ"
        case Enum():
            found.append(type(value))
            member = f"{type(value).__qualname__}.{value.name}"
            return f"{member}={_canonical(value.value, found)}"
        case _ if callable(value):
            found.append(value)
            name = getattr(value, "__qualname__", type(value).__qualname__)
            return f"{getattr(value, '__module__', '')}.{name}"
        case _ if is_dataclass(value):
            found.append(type(value))
            shown = ",".join(
                f"{field.name}={_canonical(getattr(value, field.name), found)}"
                for field in fields(value)
            )
            return f"{type(value).__qualname__}({shown})"
        case Mapping():
            items = (
                f"{_canonical(key, found)}:{_canonical(item, found)}"
                for key, item in value.items()
            )
            return "{" + ",".join(sorted(items)) + "}"
        case set() | frozenset():
            # A set of strings iterates in an order that changes per process.
            return (
                "{" + ",".join(sorted(_canonical(item, found) for item in value)) + "}"
            )
        case tuple() | list():
            return "(" + ",".join(_canonical(item, found) for item in value) + ")"
        case _ if value is MISSING:
            return "MISSING"
        case _:
            return _ADDRESS.sub("", repr(value))
