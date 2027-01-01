"""Find the keys of `[tool.iglootools]` that no declared setting has."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum, auto
from typing import Any, cast

from iglootools.projectfacts.declared import (
    ANY_NAME,
    COMMAND_FAMILIES,
    FAMILY,
    SETTINGS,
)


class KeyProblemKind(StrEnum):
    """What is wrong with a key under `[tool.iglootools]`."""

    UNKNOWN = auto()
    """No setting has this key, nor starts with it."""
    NOT_A_TABLE = auto()
    """Settings start with this key, so it holds a table, but it holds a value."""


@dataclass(frozen=True)
class KeyProblem:
    """A key under `[tool.iglootools]` that no setting accounts for."""

    kind: KeyProblemKind
    key: str
    """Dotted, from `[tool.iglootools]`: `docs.toc-exclud`."""


_SETTING_PATHS = tuple(tuple(setting.key.split(".")) for setting in SETTINGS)


def find_key_problems(table: Mapping[str, object]) -> tuple[KeyProblem, ...]:
    """
    Return each key of *table*, the `[tool.iglootools]` table, that SETTINGS lacks.

    Only the keys are checked: the value of a known setting is left to its reader,
    which knows its type. In key order, depth first.
    """
    return _problems(table, ())


def _problems(
    table: Mapping[str, object],
    prefix: tuple[str, ...],
) -> tuple[KeyProblem, ...]:
    return tuple(
        problem
        for key, value in table.items()
        for problem in _problems_at((*prefix, key), value)
    )


def _problems_at(path: tuple[str, ...], value: object) -> tuple[KeyProblem, ...]:
    dotted = ".".join(path)
    match _is_setting(path), _starts_a_setting(path), value:
        case True, _, _:
            return ()
        case False, True, dict():
            return _problems(cast("dict[str, Any]", value), path)
        case False, True, _:
            return (KeyProblem(KeyProblemKind.NOT_A_TABLE, dotted),)
        case _:
            return (KeyProblem(KeyProblemKind.UNKNOWN, dotted),)


def _matches(path: tuple[str, ...], pattern: tuple[str, ...]) -> bool:
    return len(path) == len(pattern) and all(
        _fits(segment, expected)
        for segment, expected in zip(path, pattern, strict=True)
    )


def _fits(segment: str, expected: str) -> bool:
    return (
        segment in COMMAND_FAMILIES
        if expected == FAMILY
        else expected in (ANY_NAME, segment)
    )


def _is_setting(path: tuple[str, ...]) -> bool:
    return any(_matches(path, pattern) for pattern in _SETTING_PATHS)


def _starts_a_setting(path: tuple[str, ...]) -> bool:
    return any(
        len(pattern) > len(path) and _matches(path, pattern[: len(path)])
        for pattern in _SETTING_PATHS
    )
